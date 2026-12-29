
import os
import json
import re
import numpy as np
import faiss
import ollama
from collections import Counter
from flask import Flask, request, jsonify, send_file
from flask import request
import secrets
import functools
import logging
import threading
from integrity import save_hashes
from ollama_check import verify_ollama


EMBEDDING_MODEL = 'hf.co/CompendiumLabs/bge-base-en-v1.5-gguf'
VECTOR_DIM = 768
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(PROJECT_DIR, 'vector_db.json')
FAISS_FILE = os.path.join(PROJECT_DIR, 'vector_db.faiss')


# ── Ingestion helpers (only used if DB needs to be built) ─────────────────────

def is_header(line):
    line = line.strip()
    if not line or len(line) > 60:
        return False
    if len(line.split()) > 8:
        return False
    if not line[0].isupper():
        return False
    if line[-1] in '.,:;?!':
        return False
    if re.match(r'^TBS-', line):
        return False
    return True


def smart_chunk(text, filename):
    text = text.lstrip('\ufeff')

    all_lines = [l.strip() for l in text.split('\n') if l.strip()]
    counts = Counter(all_lines)
    boilerplate = {line for line, n in counts.items() if n >= 3 and len(line) > 3}

    cleaned = []
    for line in text.split('\n'):
        s = line.strip()
        if s in boilerplate:
            continue
        if re.match(r'^\d+$', s):
            continue
        if re.search(r'\(continued\)$', s, re.IGNORECASE):
            continue
        cleaned.append(line)

    text = '\n'.join(cleaned)

    chunks = []
    current_major = filename
    current_minor = None
    current_text_lines = []

    def flush():
        if current_text_lines:
            body = ' '.join(current_text_lines).strip()
            if len(body) > 50:
                section = f'{current_major} > {current_minor}' if current_minor else current_major
                chunks.append({'text': body, 'source': filename, 'section': section})

    for para in re.split(r'\n{2,}', text):
        para = para.strip()
        if not para:
            continue
        lines = [l.strip() for l in para.split('\n') if l.strip()]
        if len(lines) == 1 and is_header(lines[0]):
            flush()
            current_text_lines = []
            header = lines[0]
            if len(header.split()) <= 3 or header.isupper():
                current_major = header
                current_minor = None
            else:
                current_minor = header
        else:
            current_text_lines.extend(lines)

    flush()
    return chunks


def build_db():
    chunks_list = []
    index = faiss.IndexFlatIP(VECTOR_DIM)

    for filename in os.listdir(PROJECT_DIR):
        if not filename.endswith('.txt') or filename == 'requirements.txt':
            continue
        with open(os.path.join(PROJECT_DIR, filename), 'r', encoding='utf-8', errors='replace') as f:
            text = f.read()
        chunks = smart_chunk(text, filename)
        print(f'{filename}: {len(chunks)} chunks')
        for chunk in chunks:
            embedding = ollama.embed(model=EMBEDDING_MODEL, input=chunk['text'])['embeddings'][0]
            vec = np.array([embedding], dtype=np.float32)
            faiss.normalize_L2(vec)
            index.add(vec)
            chunks_list.append(chunk)

    with open(DB_FILE, 'w') as f:
        json.dump(chunks_list, f)
    faiss.write_index(index, FAISS_FILE)
    save_hashes()
    print(f'Database saved — {len(chunks_list)} chunks total.')


# S23: refuse to start if the password is missing or blank
def _require_password(val: str) -> str:
    """Exit with a clear message if the password is missing or blank."""
    if not val.strip():
        raise SystemExit(
            'ERROR: MEPHISTO_PASSWORD is not set or is blank. '
            'Set it before starting the server, e.g.:\n'
            '  export MEPHISTO_PASSWORD=<your-password>'
        )
    return val

_password_env = _require_password(os.environ.get('MEPHISTO_PASSWORD', ''))

# ── DB init (must run before importing agent, which triggers tools.load_db) ───

if not os.path.exists(DB_FILE) or not os.path.exists(FAISS_FILE):
    print('No database found — building from .txt files...')
    build_db()

from agent import run_mephisto  # noqa: E402 — intentional late import
from tools import retrieve, LANGUAGE_MODEL, DEFAULT_PACE, check_pace_redundancy, ingest_report, fuse_reports, clear_reports, INGESTED_REPORTS, ORDER_OF_BATTLE, add_unit, update_unit, delete_unit, wrap_untrusted, VALID_CLASSIFICATION  # noqa: E402
import tempfile

