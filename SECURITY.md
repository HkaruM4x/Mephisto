# Security Audit — Mephisto
**Date:** 2026-12-21 (updated 2026-12-28)
**Scope:** `server.py`, `tools.py`, `agent.py`, `router.py`, `mephisto_dashboard.html`
**Status:** 24 of 25 fixed; 1 known limitation (S16)

> The findings below describe the code **as originally audited**. Each fixed entry notes what was changed.

---

## Severity Index

| ID | Severity | Title | Status |
|----|----------|-------|--------|
| S1 | CRITICAL | No authentication on any endpoint | ✅ Fixed — HTTP Basic auth on every route via `before_request`, `compare_digest`, password from env var |
| S2 | CRITICAL | Server bound to 0.0.0.0 | ✅ Fixed — bound to 127.0.0.1 |
| S3 | HIGH | `innerHTML` renders unsanitized user/LLM/document data | ✅ Fixed — `esc()` on all inserted values; plain-text output uses `textContent` |
| S4 | HIGH | `rag_search` puts doctrine chunks in the system prompt | ✅ Fixed — chunks moved to user message inside random-tag `wrap_untrusted()` |
| S5 | MEDIUM | In-memory-only state — no persistence, no integrity | ✅ Fixed — `state.json` written atomically (`0o600`); every field validated on load; units and reports survive restarts |
| S6 | MEDIUM | No rate limiting on LLM-backed endpoints | ✅ Fixed — `LLM_LOCK` serializes all Ollama calls (429 if busy); 64 KB body limit (413) |
| S7 | MEDIUM | `update_unit` skips classification validation | ✅ Fixed — shared `clean_classification()` for add and update |
| S8 | MEDIUM | Bare `except:` blocks silently swallow errors | ✅ Fixed — `stats()` uses `except (OSError, ValueError):`; export cleanup uses `except OSError:`; `except Exception:` around Ollama calls is intentional fallback, not a bare swallow |
| S9 | LOW | Hardcoded absolute paths leak username in errors | ✅ Fixed — all paths derived from `os.path.dirname(os.path.abspath(__file__))` in both `server.py` and `tools.py` |
| S10 | LOW | MGRS decode has no try/except — malformed input returns 500 | ✅ Fixed — `MGRSError` caught and returned as a user-facing error message |
| S11 | INFO | `main.py` is effectively dead code | ✅ Fixed — removed |
| S12 | INFO | No `requirements.txt` | ✅ Fixed — `requirements.txt` with pinned versions, Python 3.12, `pip-audit` run. Accepted risk: CVE-2026-137940 (Pillow `ImageMath`, not used by this project, no fix released) |
| S13 | MEDIUM | FAISS index and chunk file have no integrity check | ✅ Fixed — SHA-256 hashes stored in `db_hashes.json`; verified on every load |
| S14 | MEDIUM | Ollama version and model files not verified | ✅ Fixed — `ollama_check.py` verifies version ≥ 0.35.0 (CVE-2026-103663) and model digest on startup |
| S15 | MEDIUM | No audit log | ✅ Fixed — `audit.log` records method, path, status code for every request |
| S16 | MEDIUM | Intel Fusion can be fooled by fake reports that agree with each other | Known limitation — see §S16 below |
| S17 | INFO | No automated red-team tests | ✅ Fixed — `redteam.py` covers all fixed findings. S3 (XSS prevention) still requires a manual browser check; automated tests cannot render HTML |
| S18 | LOW | RAG answers questions outside loaded doctrine | ✅ Fixed — `MIN_SCORE` threshold refuses off-topic queries with "Not covered" |
| S19 | MEDIUM | Order of Battle grid never validated on add or update | ✅ Fixed — `clean_grid()` checks it with the mgrs library; found in manual testing |
| S20 | MEDIUM | Markup in PDF/DOCX export rendered as HTML | ✅ Fixed — `escape()` applied to all text; `_strip_controls()` removes control chars |
| S21 | MEDIUM | Router substring false-positives ("platoon" → mgrs_convert) | ✅ Fixed — geo tools only triggered when query contains an MGRS grid or lat/lon pair |
| S22 | LOW | First-run build crashes on non-UTF-8 bytes or indexes requirements.txt | ✅ Fixed — `errors='replace'`; `requirements.txt` explicitly skipped |
| S23 | HIGH | Server starts without a password, exposing all routes | ✅ Fixed — `_require_password()` exits with a clear message if `MEPHISTO_PASSWORD` is missing or blank |
| S24 | HIGH | No CSRF protection on state-mutating POST routes | ✅ Fixed — `before_request` returns 403 for any POST with a foreign `Origin` header |
| S25 | MEDIUM | Wrong input types cause 500 instead of 400 | ✅ Fixed — `_get_json_object()`, `_str()`, `_opt_str()` validate all JSON POST bodies |

