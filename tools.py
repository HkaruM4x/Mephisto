import ollama
import faiss
import numpy as np

EMBEDDING_MODEL = 'hf.co/CompendiumLabs/bge-base-en-v1.5-gguf'
LANGUAGE_MODEL = 'qwen2.5:3b'
VECTOR_DIM = 768

CHUNKS = []
INDEX = faiss.IndexFlatIP(VECTOR_DIM)
DB_FILE = '/Users/hk/Bigproject/vector_db.json'
FAISS_FILE = '/Users/hk/Bigproject/vector_db.faiss'


def load_db():
    import json
    global CHUNKS, INDEX
    with open(DB_FILE, 'r') as f:
        CHUNKS = json.load(f)
    INDEX = faiss.read_index(FAISS_FILE)
    print(f'Loaded {len(CHUNKS)} chunks.')


def retrieve(query, top_n=5):
    embedding = ollama.embed(model=EMBEDDING_MODEL, input=query)['embeddings'][0]
    vec = np.array([embedding], dtype=np.float32)
    faiss.normalize_L2(vec)
    distances, indices = INDEX.search(vec, top_n)
    return [(CHUNKS[i], float(distances[0][j])) for j, i in enumerate(indices[0]) if i != -1]


def rag_search(query: str) -> str:
    retrieved = retrieve(query)
    context_blocks = []
    for chunk, _ in retrieved:
        label = f"[{chunk['source']} > {chunk['section']}]"
        context_blocks.append(f'{label}\n{chunk["text"]}')
    context = '\n\n'.join(context_blocks)

    response = ollama.chat(
        model=LANGUAGE_MODEL,
        messages=[{
            'role': 'system',
            'content': f'''You are a military tactics advisor. Use the provided doctrine to answer any tactical scenario. Cite sources inline.

Doctrine context:
{context}'''
        },
        {
            'role': 'user',
            'content': query
        }]
    )
    return response['message']['content']


# keep placeholders for now
def mgrs_convert(query: str) -> str:
    return "mgrs_convert placeholder"

def generate_pace(query: str) -> str:
    return "generate_pace placeholder"

def build_opord(query: str) -> str:
    return "build_opord placeholder"


# load DB when this file is imported
load_db()