verify_ollama([LANGUAGE_MODEL, EMBEDDING_MODEL])  # S14: refuse an old Ollama or changed model


# ── Flask app ─────────────────────────────────────────────────────────────────

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 64 * 1024  # S6: reject requests over 64 KB

PASSWORD = _password_env

# S6: only one LLM request at a time
LLM_LOCK = threading.Lock()


def one_at_a_time(route):
    @functools.wraps(route)
    def wrapper(*args, **kwargs):
        if not LLM_LOCK.acquire(blocking=False):
            return jsonify({'error': 'model is busy, try again in a moment'}), 429
        try:
            return route(*args, **kwargs)
        finally:
            LLM_LOCK.release()
    return wrapper


# S15: record what was requested, never the content
audit = logging.getLogger('mephisto.audit')
audit.setLevel(logging.INFO)
audit.propagate = False
_audit_file = logging.FileHandler(os.path.join(PROJECT_DIR, 'audit.log'))
_audit_file.setFormatter(logging.Formatter('%(asctime)s %(message)s'))
audit.addHandler(_audit_file)


@app.after_request
def write_audit(response):
    if request.path != '/api/stats' or response.status_code != 200:
        audit.info('%s %r %s', request.method, request.path, response.status_code)
    return response



@app.before_request
def require_login():
    auth = request.authorization
    if not (auth and secrets.compare_digest((auth.password or "").encode(), PASSWORD.encode())):
        return "Login required", 401, {"WWW-Authenticate": 'Basic realm="Mephisto"'}
    # S24: block cross-site POST requests — allow only same-host or no Origin
    if request.method == 'POST':
        from urllib.parse import urlparse
        origin = request.headers.get('Origin')
        if origin and urlparse(origin).netloc != request.host:
            return jsonify({'error': 'cross-site request blocked'}), 403

import psutil, time, socket
START_TIME = time.time()

@app.route('/api/stats')
def stats():
    cpu = psutil.cpu_percent(interval=0.2)
    mem = psutil.virtual_memory().percent
    temp = None
    try:
        with open('/sys/class/thermal/thermal_zone0/temp') as f:
            temp = int(f.read().strip()) / 1000.0
    except (OSError, ValueError):
        pass
    return { 'cpu': cpu, 'mem': mem, 'temp': temp, 'uptime': time.time() - START_TIME, 'host': socket.gethostname() }



# S25: input-validation helpers ──────────────────────────────────────────────

