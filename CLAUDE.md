# Bigproject — Military Doctrine RAG Chatbot (Mephisto)

## What this is
A local RAG (Retrieval-Augmented Generation) chatbot that answers military tactics questions using ingested doctrine documents. Everything runs locally via Ollama — no external APIs. The agent is called **Mephisto**.

## Architecture
- **Embedding model:** `hf.co/CompendiumLabs/bge-base-en-v1.5-gguf` (768-dim, via Ollama)
- **Language model:** `qwen2.5:7b-instruct` (via Ollama)
- **Vector store:** FAISS `IndexFlatIP` with L2-normalized vectors (cosine similarity)
- **Persistence:** `vector_db.json` (text chunks) + `vector_db.faiss` (index) + `state.json` (units + intel reports; written atomically, owner-only, every field validated on load)
- **UI:** `mephisto_dashboard.html` — terminal-style tactical dashboard (black background, green text)
- **Auth:** HTTP Basic auth; password from `MEPHISTO_PASSWORD` env var (server exits if missing/blank)

## Key files
- `server.py` — Flask API server (port 5001, 127.0.0.1); all routes, DB auto-build on cold start
- `agent.py` — `run_mephisto()`: routes query → calls the right tool → returns `{routed_to, answer}`
- `router.py` — keyword-based router: routes to geo tools only when a coordinate is present
- `tools.py` — tool implementations: `rag_search`, `mgrs_convert`, `distance_bearing`, `grid_overlay`; loads the vector DB and saved state on import
- `mephisto_dashboard.html` — standalone tactical terminal dashboard; 6 module menu, color themes, radar/waveform visuals
- `vector_db.json` / `vector_db.faiss` — persisted vector DB (auto-generated, do not hand-edit)
- `state.json` — persisted units and intel reports; validated on load (auto-generated)
- `*.txt` — doctrine source documents ingested on first run

## How it works
1. On first run, all `.txt` files in the project dir (except `requirements.txt`) are chunked via `smart_chunk()` and embedded into FAISS.
2. On subsequent runs, the saved DB is loaded directly (fast). `tools.py` loads the DB on import.
3. Old formats (v1: `[chunk, embedding]` pairs; v2: plain strings) are rejected with a prompt to rebuild.
4. Each user query goes through `run_mephisto()`:
   - `router.py` picks a tool by keyword + coordinate matching
   - The tool is called and returns a string answer
   - Server returns `{routed_to, answer}`
5. Default tool is `rag_search`: retrieves top-5 chunks by cosine similarity and injects them as labeled context into the LLM prompt with inline citation instructions.

## Router keywords
All three geo tools require the query to contain an MGRS grid or decimal lat/lon pair. Without one the query goes to `rag_search`.

| Tool | Triggers on |
|------|-------------|
| `distance_bearing` | coordinate present + "distance" or "bearing" |
| `grid_overlay` | coordinate present + "zone", "square", "breakdown", "grid zone", or "100k square" |
| `mgrs_convert` | any query containing an MGRS grid or decimal lat/lon pair |
| `rag_search` | *(default fallback)* |

## Tool status
- `rag_search` — fully implemented (retrieval + LLM synthesis, off-topic refusal)
- `mgrs_convert` — fully implemented (MGRS ↔ lat/lon, invalid grid handled gracefully)
- `distance_bearing` — fully implemented (haversine distance + initial bearing)
- `grid_overlay` — fully implemented (structural grid breakdown)
- PACE plan — fully implemented via `/pace/*` routes (editable plan, rule-based redundancy check)
- OPORD builder — fully implemented via `/opord` and `/export/opord/*` routes (5-paragraph OPORD, DOCX/PDF export)
- Intel fusion — fully implemented via `/intel/*` routes (multi-report ingestion, NATO Admiralty scoring, LLM synthesis; persists across restarts)
- Order of battle — fully implemented via `/orbat/*` routes (CRUD unit registry; persists across restarts)

## Dashboard modules (mephisto_dashboard.html)
- 6 menu items: Doctrine Search, MGRS Convert, PACE Plan, OPORD Builder, Intel Fusion, Order of Battle
- Menu items highlight and scale on hover only (no persistent active state)
- 4 color themes switchable at runtime: green, blue, red, white
- Routes: `rag`, `mgrs`, `pace`, `opord`, `intel`, `orbat`
- Each route maps to a `TOOL_META` entry (title + subtitle) and navigates to the tool view via hash routing

## Smart chunking (`smart_chunk` in `server.py`)
- Strips BOM and boilerplate (lines repeated 3+ times, lone page numbers, "(continued)" lines)
- Detects section headers (short, capitalized, no trailing punctuation, ≤8 words, not a learning objective code)
- Short headers (≤3 words) or ALL CAPS → major section; longer headers → minor section
- Each chunk is a dict: `{"text": ..., "source": filename, "section": "major > minor"}`
- Chunks shorter than 50 chars are discarded

## Running
```
export MEPHISTO_PASSWORD=<your-password>
python server.py
```
Requires Ollama running locally with both models pulled.

## Notes
- `top_n=5` in `retrieve()` controls how many chunks are passed as context.
- The system prompt instructs the model to cite sources inline using the `[source > section]` label.
- Server binds to `127.0.0.1:5001` only. PACE and OPORD routes bypass the agent/router entirely.
