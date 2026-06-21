import ollama
import json
import os
import re
import faiss
import numpy as np
from collections import Counter
from nicegui import ui
import asyncio

EMBEDDING_MODEL = 'hf.co/CompendiumLabs/bge-base-en-v1.5-gguf'
LANGUAGE_MODEL = 'qwen2.5:3b'
VECTOR_DIM = 768

CHUNKS = []  # text only, parallel to FAISS index
INDEX = faiss.IndexFlatIP(VECTOR_DIM)  # inner product on L2-normalized vecs = cosine similarity
DB_FILE = '/Users/hk/Bigproject/vector_db.json'
FAISS_FILE = '/Users/hk/Bigproject/vector_db.faiss'


def is_header(line):
    """A line is a header if it's short, starts with a capital, and has no trailing punctuation."""
    line = line.strip()
    if not line or len(line) > 60:
        return False
    if len(line.split()) > 8:
        return False
    if not line[0].isupper():
        return False
    if line[-1] in '.,:;?!':
        return False
    if re.match(r'^TBS-', line):   # learning objective codes, not headers
        return False
    return True


def smart_chunk(text, filename):
    """Split a document into chunks, each tagged with source and section."""
    text = text.lstrip('\ufeff')  # strip BOM (common in Windows-saved .txt files)

    # Find boilerplate: lines that repeat 3+ times are page headers, not content
    all_lines = [l.strip() for l in text.split('\n') if l.strip()]
    counts = Counter(all_lines)
    boilerplate = {line for line, n in counts.items() if n >= 3 and len(line) > 3}

    # Clean line by line
    cleaned = []
    for line in text.split('\n'):
        s = line.strip()
        if s in boilerplate:               # repeated page header → skip
            continue
        if re.match(r'^\d+$', s):          # lone page number → skip
            continue
        if re.search(r'\(continued\)$', s, re.IGNORECASE):  # "Ambush Patrols (continued)" → skip
            continue
        cleaned.append(line)

    text = '\n'.join(cleaned)

    # Now split into paragraphs and walk through them
    chunks = []
    current_major = filename   # top-level section label
    current_minor = None       # sub-section label
    current_text_lines = []

    def flush():
        """Save whatever we've been collecting as a chunk."""
        if current_text_lines:
            body = ' '.join(current_text_lines).strip()
            if len(body) > 50:  # ignore tiny fragments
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
            # Short headers (≤3 words) or ALL CAPS → treat as major section
            if len(header.split()) <= 3 or header.isupper():
                current_major = header
                current_minor = None
            else:
                current_minor = header
        else:
            current_text_lines.extend(lines)

    flush()
    return chunks


def add_chunk_to_database(chunk):
    # chunk is a dict: {"text": ..., "source": ..., "section": ...}
    embedding = ollama.embed(model=EMBEDDING_MODEL, input=chunk['text'])['embeddings'][0]
    vec = np.array([embedding], dtype=np.float32)
    faiss.normalize_L2(vec)
    INDEX.add(vec)
    CHUNKS.append(chunk)


def save_db():
    with open(DB_FILE, 'w') as f:
        json.dump(CHUNKS, f)
    faiss.write_index(INDEX, FAISS_FILE)
    print('Database saved.')


def load_db():
    global CHUNKS, INDEX
    with open(DB_FILE, 'r') as f:
        data = json.load(f)

    # Old format v1: list of [chunk_text, embedding] pairs
    if data and isinstance(data[0], (list, tuple)):
        print('Old format detected — please delete vector_db.json and vector_db.faiss and re-run to rebuild.')
        raise SystemExit(1)

    # Old format v2: list of plain strings (no metadata)
    if data and isinstance(data[0], str):
        print('Old format detected — please delete vector_db.json and vector_db.faiss and re-run to rebuild.')
        raise SystemExit(1)

    # Current format: list of dicts with text/source/section
    CHUNKS = data
    INDEX = faiss.read_index(FAISS_FILE)
    print(f'Loaded {len(CHUNKS)} chunks.')


