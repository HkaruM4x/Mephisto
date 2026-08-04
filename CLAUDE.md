# Bigproject — Military Doctrine RAG Chatbot (Mephisto)

## What this is
A local RAG (Retrieval-Augmented Generation) chatbot that answers military tactics questions using ingested doctrine documents. Everything runs locally via Ollama — no external APIs. The agent is called **Mephisto**.

## Architecture
- **Embedding model:** `hf.co/CompendiumLabs/bge-base-en-v1.5-gguf` (768-dim, via Ollama)
- **Language model:** `qwen2.5:7b-instruct` (via Ollama)
- **Vector store:** FAISS `IndexFlatIP` with L2-normalized vectors (cosine similarity)
- **Persistence:** `vector_db.json` (text chunks) + `vector_db.faiss` (index)
- **UI:** NiceGUI terminal-style chat (black background, green text)

## Key files
- `main.py` — DB init, smart chunking, NiceGUI UI, async chat handler
- `server.py` — Flask API server; exposes `/query` endpoint consumed by the dashboard
- `agent.py` — `run_mephisto()`: routes query → calls the right tool → returns `{routed_to, answer}`
- `router.py` — keyword-based router: picks tool based on query content
- `tools.py` — tool implementations: `rag_search`, `mgrs_convert`, `generate_pace`, `build_opord`, `intel_fusion`, `order_of_battle`; loads the vector DB on import
- `mephisto_dashboard.html` — standalone tactical terminal dashboard; 6 module menu, color themes, radar/waveform visuals
- `vector_db.json` / `vector_db.faiss` — persisted vector DB (auto-generated, do not hand-edit)
- `*.txt` — doctrine source documents ingested on first run

## How it works
1. On first run, all `.txt` files in the project dir are chunked via `smart_chunk()` and embedded into FAISS.
2. On subsequent runs, the saved DB is loaded directly (fast). `tools.py` loads the DB on import.
3. Old formats (v1: `[chunk, embedding]` pairs; v2: plain strings) are rejected with a prompt to rebuild.
4. Each user query goes through `run_mephisto()`:
   - `router.py` picks a tool by keyword matching
   - The tool is called and returns a string answer
   - UI displays `[routed_to]\nanswer`
5. Default tool is `rag_search`: retrieves top-5 chunks by cosine similarity and injects them as labeled context into the LLM prompt with inline citation instructions.

## Router keywords
| Tool | Keywords |
|------|----------|
| `distance_bearing` | distance, bearing |
| `grid_overlay` | zone, square, breakdown, grid zone, 100k square |
| `mgrs_convert` | mgrs, grid, coordinate, convert, lat, lon, latitude, longitude; or bare MGRS regex |
| `generate_pace` | pace, comms, comms plan |
| `build_opord` | opord, operations order, fragmentary |
| `rag_search` | *(default fallback)* |

## Tool status
- `rag_search` — fully implemented
- `mgrs_convert` — fully implemented (MGRS ↔ lat/lon, distance/bearing, grid breakdown)
- `generate_pace` — fully implemented (editable PACE plan, rule-based redundancy check)
- `build_opord` — fully implemented (5-paragraph OPORD, doctrine retrieval per paragraph, DOCX/PDF export)
- `intel_fusion` — fully implemented (multi-report ingestion, NATO Admiralty scoring, LLM synthesis)
- `order_of_battle` — fully implemented (CRUD unit registry via `/orbat/*` API routes)

## Dashboard modules (mephisto_dashboard.html)
- 6 menu items: Doctrine Search, MGRS Convert, PACE Plan, OPORD Builder, Intel Fusion, Order of Battle
- Menu items highlight and scale on hover only (no persistent active state)
- 4 color themes switchable at runtime: green, blue, red, white
- Routes: `rag`, `mgrs`, `pace`, `opord`, `intel`, `orbat`
- Each route maps to a `TOOL_META` entry (title + subtitle) and navigates to the tool view via hash routing

## Smart chunking (`smart_chunk` in main.py)
- Strips BOM and boilerplate (lines repeated 3+ times, lone page numbers, "(continued)" lines)
- Detects section headers (short, capitalized, no trailing punctuation, ≤8 words, not a learning objective code)
- Short headers (≤3 words) or ALL CAPS → major section; longer headers → minor section
- Each chunk is a dict: `{"text": ..., "source": filename, "section": "major > minor"}`
- Chunks shorter than 50 chars are discarded

## Running
```
python main.py
```
Requires Ollama running locally with both models pulled.

## Notes
- `top_n=5` in `retrieve()` controls how many chunks are passed as context.
- The system prompt instructs the model to cite sources inline using the `[source > section]` label.
- The UI uses Roboto font, `sanitize=False` on `ui.html()` for rendering responses, and scrolls to bottom after each reply.
