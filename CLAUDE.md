# Bigproject — Military Doctrine RAG Chatbot

## What this is
A local RAG (Retrieval-Augmented Generation) chatbot that answers military tactics questions using ingested doctrine documents. Everything runs locally via Ollama — no external APIs.

## Architecture
- **Embedding model:** `hf.co/CompendiumLabs/bge-base-en-v1.5-gguf` (768-dim, via Ollama)
- **Language model:** `qwen2.5:3b` (via Ollama)
- **Vector store:** FAISS `IndexFlatIP` with L2-normalized vectors (cosine similarity)
- **Persistence:** `vector_db.json` (text chunks) + `vector_db.faiss` (index)

## Key files
- `main.py` — all logic: ingestion, embedding, retrieval, chat loop
- `vector_db.json` / `vector_db.faiss` — persisted vector DB (auto-generated, do not hand-edit)
- `*.txt` — doctrine source documents ingested on first run

## How it works
1. On first run, all `.txt` files in the project dir are chunked by double-newline and embedded into FAISS.
2. On subsequent runs, the saved DB is loaded directly (fast).
3. Old format (list of `[chunk, embedding]` pairs) is auto-migrated to the new split-file format on load.
4. At query time, top-5 chunks are retrieved by cosine similarity and injected as context into the LLM system prompt.

## Running
```
python main.py
```
Requires Ollama running locally with both models pulled.

## Notes
- Chunking is paragraph-based (`\n\n` splits). Chunk quality directly affects retrieval quality.
- The system prompt instructs the model to always give actionable tactical guidance — never refuse due to missing info.
- `top_n=5` in `retrieve()` controls how many chunks are passed as context.