def retrieve(query, top_n=5):
    embedding = ollama.embed(model=EMBEDDING_MODEL, input=query)['embeddings'][0]
    vec = np.array([embedding], dtype=np.float32)
    faiss.normalize_L2(vec)
    distances, indices = INDEX.search(vec, top_n)
    return [(CHUNKS[i], float(distances[0][j])) for j, i in enumerate(indices[0]) if i != -1]


def chat(user_query):
    retrieved = retrieve(user_query)

    # Build context blocks, each labeled with its source so the LLM can cite it
    context_blocks = []
    for chunk, _ in retrieved:
        label = f"[{chunk['source']} > {chunk['section']}]"
        context_blocks.append(f'{label}\n{chunk["text"]}')
    context = '\n\n'.join(context_blocks)

    response = ollama.chat(
        model=LANGUAGE_MODEL,
        messages=[{
            'role': 'system',
            'content': f'''You are a military tactics advisor. Use the provided doctrine to answer any tactical scenario, even if not explicitly covered. Extrapolate from principles when needed. Never say you don't have enough information — always provide actionable guidance based on doctrine.

Each doctrine passage below is labeled with its source in brackets. When you use information from a passage, cite it at the end of that sentence using the label, like: *(source name)*

Doctrine context:
{context}'''
        },
        {
            'role': 'user',
            'content': user_query
        }]
    )
    return response['message']['content']


# ── DB init ───────────────────────────────────────────────────────────────────
if os.path.exists(DB_FILE):
    load_db()
else:
    for filename in os.listdir('/Users/hk/Bigproject'):
        if filename.endswith('.txt'):
            with open(f'/Users/hk/Bigproject/{filename}', 'r', encoding='utf-8') as f:
                text = f.read()
            chunks = smart_chunk(text, filename)
            print(f'{filename}: {len(chunks)} chunks')
            for chunk in chunks:
                add_chunk_to_database(chunk)
    save_db()


# ── NiceGUI UI ────────────────────────────────────────────────────────────────
@ui.page('/')
def index():
    ui.add_css('''
        body, .nicegui-content { background: #000 !important; }
        .chat-box { font-family: "Courier New", monospace; font-size: 14px; }
        .msg-user  { color: #00ff00; margin: 6px 0; white-space: pre-wrap; }
        .msg-bot   { color: #00cc00; margin: 6px 0; white-space: pre-wrap; }
        .prompt    { color: #00ff00; }
        .q-field__native, .q-field__control, .q-field__bottom { color: #00ff00 !important; }
        .q-field__control { background: #000 !important; border: 1px solid #00ff00 !important; border-radius: 4px !important; }
        .q-field__native::placeholder { color: #006600 !important; }
    ''')

    with ui.column().classes('w-full h-screen').style('background:#000; padding:16px; box-sizing:border-box;'):
        ui.label('MILITARY DOCTRINE RAG').style(
            'color:#00ff00; font-family:"Courier New",monospace; font-size:20px; font-weight:bold; letter-spacing:2px;'
        )
        ui.separator().style('border-color:#00ff00; margin:8px 0;')

        log = ui.element('div').classes('chat-box').style(
            'flex:1; overflow-y:auto; min-height:0; padding:8px 0;'
        )

        async def send():
            query = inp.value.strip()
            if not query:
                return
            inp.value = ''

            with log:
                ui.html(f'<div class="msg-user">&gt; {query}</div>', sanitize=False)

            thinking = None
            with log:
                thinking = ui.html('<div class="msg-bot">...</div>', sanitize=False)

            response = await asyncio.get_running_loop().run_in_executor(None, chat, query)

            thinking.delete()
            with log:
                ui.html(f'<div class="msg-bot">{response}</div>', sanitize=False)

            await ui.run_javascript('document.querySelector(".chat-box").scrollTop = 999999')

        inp = ui.input(placeholder='Enter query...').style(
            'width:100%; margin-top:8px;'
        ).classes('prompt')
        inp.on('keydown.enter', send)


ui.run(title='Military Doctrine RAG', dark=True, reload=False)
