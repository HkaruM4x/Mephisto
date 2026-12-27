import os, json, shutil, re
from collections import Counter
import faiss
import numpy as np
import ollama
from integrity import save_hashes, verify_hashes

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(PROJECT_DIR, 'vector_db.json')
FAISS_FILE = os.path.join(PROJECT_DIR, 'vector_db.faiss')
EMBEDDING_MODEL = 'hf.co/CompendiumLabs/bge-base-en-v1.5-gguf'
VECTOR_DIM = 768

NEW_FILES = [
    'fm6-02_signal_support.txt',
    'atp6-02-53_tactical_radio.txt',
    'atp4-25-13_casualty_evacuation.txt',
    'atp3-21-18_foot_marches.txt',
    'fm6-0_commander_staff_operations.txt',
    'fm3-90_tactics.txt',
    'fm3-21-8_infantry_rifle_platoon_squad.txt',
    'fm3-25-26_map_reading_land_navigation.txt',
]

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


def main():
    verify_hashes()  # S13: never build on a changed database

    # Step A — backup existing index before touching anything
    shutil.copy(DB_FILE, DB_FILE + '.bak')
    shutil.copy(FAISS_FILE, FAISS_FILE + '.bak')

    # Step B — load existing state
    with open(DB_FILE, 'r') as f:
        chunks_list = json.load(f)
    index = faiss.read_index(FAISS_FILE)
    print(f'Loaded existing index: {len(chunks_list)} chunks.')

    # Step C — guard against double-adding a file already indexed
    existing_sources = {c['source'] for c in chunks_list}

    added = 0
    for filename in NEW_FILES:
        if filename in existing_sources:
            print(f'Skipping {filename} — already indexed.')
            continue
        path = os.path.join(PROJECT_DIR, filename)
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            text = f.read()
        new_chunks = smart_chunk(text, filename)
        print(f'{filename}: {len(new_chunks)} new chunks')
        for chunk in new_chunks:
            embedding = ollama.embed(model=EMBEDDING_MODEL, input=chunk['text'])['embeddings'][0]
            vec = np.array([embedding], dtype=np.float32)
            faiss.normalize_L2(vec)
            index.add(vec)
            chunks_list.append(chunk)
            added += 1

    if added == 0:
        print('Nothing new to add — exiting without writing.')
        return

    # Step D — only write if we actually added something
    with open(DB_FILE, 'w') as f:
        json.dump(chunks_list, f)
    faiss.write_index(index, FAISS_FILE)
    save_hashes()
    print(f'Done — {added} new chunks added. Total now: {len(chunks_list)}.')


if __name__ == '__main__':
    main()
