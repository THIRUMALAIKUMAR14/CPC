<<<<<<< HEAD
# Label Declaration Screening

This tool screens a photo of a packaged-commodity label against the label-declaration rules of the
**Legal Metrology (Packaged Commodities) Rules, 2011**. It reads the label with OCR, extracts the
declarations (manufacturer, net quantity, MRP, dates, consumer care and so on), and evaluates all 49
in-force rules in `backend/rules/rules.json`. It then shows a status for every rule, with evidence and the rule text.

> Preliminary screening only. It is not a legal determination. OCR can misread text, so confirm findings on the physical label.

Everything runs locally and offline. The Gemini LLM fallback is optional and off by default.

---

## Requirements

| Tool | Version | Notes |
|---|---|---|
| Python | **3.10 or 3.11** | PaddlePaddle 2.6.2 has no wheels for 3.12+. A conda env's Python works too. |
| Node.js | 18+ (tested on 24) | Vite 8 needs Node 20.19+ or 22.12+ |
| OS | Windows 10/11 or Linux | Linux barcode reading needs `sudo apt install libzbar0` (optional) |

About 1 GB of disk is needed for the Python packages and 85 MB for `node_modules`. The OCR models (about 16 MB) download to
`~/.paddleocr` on first use.

## Setup (once)

Windows:
```bat
setup.bat                                   :: uses "py -3.11" or "py -3.10"
setup.bat C:\path\to\python3.11\python.exe  :: or name the interpreter explicitly
```
Linux / macOS / Git Bash:
```bash
./setup.sh                    # finds python3.11 / python3.10
./setup.sh /usr/bin/python3.11
```
Setup creates `backend/.venv`, installs `backend/requirements.txt`, and reduces OpenCV to a single
headless build (paddleocr pulls in three). It also installs the optional extras, copies the `.env.example`
files, and runs `npm install` in `frontend/`.

## Run

Use two terminals:
```bat
run_backend.bat        :: or ./run_backend.sh   -> API on http://localhost:8000 (docs: /docs)
run_frontend.bat       :: or ./run_frontend.sh  -> dashboard on http://localhost:5173
```
The OCR model loads in the background when the backend starts. The header shows "OCR loading…" until it is
ready, which takes about 5 s once the models are cached.

Command-line pipeline, without the UI:
```bash
cd backend
.venv/Scripts/python scripts/make_synthetic_label.py                         # writes data/samples/synthetic_label.png
.venv/Scripts/python scripts/run_pipeline.py data/samples/synthetic_label.png  # raw OCR, packet JSON, rule results
.venv/Scripts/python scripts/run_pipeline.py label.jpg --facts '{"commodity_category": "food"}' --json
```
On Linux, use `.venv/bin/python` instead of `.venv/Scripts/python`.

### Optional: Docker
```bash
docker compose up --build     # dashboard http://localhost:5173, API http://localhost:8000
```

## Test

```bash
backend/.venv/Scripts/python -m pytest backend/tests -q     # 154 tests; no OCR model needed
backend/.venv/Scripts/python backend/scripts/verify_api.py  # real uvicorn + real OCR, end to end (port 8000 must be free)
backend/.venv/Scripts/python backend/scripts/smoke_ocr.py   # PaddleOCR smoke test
cd frontend && npm run build && npm run lint
```
The engine tests run 25 OCR-line fixtures (`backend/tests/fixtures/*.json`) through extraction, facts and the
engine. Each fixture lists the expected status per rule. To add a scenario, drop in a new JSON file; the test picks it up automatically.

## Configuration

`backend/.env` (all optional; see `backend/.env.example`):

| Variable | Default | Meaning |
|---|---|---|
| `ENABLE_LLM` / `GEMINI_API_KEY` / `GEMINI_MODEL` | `false` / empty / `gemini-3.8-flash` | LLM fallback for fields the rule-based extractor missed |
| `OCR_CONF_THRESHOLD` | `0.80` | Below this, a found declaration is `OCR_UNCERTAIN` instead of `DETECTED` |
| `OCR_LANG`, `OCR_USE_GPU` | `en`, `false` | PaddleOCR settings |
| `OCR_WARMUP_ON_STARTUP` | `true` | Load the model when the server starts |
| `MAX_UPLOAD_MB` | `15` | Upload size limit |
| `CORS_ORIGINS` | `http://localhost:5173,...` | Allowed dashboard origins |

`frontend/.env` holds `VITE_API_URL=http://localhost:8000`.

## Architecture

