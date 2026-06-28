
import os
import json
import re
import numpy as np
import faiss
import ollama
from collections import Counter
from flask import Flask, request, jsonify, send_file

EMBEDDING_MODEL = 'hf.co/CompendiumLabs/bge-base-en-v1.5-gguf'
VECTOR_DIM = 768
PROJECT_DIR = '/Users/hk/Bigproject'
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
        if not filename.endswith('.txt'):
            continue
        with open(os.path.join(PROJECT_DIR, filename), 'r', encoding='utf-8') as f:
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
    print(f'Database saved — {len(chunks_list)} chunks total.')


# ── DB init (must run before importing agent, which triggers tools.load_db) ───

if not os.path.exists(DB_FILE) or not os.path.exists(FAISS_FILE):
    print('No database found — building from .txt files...')
    build_db()

from agent import run_mephisto  # noqa: E402 — intentional late import


# ── Flask app ─────────────────────────────────────────────────────────────────

app = Flask(__name__)


@app.route('/')
def index():
    return send_file(os.path.join(PROJECT_DIR, 'mephisto_dashboard.html'))


@app.route('/query', methods=['POST'])
def query():
    data = request.get_json(silent=True) or {}
    q = data.get('query', '').strip()
    if not q:
        return jsonify({'error': 'empty query'}), 400
    result = run_mephisto(q)
    return jsonify(result)


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5001, debug=False)
    