def _get_json_object():
    """Return (data, err). err is a 400 response if the body isn't a JSON object."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None, (jsonify({'error': 'request body must be a JSON object'}), 400)
    return data, None


_CTRL_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')


def _strip_controls(text: str) -> str:
    """Remove ASCII control chars (except \\t \\n \\r) that break XML-based exporters."""
    return _CTRL_RE.sub('', text)


def _str(data: dict, key: str, default: str = '') -> str:
    """Return data[key] if a str, or default if key absent; raise ValueError if wrong type."""
    val = data.get(key, default)
    if not isinstance(val, str):
        raise ValueError(f'"{key}" must be a string')
    return val


def _opt_str(data: dict, key: str):
    """Return data[key] if present and a str, None if absent, ValueError if wrong type."""
    if key not in data:
        return None
    val = data[key]
    if not isinstance(val, str):
        raise ValueError(f'"{key}" must be a string')
    return val


@app.route('/')
def index():
    return send_file(os.path.join(PROJECT_DIR, 'mephisto_dashboard.html'))


@app.route('/query', methods=['POST'])
@one_at_a_time
def query():
    data, err = _get_json_object()
    if err: return err
    try:
        q = _str(data, 'query').strip()
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    if not q:
        return jsonify({'error': 'empty query'}), 400
    result = run_mephisto(q)
    return jsonify(result)


OPORD_FIELDS = ['situation', 'mission', 'execution', 'sustainment', 'command_and_signal']

def _build_opord_field(field_name, analyst_text):
    """Retrieve doctrine context and generate doctrinal notes for one OPORD field."""
    if not analyst_text or not analyst_text.strip():
        return {'analyst_text': '', 'doctrine_notes': '', 'sources': []}

    results = retrieve(analyst_text, top_n=3)
    sources = [chunk['source'] for chunk, _ in results]
    context = '\n\n'.join(
        f"[{chunk['source']} > {chunk['section']}]\n{chunk['text']}"
        for chunk, _ in results
    )

    prompt = (
        f"You are a military doctrine advisor reviewing the {field_name.upper().replace('_', ' ')} "
        f"paragraph of an Operations Order.\n\n"
        f"Doctrine extracts:\n{context}\n\n"
        f"{wrap_untrusted(analyst_text, 'ANALYST_TEXT')}\n\n"
        f"In 1-2 sentences, note any doctrinal considerations the analyst may have missed. "
        f"If none, say 'No additional considerations.'"
    )
    try:
        resp = ollama.chat(
            model=LANGUAGE_MODEL,
            messages=[{'role': 'user', 'content': prompt}]
        )
        notes = resp['message']['content'].strip()
    except Exception:
        notes = f"(model unavailable — top doctrine match: {results[0][0]['section']})" if results else "(model unavailable)"

    return {'analyst_text': analyst_text.strip(), 'doctrine_notes': notes, 'sources': sources}


def _parse_opord_body(data):
    """Extract and validate the 5 OPORD fields from a request JSON body."""
    return {f: _str(data, f) for f in OPORD_FIELDS}


@app.route('/opord', methods=['POST'])
@one_at_a_time
def opord():
    data, err = _get_json_object()
    if err: return err
    try:
        fields = _parse_opord_body(data)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    result = {f: _build_opord_field(f, fields[f]) for f in OPORD_FIELDS}
    return jsonify(result)


@app.route('/export/opord/docx', methods=['POST'])
def export_opord_docx():
    from docx import Document
    from docx.shared import Pt

    data, err = _get_json_object()
    if err: return err

    doc = Document()
    doc.add_heading('OPERATIONS ORDER', 0)

    for field in OPORD_FIELDS:
        entry = data.get(field, {})
        if not isinstance(entry, dict):
            return jsonify({'error': f'"{field}" must be an object'}), 400
        try:
            analyst_text = _strip_controls(_str(entry, 'analyst_text'))
            doctrine_notes = _strip_controls(_str(entry, 'doctrine_notes'))
        except ValueError as e:
            return jsonify({'error': str(e)}), 400

        doc.add_heading(field.upper().replace('_', ' '), level=1)

        if analyst_text:
            doc.add_paragraph(analyst_text)
        else:
            p = doc.add_paragraph('(not provided)')
            p.runs[0].italic = True

        if doctrine_notes and doctrine_notes != 'No additional considerations.':
            p = doc.add_paragraph(f'Doctrine: {doctrine_notes}')
            p.runs[0].italic = True
            p.runs[0].font.size = Pt(9)

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix='.docx')
    tmp.close()
    doc.save(tmp.name)

    try:
        return send_file(tmp.name, as_attachment=True, download_name='OPORD.docx',mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass


@app.route('/export/opord/pdf', methods=['POST'])
def export_opord_pdf():
    from reportlab.lib.pagesizes import LETTER
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from reportlab.lib import colors
    from xml.sax.saxutils import escape

    data, err = _get_json_object()
    if err: return err

    # Validate all nested entries before building the PDF
    entries = {}
    for field in OPORD_FIELDS:
        entry = data.get(field, {})
        if not isinstance(entry, dict):
            return jsonify({'error': f'"{field}" must be an object'}), 400
        try:
            entries[field] = (
                _strip_controls(_str(entry, 'analyst_text')),
                _strip_controls(_str(entry, 'doctrine_notes')),
            )
        except ValueError as e:
            return jsonify({'error': str(e)}), 400

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix='.pdf')
    tmp.close()

    styles = getSampleStyleSheet()
    heading0 = ParagraphStyle('H0', parent=styles['Heading1'], fontSize=16, spaceAfter=12)
    heading1 = ParagraphStyle('H1', parent=styles['Heading2'], fontSize=12, spaceAfter=6)
    body = ParagraphStyle('Body', parent=styles['Normal'], fontSize=10, spaceAfter=6)
    note = ParagraphStyle('Note', parent=styles['Normal'], fontSize=8,
                          textColor=colors.grey, leftIndent=12, spaceAfter=10)

    doc = SimpleDocTemplate(tmp.name, pagesize=LETTER,
                            leftMargin=inch, rightMargin=inch,
                            topMargin=inch, bottomMargin=inch)
    story = [Paragraph('OPERATIONS ORDER', heading0)]

    for field in OPORD_FIELDS:
        analyst_text, doctrine_notes = entries[field]

        story.append(Paragraph(field.upper().replace('_', ' '), heading1))
        story.append(Paragraph(escape(analyst_text) or '(not provided)', body))

        if doctrine_notes and doctrine_notes != 'No additional considerations.':
            story.append(Paragraph(f'Doctrine: {escape(doctrine_notes)}', note))

        story.append(Spacer(1, 0.1 * inch))

    doc.build(story)

    try:
        return send_file(tmp.name, as_attachment=True, download_name='OPORD.pdf',
                         mimetype='application/pdf')
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass


@app.route('/orbat/list', methods=['GET'])
def orbat_list():
    return jsonify(ORDER_OF_BATTLE)

@app.route('/orbat/add', methods=['POST'])
def orbat_add():
    data, err = _get_json_object()
    if err: return err
    try:
        callsign = _str(data, 'callsign').strip()
        classification = _str(data, 'classification').strip().lower()
        grid = _str(data, 'grid').strip()
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    if not callsign:
        return jsonify({'error': 'callsign required'}), 400
    if not grid:
        return jsonify({'error': 'grid required'}), 400
    try:
        unit = add_unit(callsign, classification, grid)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    return jsonify(unit)

@app.route('/orbat/update/<unit_id>', methods=['POST'])
def orbat_update(unit_id):
    data, err = _get_json_object()
    if err: return err
    try:
        callsign = _opt_str(data, 'callsign')
        classification = _opt_str(data, 'classification')
        grid = _opt_str(data, 'grid')
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    try:
        result = update_unit(unit_id, callsign=callsign, classification=classification, grid=grid)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    if result is None:
        return jsonify({'error': f'unit {unit_id} not found'}), 404
    return jsonify(result)

@app.route('/orbat/delete/<unit_id>', methods=['POST'])
def orbat_delete(unit_id):
    success = delete_unit(unit_id)
    if not success:
        return jsonify({'error': f'unit {unit_id} not found'}), 404
    return jsonify({'status': 'deleted', 'id': unit_id})


VALID_RELIABILITY = set('ABCDEF')
VALID_CREDIBILITY = set('123456')

@app.route('/intel/ingest', methods=['POST'])
def intel_ingest():
    data, err = _get_json_object()
    if err: return err
    try:
        text = _str(data, 'text').strip()
        reliability = _str(data, 'reliability').strip().upper()
        credibility = _str(data, 'credibility').strip()
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    if not text:
        return jsonify({'error': 'empty report text'}), 400
    if reliability not in VALID_RELIABILITY:
        return jsonify({'error': f'reliability must be one of A-F, got "{reliability}"'}), 400
    if credibility not in VALID_CREDIBILITY:
        return jsonify({'error': f'credibility must be one of 1-6, got "{credibility}"'}), 400
    result = ingest_report(text, reliability, credibility)
    return jsonify(result)


@app.route('/intel/fuse', methods=['POST'])
@one_at_a_time
def intel_fuse():
    return jsonify({"assessments": fuse_reports()})


@app.route('/intel/list')
def intel_list():
    return jsonify(INGESTED_REPORTS)


@app.route('/intel/clear', methods=['POST'])
def intel_clear():
    clear_reports()
    return jsonify({"status": "cleared", "count": len(INGESTED_REPORTS)})


@app.route('/pace/defaults')
def pace_defaults():
    return jsonify(DEFAULT_PACE)


@app.route('/pace/check', methods=['POST'])
@one_at_a_time
def pace_check():
    data, err = _get_json_object()
    if err: return err
    for tier, val in data.items():
        if not isinstance(val, dict):
            return jsonify({'error': f'tier "{tier}" must be an object'}), 400
        for field in ('transport', 'method', 'freq', 'callsign'):
            if field in val and not isinstance(val[field], str):
                return jsonify({'error': f'"{tier}.{field}" must be a string'}), 400
    assessment = check_pace_redundancy(data)
    return jsonify({'assessment': assessment})


if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5001, debug=False)
    
