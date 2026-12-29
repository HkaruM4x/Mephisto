# Mephisto


A local RAG (Retrieval-Augmented Generation) military AI agent with a terminal-style tactical dashboard. No cloud. No API keys. Everything runs on your machine via Ollama.

---

## What it does

You feed it military doctrine as `.txt` files. It chunks, embeds, and indexes them into a local vector database. Queries are routed to the appropriate tool — doctrine search, MGRS conversion, PACE comms planning, OPORD generation, intel fusion, or order of battle — and answered using a local LLM grounded in source material.

---

## Stack

| Component | Tech |
|---|---|
| Embedding model | `bge-base-en-v1.5` (768-dim, via Ollama) |
| Language model | `qwen2.5:7b-instruct` (via Ollama) |
| Vector store | FAISS `IndexFlatIP` (cosine similarity) |
| Server | Flask (`server.py`, port 5001) |
| Frontend | `mephisto_dashboard.html` — terminal-style tactical UI |
| Runtime | Python, fully local / airgapped |

---

## Setup

**0. Requirements**

Python 3.12. Ollama must be installed and running.

**1. Install dependencies**
```bash
pip install -r requirements.txt
```

**2. Set a password**
```bash
export MEPHISTO_PASSWORD=<your-password>
```
The server refuses to start without this.

**3. Pull the models**
```bash
ollama pull hf.co/CompendiumLabs/bge-base-en-v1.5-gguf
ollama pull qwen2.5:7b-instruct
```

**4. Add your doctrine**

Drop `.txt` files into the project directory. These become the knowledge base.

**5. Run**
```bash
python server.py      # Flask API + dashboard at http://localhost:5001
```

On first run, Mephisto ingests and indexes all `.txt` files. Subsequent runs load the saved index instantly.

**To expand the corpus without a full rebuild:**
```bash
python append_docs.py
```
Backs up the existing index, embeds only new files, and appends them — existing vectors are never touched.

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

## Features

**Doctrine Search** — Retrieves the top-5 most semantically similar doctrine chunks from the vector database and passes them as labeled context to the LLM. The model answers with inline citations in `[source > section]` format, grounded in actual FM/ATP content.

**MGRS Convert** — Bidirectional MGRS ↔ lat/lon conversion, great-circle distance and bearing between two points (haversine), and structural breakdown of a grid string into its zone/band/100k-square/easting/northing components. Input can be a raw grid, a coordinate pair, or natural language.

**PACE Plan Generator** — Presents an editable 4-tier PACE (Primary/Alternate/Contingency/Emergency) communications plan pre-filled with a fictional CEOI-style default using four distinct transport types (FM Radio, Satellite, Wire, Visual Signal). A rule-based redundancy check compares transport types across all tiers and flags conflicts; the LLM is only called to explain a detected conflict in doctrine-grounded language — it is never invoked when the plan is clean.

**OPORD Builder** — Accepts analyst text for each of the five standard OPORD paragraphs (Situation, Mission, Execution, Sustainment, Command & Signal), retrieves the 3 most relevant doctrine chunks per paragraph, and generates 1–2 sentences of doctrinal considerations for each. Outputs can be exported as a formatted DOCX or PDF. Each paragraph is processed independently so a failure in one does not affect the others.

**Intel Fusion** — Ingests multiple intelligence reports, each tagged with a NATO Admiralty-scale reliability (A–F) and credibility (1–6) rating supplied by the analyst. A dedicated fuse step sends all reports to the LLM, which groups them into distinct assessments. Each assessment's confidence tag is computed deterministically by taking the worst-case reliability and credibility across its supporting reports — the model never infers a confidence level.

**Order of Battle** — Maintains a live unit registry with full CRUD operations (add, update, delete). Units (callsign, classification, grid) and ingested intel reports are saved to `state.json` on every change and reloaded automatically on startup — no data is lost on restart. Every field is validated on load; a damaged or structurally invalid file causes the server to exit rather than load corrupt state. The dashboard displays the roster and allows adding/editing/removing entries via the `/orbat/*` API routes.

---

## Dashboard modules

| Module | Route | Status |
|---|---|---|
| Doctrine Search | `rag` | Fully implemented |
| MGRS Convert | `mgrs` | Fully implemented |
| PACE Plan | `pace` | Fully implemented |
| OPORD Builder | `opord` | Fully implemented |
| Intel Fusion | `intel` | Fully implemented |
| Order of Battle | `orbat` | Fully implemented |

The dashboard supports 4 color themes (green, blue, red, white) switchable at runtime.

---

## Router keywords

Priority order — first match wins. All three geo tools require the query to contain an MGRS grid or a decimal lat/lon pair; without one the query falls through to `rag_search`.

| Tool | Triggers on |
|---|---|
| `distance_bearing` | MGRS grid or lat/lon pair present, plus "distance" or "bearing" |
| `grid_overlay` | MGRS grid or lat/lon pair present, plus "zone", "square", "breakdown", "grid zone", or "100k square" |
| `mgrs_convert` | any query containing an MGRS grid or decimal lat/lon pair |
| `rag_search` | *(default fallback — everything without coordinates)* |

This prevents substring false-positives such as "platoon" matching "lat" or "march pace" matching "pace".

---

## Doctrine corpus

1,175 chunks indexed across 9 sources:

- FM 6-02 — Signal Support to Operations
- ATP 6-02.53 — Techniques for Tactical Radio Operations
- ATP 4-25.13 — Casualty Evacuation
- ATP 3-21.18 — Foot Marches
- FM 6-0 — Commander and Staff Organization and Operations
- FM 3-90 — Tactics
- FM 3-21.8 — The Infantry Rifle Platoon and Squad
- FM 3-25.26 — Map Reading and Land Navigation
- B2H0373XQ-DM Ambush Patrol

---

## Design philosophy

- **Rule-based first, LLM only where it adds real value.** Routing is deterministic keyword matching. The PACE redundancy check is a Python comparison — the model only explains a conflict that the code already proved exists. The Intel Fusion confidence score is computed by deterministic worst-case logic, never inferred.
- **Fail-soft throughout.** A failure in one OPORD paragraph doesn't take down the others. A failed LLM call in Intel Fusion falls back to treating each report as its own assessment rather than crashing. Each tool is independently contained.
- **Persistent where it matters.** Order of Battle units and Intel Fusion reports survive server restarts. Both are written atomically to `state.json` (owner-read-only) on every change and loaded back on startup. Every field is validated on load — a structurally invalid file causes a clean exit rather than loading corrupt data.
- **Centralized, swappable model config.** `LANGUAGE_MODEL` in `tools.py` is a single constant referenced everywhere. Swapping the chat model for edge deployment is a one-line change.

---

## Project structure

```
Mephisto/
├── server.py                # Flask API server (all routes, port 5001)
├── agent.py                 # run_mephisto(): routes query → tool → answer
├── router.py                # Keyword-based tool router
├── tools.py                 # Tool implementations + unit/report state
├── mephisto_dashboard.html  # Tactical terminal dashboard (standalone)
├── *.txt                    # Doctrine source documents
├── vector_db.json           # Persisted text chunks (auto-generated)
├── vector_db.faiss          # Persisted FAISS index (auto-generated)
├── state.json               # Persisted units + intel reports; validated on load (auto-generated)
└── .gitignore
```

---

## Branches

| Branch | Purpose |
|---|---|
| `main` | Stable release |
| `dev` | Active development |