---

## Findings

### S1 — CRITICAL: No authentication on any endpoint
**File:** `server.py`

Every route is completely open with no authentication, API key, or session check:

| Route | Risk |
|-------|------|
| `POST /query` | Query the LLM with arbitrary input |
| `POST /opord` | Generate operations orders |
| `POST /export/opord/docx` | Download DOCX exports |
| `POST /export/opord/pdf` | Download PDF exports |
| `POST /orbat/add` | Add units to order of battle |
| `POST /orbat/update/<id>` | Modify any unit |
| `POST /orbat/delete/<id>` | Delete any unit |
| `POST /intel/ingest` | Inject intel reports |
| `POST /intel/fuse` | Trigger LLM fusion |
| `POST /intel/clear` | Wipe all intel reports |
| `POST /pace/check` | Trigger LLM PACE analysis |

Combined with S2, anyone on the local network can do all of the above.

---

### S2 — CRITICAL: Server bound to all interfaces
**File:** `server.py:388`

```python
app.run(host='0.0.0.0', port=5001, debug=False)
```

`0.0.0.0` binds to every network interface. Anyone on the same LAN (or any network the host is connected to) can reach the server on port 5001.

`debug=False` is correct — Werkzeug debug mode would expose an interactive Python shell (remote code execution). Do not change this.

**Recommended fix:** Change to `host='127.0.0.1'` for local-only access unless external access is explicitly required.

---

### S3 — HIGH: `innerHTML` renders unsanitized user/LLM/document data
**File:** `mephisto_dashboard.html`

7 of 8 `innerHTML` assignments write data that originates from user input, LLM output, or ingested document text. None use `textContent` or a sanitizer.

| Line | Data source | Origin |
|------|------------|--------|
| `1859` | `data.answer` from `/query` | LLM output (which includes retrieved document text) |
| `1897` | `data.answer` from `/query` | Same — second submit path (`submitToolNormal`) |
| `2179` | `entry.analyst_text` + `entry.doctrine_notes` | User input + LLM output |
| `2241` | `data.assessment` from `/pace/check` | LLM output |
| `2300` | `data.id` + `text.substring(0,80)` + rating values | User input directly in template literal |
| `2345` | `a.assessment` from `/intel/fuse` | LLM output |
| `2405` | `units.map(orbatUnitRowHTML)` | User-entered callsign, grid values stored and re-rendered |

Line `2361` assigns a literal empty string — safe.

If the LLM or a document chunk ever outputs `<script>`, `<img onerror=...>`, or similar, it executes in the browser.

**Recommended fix:** Use `textContent` for plain text. For structured HTML output, sanitize with DOMPurify before assigning to `innerHTML`.

---

### S4 — HIGH: `rag_search` does not apply prompt injection mitigation
**File:** `tools.py:55–77`

`wrap_untrusted()` was applied to OPORD analyst text (`server.py:177`) and Intel Fusion reports (`tools.py:287`), but `rag_search` passes both the user query and document chunks into the LLM with no wrapping:

```python
# tools.py:67 — system message
# Retrieved document chunks injected directly via f-string — no sandboxing
content: f'...Doctrine context:\n{context}'

# tools.py:74 — user message
# User query passed raw
content: query
```

A crafted query or a document chunk containing instruction-like text can attempt to override the system prompt.

The PACE check prompt (`tools.py:255`) also f-string interpolates `transports` and `conflicts` directly, though those come from validated form fields so risk is lower.

---

### S5 — MEDIUM: State is in-memory only
**File:** `tools.py:13`

```python
ORDER_OF_BATTLE = []
INGESTED_REPORTS = []
```

Both lists are plain Python module-level variables. A server restart wipes all units and intel reports. There is no persistence, no integrity check, and no audit trail for changes.

---

### S6 — MEDIUM: No rate limiting on LLM-backed endpoints
**File:** `server.py`

