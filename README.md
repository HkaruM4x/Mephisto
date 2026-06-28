# Mephisto

![Mephistopheles](https://upload.wikimedia.org/wikipedia/commons/0/02/Eug%C3%A8ne_Delacroix%2C_Mephistopheles_in_the_Air%2C_1828%2C_NGA_79166.jpg)

A local RAG (Retrieval-Augmented Generation) military AI agent with a terminal-style tactical dashboard. No cloud. No API keys. Everything runs on your machine via Ollama.

---

## What it does

You feed it military doctrine as `.txt` files. It chunks, embeds, and indexes them into a local vector database. Queries are routed to the appropriate tool — doctrine search, MGRS conversion, PACE comms planning, OPORD generation, intel fusion, or order of battle — and answered using a local LLM grounded in source material.

---

## Stack

| Component | Tech |
|---|---|
| Embedding model | `bge-base-en-v1.5` (768-dim, via Ollama) |
| Language model | `qwen2.5:3b` (via Ollama) |
| Vector store | FAISS `IndexFlatIP` (cosine similarity) |
| Server | Flask (`server.py`) |
| Frontend | `mephisto_dashboard.html` — terminal-style tactical UI |
| Runtime | Python, fully local / airgapped |

---

## Setup

**1. Install dependencies**
```bash
pip install ollama faiss-cpu numpy flask
```

**2. Pull the models**
```bash
ollama pull hf.co/CompendiumLabs/bge-base-en-v1.5-gguf
ollama pull qwen2.5:3b
```

**3. Add your doctrine**

Drop `.txt` files into the project directory. These become the knowledge base.

**4. Run**
```bash
python main.py        # NiceGUI chat UI
# or
python server.py      # Flask API + dashboard
```

On first run, Mephisto ingests and indexes all `.txt` files. Subsequent runs load the saved index instantly.

---

## How it works

```
.txt doctrine files
        |
   smart_chunk() — strips boilerplate, detects section headers
        |
   embedded → FAISS index (saved to disk)
        |
   user query → router.py picks tool by keyword
        |
   tool executes → LLM answers with doctrine context + citations
```

- Vectors are L2-normalized so inner product = cosine similarity
- Top-5 chunks are retrieved and injected as labeled context
- The LLM cites sources inline using `[filename > section]` format

---

## Dashboard modules

| Module | Route | Status |
|---|---|---|
| Doctrine Search | `rag` | Fully implemented |
| MGRS Convert | `mgrs` | Stub |
| PACE Plan | `pace` | Stub |
| OPORD Builder | `opord` | Stub |
| Intel Fusion | `intel` | Stub |
| Order of Battle | `orbat` | Stub |

The dashboard supports 4 color themes (green, blue, red, white) switchable at runtime.

---

## Router keywords

| Tool | Triggers on |
|---|---|
| `mgrs_convert` | mgrs, grid, coordinate |
| `generate_pace` | pace, comms |
| `build_opord` | opord, operations order, fragmentary |
| `rag_search` | *(default fallback)* |

---

## Project structure

```
Mephisto/
├── main.py                  # DB init, smart chunking, NiceGUI UI
├── server.py                # Flask API server (/query endpoint)
├── agent.py                 # run_mephisto(): routes query → tool → answer
├── router.py                # Keyword-based tool router
├── tools.py                 # Tool implementations (rag_search, stubs)
├── mephisto_dashboard.html  # Tactical terminal dashboard (standalone)
├── *.txt                    # Doctrine source documents
├── vector_db.json           # Persisted text chunks (auto-generated)
├── vector_db.faiss          # Persisted FAISS index (auto-generated)
└── .gitignore
```

---

## Branches

| Branch | Purpose |
|---|---|
| `main` | Stable release |
| `dev` | Active development |
