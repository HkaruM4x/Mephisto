# Mephisto

![Mephistopheles](https://upload.wikimedia.org/wikipedia/commons/0/02/Eug%C3%A8ne_Delacroix%2C_Mephistopheles_in_the_Air%2C_1828%2C_NGA_79166.jpg)

A local RAG (Retrieval-Augmented Generation) chatbot built to answer military tactics questions using real doctrine documents. No cloud. No API keys. Everything runs on your machine via Ollama.

---

## What it does

You feed it military doctrine as `.txt` files. It chunks, embeds, and indexes them into a local vector database. When you ask a tactical question, it retrieves the most relevant doctrine passages and uses a local LLM to generate actionable answers — always grounded in the source material.

---

## Stack

| Component | Tech |
|---|---|
| Embedding model | `bge-base-en-v1.5` (768-dim, via Ollama) |
| Language model | `qwen2.5:3b` (via Ollama) |
| Vector store | FAISS `IndexFlatIP` (cosine similarity) |
| Runtime | Python, fully local |

---

## Setup

**1. Install dependencies**
```bash
pip install ollama faiss-cpu numpy
```

**2. Pull the models**
```bash
ollama pull hf.co/CompendiumLabs/bge-base-en-v1.5-gguf
ollama pull qwen2.5:3b
```

**3. Add your doctrine**

Drop `.txt` files into the project directory. These are your knowledge base.

**4. Run**
```bash
python main.py
```

On first run, Mephisto ingests and indexes all `.txt` files. Subsequent runs load the saved index instantly.

---

## How it works

```
.txt doctrine files
        |
   chunked by paragraph
        |
   embedded → FAISS index
        |
   user query → top-5 retrieval
        |
   LLM answers with doctrine context
```

- Chunking is paragraph-based (`\n\n` splits)
- Vectors are L2-normalized so inner product = cosine similarity
- The LLM is instructed to always give actionable tactical guidance — no "I don't have enough information"

---

## Project structure

```
Mephisto/
├── main.py              # All logic: ingestion, embedding, retrieval, chat
├── *.txt                # Doctrine source documents
├── vector_db.json       # Persisted text chunks (auto-generated)
├── vector_db.faiss      # Persisted FAISS index (auto-generated)
└── .gitignore
```

---

## Branches

| Branch | Purpose |
|---|---|
| `main` | Stable release |
| `dev` | Active development |