`/query`, `/opord`, `/intel/fuse`, and `/pace/check` all call Ollama synchronously. An accidental loop or deliberate flooding can pin CPU/RAM indefinitely. The `/api/stats` endpoint exposes resource metrics but enforces nothing.

**Recommended fix:** Use `flask-limiter` to add per-IP rate limits on LLM endpoints.

---

### S7 — MEDIUM: `update_unit` skips classification validation
**File:** `tools.py:333–339`

`/orbat/add` enforces `VALID_CLASSIFICATION = {'friendly', 'threat'}` (`server.py:299`). `update_unit` does not:

```python
def update_unit(unit_id, callsign=None, classification=None, grid=None):
    for u in ORDER_OF_BATTLE:
        if u["id"] == unit_id:
            if classification: u["classification"] = classification  # no validation
```

An arbitrary string can be set as classification via `/orbat/update/<id>`.

---

### S8 — MEDIUM: Bare `except:` blocks silently swallow errors
**File:** `server.py:139`

```python
try:
    with open('/sys/class/thermal/thermal_zone0/temp') as f:
        temp = int(f.read().strip()) / 1000.0
except:   # catches SystemExit, KeyboardInterrupt, everything
    pass
```

Several other locations use `except Exception` and silently continue. This can mask real failures and makes debugging harder. Use specific exception types (`FileNotFoundError`, `OSError`, etc.).

---

### S9 — LOW: Hardcoded absolute paths leak username
**Files:** `tools.py:24–25`, `server.py:13–15`, `main.py:17–18`

```python
DB_FILE  = '/Users/hk/Bigproject/vector_db.json'
FAISS_FILE = '/Users/hk/Bigproject/vector_db.faiss'
PROJECT_DIR = '/Users/hk/Bigproject'
```

Not a direct exploit, but any exception traceback or error message that includes these paths leaks the local username. The code is also non-portable.

**Recommended fix:** Use `pathlib.Path(__file__).parent` to derive paths relative to the script location.

---

### S10 — LOW: MGRS decode has no error handling
**File:** `tools.py:93`

```python
raw = mgrs_match.group(0).replace(" ", "")
lat, lon = m.toLatLon(raw.encode())  # no try/except
```

A regex-matched but structurally invalid MGRS string will raise an exception from the `mgrs` library, returning an unhandled 500 to the client.

---

### S11 — INFO: `main.py` is effectively dead code
**File:** `main.py`

`main.py` is not imported by any other module. `server.py` imports `run_mephisto` from `agent.py` and `retrieve` from `tools.py` — the equivalent functions in `main.py` are never called. The DB-building logic in `main.py:88–184` is duplicated in `server.py:88–109`.

The only functional use is running `python main.py` directly as a CLI chat loop (`main.py:172`). If that CLI mode is not being used, `main.py` can be removed to reduce maintenance surface.

---

### S12 — INFO: No `requirements.txt`
No dependency file exists in the project. This means:
- Reproducible installs are not possible
- `pip-audit` and similar tools cannot scan for known CVEs in dependencies
- A fresh `pip install` may pull different (potentially vulnerable) package versions

**Recommended fix:** Run `pip freeze > requirements.txt` and commit it.

---

## Recommended Tooling

| Tool | Purpose | Install |
|------|---------|---------|
| `bandit` | Python static analysis — catches bare excepts, insecure patterns | `pip install bandit` → `bandit -r .` |
| `pip-audit` | Scans dependencies for known CVEs | `pip install pip-audit` → `pip-audit` |
| `semgrep` | Advanced pattern scanning, Flask-specific rules | `pip install semgrep` → `semgrep --config=p/flask .` |
| `detect-secrets` | Finds accidentally committed secrets/keys | `pip install detect-secrets` → `detect-secrets scan > .secrets.baseline` |

---

## S16 — Known Limitation: Intel Fusion source independence

Intel Fusion uses worst-case NATO admiralty scoring across supporting reports: faked or low-quality reports can only drag a confidence rating down, never raise it. An attacker who injects reports cannot manufacture a high-confidence assessment.

However, the system has no way to detect whether multiple reports describing the same event are genuinely independent. A single source that submits the same observation twice under two different report IDs will cause the LLM to treat it as corroboration and may produce an assessment that overstates certainty. The confidence score reflects the analyst-assigned ratings, not actual source independence.

This is an inherent limitation of the current design (no source-identity tracking) rather than an exploitable vulnerability. Mitigations would require analyst-level controls (source registry, deduplication) outside the scope of this codebase.
