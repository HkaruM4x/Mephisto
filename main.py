import ollama
import json
import os
import faiss
import numpy as np

EMBEDDING_MODEL = 'hf.co/CompendiumLabs/bge-base-en-v1.5-gguf'
LANGUAGE_MODEL = 'qwen2.5:3b'
VECTOR_DIM = 768

CHUNKS = []  # text only, parallel to FAISS index
INDEX = faiss.IndexFlatIP(VECTOR_DIM)  # inner product on L2-normalized vecs = cosine similarity
DB_FILE = '/Users/hk/Bigproject/vector_db.json'
FAISS_FILE = '/Users/hk/Bigproject/vector_db.faiss'


def add_chunk_to_database(chunk):
    embedding = ollama.embed(model=EMBEDDING_MODEL, input=chunk)['embeddings'][0]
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

    # Detect old format: list of [chunk, embedding] pairs
    if data and isinstance(data[0], (list, tuple)):
        print(f'Converting {len(data)} chunks from old format — building FAISS index...')
        for item in data:
            chunk, embedding = item[0], item[1]
            vec = np.array([embedding], dtype=np.float32)
            faiss.normalize_L2(vec)
            INDEX.add(vec)
            CHUNKS.append(chunk)
        save_db()
        print('Conversion complete. Future loads will be faster.')
    else:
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
    print('\nRetrieved knowledge:')
    for chunk, sim in retrieved:
        print(f' - (similarity: {sim:.2f}) {chunk[:80]}')

    context = '\n'.join([chunk for chunk, _ in retrieved])

    response = ollama.chat(
        model=LANGUAGE_MODEL,
        messages=[{
            'role': 'system',
            'content': f'''You are a military tactics advisor. Use the provided doctrine to answer any tactical scenario, even if not explicitly covered. Extrapolate from principles when needed. Never say you don't have enough information — always provide actionable guidance based on doctrine.

Doctrine context:
{context}'''
        },
        {
            'role': 'user',
            'content': user_query
        }]
    )
    return response['message']['content']


# Main
if os.path.exists(DB_FILE):
    load_db()
else:
    for filename in os.listdir('/Users/hk/Bigproject'):
        if filename.endswith('.txt'):
            with open(f'/Users/hk/Bigproject/{filename}', 'r') as f:
                text = f.read()
            chunks = [c.strip() for c in text.split('\n\n') if c.strip()]
            for chunk in chunks:
                add_chunk_to_database(chunk)
    save_db()

while True:
    user_input = input('\nAsk me a question: ')
    if user_input.lower() in ['exit', 'quit']:
        break
    response = chat(user_input)
    print(f'Response:\n{response}')