```
                      browser (React + Tailwind, :5173)
   upload / camera ──► POST /api/analyze        edit facts / fields ──► POST /api/reevaluate
                              │                                                │
 ┌─────────────────── FastAPI backend (:8000) ─────────────────────────────────┼────────┐
 │                            ▼                                                │        │
 │  ocr/preprocess ── decode (EXIF), quality metrics, resize/CLAHE             │        │
 │        │                                                                    │        │
 │  ocr/ocr_engine ── PaddleOCR singleton ──► OCR lines (text, confidence, bbox)│        │
 │        │                                                                    │        │
 │  ocr/visual ────── barcode (pyzbar → OpenCV), veg/non-veg dot, contrast     │        │
 │        │                                                                    │        │
 │  extraction/ ───── rows → anchors (rules.json accept_anchors, fuzzy)        │        │
 │   extractor         → packet: manufacturer_*, net_quantity, mrp, mfg_date,  │        │
 │   llm_extractor     consumer_care_*, ... (optional Gemini fill-in)          │        │
 │        │                                                                    │        │
 │  engine/facts_builder ── user > auto > assumed > default > unknown  ◄───────┘        │
 │        │                                                                             │
 │  engine/engine ── for each of 49 rules:                                              │
 │     R26 exemptions → R3 chapter test → applicable_when → exempt_when (tri-state)     │
 │     → special cases → manual/visual (REVIEW) → validator → OCR confidence adjustment │
 │        │                                                                             │
 │  report (JSON) ── stored in data/results/<id>/ ──► GET /api/report/<id>/pdf          │
 └──────────────────────────────────────────────────────────────────────────────────────┘
        rules/rules.json (read-only; validated by rules/rules.schema.json at startup)
```

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | OCR readiness, rules version and count, barcode backend, PDF and LLM availability |
| `POST /api/analyze` | multipart `file` (one photo) and/or `files` (up to 6 photos of one packet, primary first), plus optional `sides` (JSON list, e.g. `["Front","Back"]`) and `facts` (JSON object). Returns the full report; `images[]` lists each photo and every OCR line carries `image_index`. |
| `POST /api/reevaluate` | `{analysis_id, facts, field_overrides}`. Re-runs facts and rules without OCR. |
| `GET /api/analysis/{id}`, `GET /api/analysis/{id}/image?index=N` | Stored report and photo N (default 0 = primary) |
| `GET /api/report/{id}/pdf` | PDF report (ReportLab) |
| `GET /api/rules`, `POST /api/rules/reload` | Rule reference. Reload re-validates; an invalid file keeps the old rules. |

## Status meanings

| Status | Meaning |
|---|---|
| **DETECTED** | The rule applies, and the declaration was found with sufficient OCR confidence and passed its format checks. |
| **MISSING** | The rule applies, the declaration was not found, and the image was good enough to rely on its absence. |
| **REVIEW_REQUIRED** | A format or content issue was found, or the rule needs visual or human judgement, or an applicability fact is unknown ("confirm <fact>"). |
| **NOT_APPLICABLE** | The applicability condition is not met or an exemption applies. Other-law notes (FSS Act, Drugs & Cosmetics Rules) are shown. |
| **OCR_UNCERTAIN** | A candidate was seen with low OCR confidence, or the image is too poor to conclude MISSING. |

**Facts** decide applicability. Each fact is marked with its source:
- *auto*: inferred from the label, e.g. category from keywords, quantity kind, imported.
- *assumed*: situational facts that are invisible on a label, such as e-commerce sale, returnable bottle or sticker. These are assumed false and listed so you can change them.
- *you*: set by you in the dashboard.
- *unknown*: a rule that depends on an unknown fact becomes REVIEW_REQUIRED and names the fact to confirm.

## Known limitations

- **English OCR only.** The PaddleOCR `en` model does not read Devanagari, so Hindi-only declarations are
  missed and R9_4 only detects English.
- **Visual and manual rules are never automatic.** These are text height (Table-I), letter width, clear space,
  contrast, veg/non-veg dot, stickers, legibility and corporate name. The engine attaches measurements (estimated
  numeral height if `pdp_area_cm2` is set, clear-space ratios, WCAG contrast, colour-dot candidates) and always
  reports REVIEW_REQUIRED, as rules.json requires.
- **One photo is one panel.** The engine checks what it sees. Declarations on another side of the pack
  show as MISSING unless you add them under "Extracted declarations".
- **Commodity category is keyword-based.** When it is unknown, category-dependent rules and exemptions ask you to
  confirm it. Set it before or after analysis.
- **`physical_form` and `pdp_area_cm2`** cannot be read from a label. R12_2 and R7_2 stay REVIEW_REQUIRED until you set them.
- **PIN codes** are checked for format only. `data/pincodes.csv` is not shipped, so the optional directory check is skipped.
- **Barcode:** pyzbar on Windows needs the Visual C++ 2013 x64 runtime. Without it, OpenCV's detector is used.
- **LLM fallback** (when enabled) only fills fields whose text appears in the OCR output, and those results are
  always REVIEW_REQUIRED.
- **Docker** files are provided but were not tested on the development machine (Docker was not installed).
- **Rule coverage** follows `rules.json` exactly (the in-force text up to GSR 226(E), 1.10.2022). Omitted
  provisions are never checked.

## Project layout

```
backend/
  app/            config, schemas, rules_loader, normalizers, pipeline, storage, main
    engine/       conditions (tri-state DSL), validators, engine, facts_builder
    extraction/   anchors, extractor, vocab, llm_extractor
    ocr/          preprocess, ocr_engine, visual
    report/       pdf_report
    api/          routes
  rules/          rules.json (curated, read-only), rules.schema.json
  scripts/        smoke_ocr, make_synthetic_label, run_pipeline, verify_api
  tests/          pytest suite + fixtures/
frontend/         React + Vite + Tailwind dashboard (src/components/*)
docs/             source rules PDF (reference only; never parsed at runtime)
```
=======
# CPC
>>>>>>> 94d9381f1acf370fa5094e0fd817cf6787ec0d44
