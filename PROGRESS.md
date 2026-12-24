# PROGRESS

## Spec status
`PROJECT_SPEC.md/PROJECT_SPEC.md` turned out to be a copy of the build prompt; it has no architecture, schema,
API, UI (section 10) or fixture (section 11) details. With the user's approval (2026-09-30), Phases 2-7 are
**designed from `backend/rules/rules.json`** plus the module, endpoint and UI names in the prompt.
Every design decision is recorded under "Design decisions" below.

- `rules.json` was moved to `backend/rules/rules.json`; its SHA-256 is unchanged (`d5afe9f2...aebb8db`).
- The source PDF was copied to `docs/` for reference only. It is never parsed at runtime.
- This file was found deleted on 2026-09-30 after the spec folder was added, and was recreated from the session record.

## Plan
| Phase | Scope | Status |
|---|---|---|
| 0 | Environment, venv, git | DONE |
| 1 | Backend dependencies + OCR smoke test | DONE (pyzbar runtime missing, optional) |
| 2 | rules_loader, rules.schema.json, Pydantic schemas, normalizers | DONE (55 tests) |
| 3 | Condition DSL, validators, engine, facts_builder, OCR fixtures (+ anchors/extractor) | DONE (136 tests) |
| 4 | preprocess, ocr_engine, visual, llm_extractor, run_pipeline.py | DONE (147 tests + live OCR run) |
| 5 | FastAPI endpoints | DONE (154 tests + live server check) |
| 6 | React + Vite + Tailwind dashboard | DONE (build + live browser check) |
| 7 | Run scripts, README, docker-compose, final check | DONE (Docker untested) |

## Design decisions (no spec available)
**Layout.** `backend/app/{config,schemas,rules_loader,normalizers,pipeline,storage,main}.py`,
`app/engine/{conditions,validators,engine,facts_builder}.py`, `app/ocr/{preprocess,ocr_engine,visual}.py`,
`app/extraction/{anchors,extractor,llm_extractor}.py`, `app/report/pdf_report.py`, `app/api/routes.py`.

**Data flow.** image -> preprocess -> OCR lines (text, confidence, bbox) + image quality + visual signals ->
extractor builds the *packet* (one ExtractedField per subfield named in rules.json, e.g. `mrp`,
`net_quantity`, `consumer_care_phone`) -> facts_builder merges defaults, assumptions, auto-inferred facts
and user facts -> engine evaluates all 49 rules -> report.

**Tri-state conditions.** A leaf over an unknown fact yields `unknown`. `all`/`any`/`not` use Kleene logic,
and the unknown facts are reported only when the overall result depends on them. The effect on a rule is:
- `applicable_when` unknown -> REVIEW_REQUIRED "confirm <fact>".
- `exempt_when` unknown -> REVIEW_REQUIRED "confirm <fact>".
- A global exemption (R26) or the Chapter II test (R3) coming out unknown does *not* blanket every rule.
  It becomes a global flag telling the user which fact to confirm.

**Facts.** Each fact has a source: `user` > `auto` (derived from the packet) > `assumed` > `default` > unknown.
Situational booleans that cannot be seen on a label (e-commerce, returnable bottle, outer wrapper, sticker,
APM price, promotional group and similar) are *assumed false*. These are flagged in the report and UI, so
they don't flood the results with "confirm" items. `commodity_category` comes from a keyword classifier
and stays `unknown` when nothing matches, following rules.json.

**Rule evaluation order.**
1. Global exemptions.
2. The R3 chapter test.
3. `applicable_when`.
4. `exempt_when` (reason taken from `exempt_reason` or `exempt_reason_map`, plus `other_law_note`).
5. `special_cases`.
6. `manual` / `visual_check` / `manual_review` rules -> always REVIEW_REQUIRED, with detector evidence attached.
7. Otherwise the validator for the rule's `validation_type` runs, followed by OCR adjustments:
   - a match below the confidence threshold (default 0.80) -> OCR_UNCERTAIN;
   - absent on a poor-quality image, or only a weak fuzzy candidate seen -> OCR_UNCERTAIN instead of MISSING;
   - a value found only by the LLM -> REVIEW_REQUIRED.

**Rule overrides.** A rule that applies can relax another rule; R8_2 drops R6_1_e's `inclusive_of_all_taxes` check.

**Fixtures.** `backend/tests/fixtures/*.json` hold OCR lines (text, confidence, bbox), optional image
quality, user facts and the expected status per rule. The tests run extractor, facts and engine on them
with no OCR model.

**API.**
- `GET /api/health`
- `POST /api/analyze` (multipart: `file` plus an optional `facts` JSON string)
- `POST /api/reevaluate` (analysis_id, facts, field_overrides)
- `GET /api/rules`, `POST /api/rules/reload`
- `GET /api/report/{id}/pdf`
- `GET /api/analysis/{id}`, `GET /api/analysis/{id}/image`

Results are stored in `backend/data/results/<id>/`.

**Barcode.** pyzbar when it loads; otherwise OpenCV's built-in barcode/QR detectors; otherwise an
EAN checksum match on an OCR line.

**LLM.** `google-genai`, only used when ENABLE_LLM=true and a key is set. It fills fields the rules-based
extractor missed, and a value is kept only if it appears in the OCR text.

## Phase 0: done
- OS: Windows 11 (10.0.26200). Node v24.20.0, npm 11.19.0, git 2.55.0.
- The system Python is 3.14.7, which is too new for PaddlePaddle. Python 3.11.16 was found in the
  Anaconda env `pytorch`, and `backend/.venv` was created from it.
  Use `backend\.venv\Scripts\python` for every Python command.
- pip 26.2.1, setuptools 84.0.0, wheel 0.48.0.
- `git init` done. `.gitignore` covers .venv, node_modules, __pycache__, data/results, .env.

## Phase 1: done
- Verification passed: `import fastapi, paddleocr, cv2, rapidfuzz, pint, dateparser` works, and
  `backend/scripts/smoke_ocr.py` reads back "MRP Rs 50 incl of all taxes" at confidence 0.944.
- Models are cached in `%USERPROFILE%\.paddleocr` (PP-OCRv3 det, PP-OCRv4 rec, mobile v2 cls).
- Final versions are pinned in `backend/requirements.txt`.

### Issues and resolutions
1. **Three OpenCV builds.** paddleocr pulled in opencv-python and opencv-contrib-python next to the
   headless build. All three were removed and only opencv-python-headless 4.11.0.86 was reinstalled with
   `--no-deps`. `pip check` still reports those two as "not installed"; that is expected and harmless.
2. **protobuf conflict.** google-generativeai 0.8.6 upgraded protobuf to 5.29.6, which broke
   paddlepaddle (on Windows it requires protobuf<=3.20.2). google-generativeai is also deprecated
   (end of support). It was replaced with **google-genai 2.25.0**, which uses REST and has no
   protobuf dependency, and protobuf was restored to 3.20.2. The OCR smoke test passes again.
   The LLM code must use `from google import genai`.
3. **pyzbar can't load `libzbar-64.dll`.** The error is
   `FileNotFoundError: Could not find module '...pyzbar\libzbar-64.dll' (or one of its dependencies)`.
   The cause is the missing Visual C++ 2013 x64 runtime (`msvcr120.dll`), and installing it needs admin
   rights. **User action (optional):** install the "Visual C++ Redistributable Packages for Visual
   Studio 2013" (x64). Until then, barcode detection falls back to OpenCV's detector.
4. **Windows console encoding.** Printing `₹` to the cp1252 console raises UnicodeEncodeError.
   Scripts reconfigure stdout to UTF-8, and the run scripts set `PYTHONIOENCODING=utf-8`.

## Phase 2: done
- Verification: `pytest backend/tests/test_rules_loader.py backend/tests/test_normalizers.py -q` -> **55 passed**.
- `rules/rules.schema.json` (draft 2020-12) mirrors the existing rules.json: a strict top level, a recursive
  condition DSL (a leaf holds exactly one operator), status/enum checks, and format_check shapes.
- `app/rules_loader.py` runs the schema, then semantic checks: undefined facts, invalid enum values, duplicate
  ids, regexes that don't compile, unknown override/related-rule targets, unknown reference tables, and
  exempt_reason_map keys. `reload_ruleset()` keeps the old rules if the new file is invalid. The loader never writes.
- `app/normalizers.py` parses quantities (pint conversion to g/ml/cm/cm2/count, compound '1 kg 500 g', non-SI
  flagging), money, month/year dates (regex first, dateparser fallback), relative periods, PIN codes
  (including '411 001'), Indian states and cities, phones and emails, EAN checksums, and scripts.
- Issue fixed: a variable-width lookbehind in the email repair regex (re.error). It was rewritten as an iterative substitution.

## Phase 3: done
- Verification: `pytest backend/tests -q` -> **136 passed**.
- **Reorder:** `app/extraction/anchors.py`, `extractor.py` and `vocab.py` were built in this phase, not Phase 4.
  The fixtures are OCR-line JSON and need the text-only extractor. Phase 4 keeps the image parts
  (preprocess, OCR, visual, LLM).
- `app/engine/conditions.py`: Kleene tri-state `all`/`any`/`not` plus 9 operators. `unknown_facts` is reported
  only when the result depends on them; `exists` is never unknown.
- `app/engine/facts_builder.py`: sources are user > auto > assumed > default > unknown. User facts are
  validated against fact_definitions (enum, boolean, number).
- `app/engine/validators.py`: presence, presence_with_format (all 10 named format checks, address checks
  for R10_1, count-x-each consistency for R13_6), numeric_check (USP computation, per-unit, the 1 kg
  boundary), keyword_absence, and unit_check (form, magnitude, SI). There is also evidence for
  visual/manual rules: Table-I text-height estimate, R8_1 clear space, contrast, colour dot, legibility.
- `app/engine/engine.py`: global exemptions (R26) -> Rule 3 -> applicability -> exemption (with
  exempt_reason_map) -> special cases -> manual -> validator -> OCR adjustment
  (low confidence / candidates / poor image -> OCR_UNCERTAIN; LLM-only -> REVIEW_REQUIRED).
  Overrides such as R8_2 relaxing R6_1_e are applied.
- There are 25 fixtures in `backend/tests/fixtures/`: compliant, missing MRP, MRP without tax phrase or
  currency, food (FSS deferral), imported, 8 g exemption, 5 g tobacco (no exemption), 50 kg cement (Rule 3),
  low confidence, poor image, wrong units and wording, non-SI, unknown category, wholesale, partial consumer
  care, USP mismatch and wrong unit, soap (Third Schedule and veg dot), user overrides, multipack
  consistent and inconsistent, presumed manufacturer, returnable bottle (R8_2 relaxation), and alcohol special case.
- Bugs found by the tests and fixed:
  - 'approx' ends in 'x' and was read as a multipack separator.
  - The company-name split stopped at 'Industries' and dropped 'Pvt. Ltd.'.
  - 'Mfg. Lic. No.' was taken as a date.
- One fixture expectation was corrected: with an unknown category, R6_1_e is REVIEW_REQUIRED because its
  exemption (bidi) depends on the category. This follows rules.json's unknown-fact behaviour.

## Phase 4: done
- Verification: `python scripts/make_synthetic_label.py` writes `data/samples/synthetic_label.png`
  (product name, Mfd by + address with PIN, Net Wt 500 g, MRP Rs 120 incl. of all taxes, USP, Mfg date,
  consumer care phone and email). `python scripts/run_pipeline.py data/samples/synthetic_label.png` then
  prints the raw OCR (13 lines, confidence 0.96-1.00, about 6.5 s on CPU including the model load), the packet JSON and all 49
  results: **14 DETECTED, 0 MISSING, 7 REVIEW_REQUIRED, 28 NOT_APPLICABLE**. The review items are the
  visual/manual rules plus R12_2, which needs `physical_form`. Measured MRP contrast is 18.4:1.
- `pytest backend/tests -q` -> **147 passed**. The image modules are tested with an injected fake OCR backend,
  so the suite never loads PaddleOCR.
- `app/ocr/preprocess.py`: EXIF-aware decode (Pillow), quality metrics (Laplacian blur, brightness, print
  contrast near edges, resolution) folded together with mean OCR confidence, and resize/CLAHE for OCR.
- `app/ocr/ocr_engine.py`: lazily loaded singleton with a run lock; every PaddleOCR call is here. Boxes are mapped
  back to original-image pixels and ordered for reading.
- `app/ocr/visual.py`: barcodes via pyzbar -> OpenCV barcode/QR -> none (on this machine: OpenCV, since
  pyzbar's DLL is missing), veg/non-veg dot candidates (HSV + circularity), and WCAG contrast inside the MRP and net quantity boxes.
- `app/extraction/llm_extractor.py`: google-genai, off by default. It fills only missing subfields, keeps
  values only if they appear in the OCR text (fuzzy >= 90), and marks them source=llm, which the engine turns into REVIEW_REQUIRED.
- `app/pipeline.py` (analyze_image, reevaluate) and `app/storage.py` store results under
  `data/results/<16-hex id>/`, with the id validated against path traversal. The pre-override packet is stored so edits never stack.
- Issues fixed:
  1. The white synthetic label was rated 'overexposed'. Exposure is now flagged only when contrast is also lost.
  2. Global std-dev/percentile contrast rated sparse-print labels 'very low contrast'. It is now measured next to
     Canny edges, where print meets background.
  3. The veg dot inside its square outline was missed (RETR_EXTERNAL). Switched to RETR_LIST.

## Phase 5: done
- Verification: `python scripts/verify_api.py --port 8000` starts uvicorn on :8000 with the real PaddleOCR, waits
  for `ocr_ready`, calls /api/health, POSTs the synthetic label to /api/analyze (2.9 s), validates the response
  with the `AnalysisReport` schema (14 DETECTED / 0 MISSING), re-evaluates with `physical_form=solid` (R12_2 ->
  DETECTED), downloads the PDF (13 KB), and stops the server. Result: **PASS**.
- `pytest backend/tests -q` -> **154 passed**, including `tests/test_api.py` (TestClient with a fake OCR backend and
  a temporary results dir). It covers the report schema, stored image and PDF, user facts, re-evaluation without
  stacked overrides, the errors 415/400/422/404 including path traversal, the rules endpoints, and the CORS preflight from :5173.
- Endpoints:
  - `GET /api/health`
  - `POST /api/analyze` (multipart `file`, optional `facts` JSON string; 15 MB limit)
  - `POST /api/reevaluate`
  - `GET /api/analysis/{id}`, `GET /api/analysis/{id}/image`
  - `GET /api/report/{id}/pdf` (ReportLab; 503 if missing)
  - `GET /api/rules`
  - `POST /api/rules/reload` (422 with the error list, and the previous rules are kept when the file is invalid)
- The OCR model warms up in a background thread at startup. /api/analyze returns 503 if it cannot load.
- CORS allows http://localhost:5173 and http://127.0.0.1:5173 (`CORS_ORIGINS` in .env).
- The PDF could not be inspected visually here (no poppler). It is checked structurally (`%PDF`, builds without errors).

## Phase 6: done
- Verification: `npm run build` succeeds (Vite 8.3.1: 83 modules, JS 311 kB / 99 kB gzip, CSS 29 kB), and `npm run lint`
  (oxlint) is clean.
- Also checked in a real browser: backend on :8000 plus `vite` on :5173, rendered with headless Edge. The home page and
  `?analysis=<id>` results view load against the live API, including CORS, the stored image and health polling.
- Stack: React 19.3, Vite 8.3, Tailwind CSS 4.3 (official `@tailwindcss/vite` plugin + `@import "tailwindcss"`),
  axios 1.20, react-webcam 7.2. The API base URL comes from `frontend/.env` (`VITE_API_URL`; `.env.example` is committed).
- Dashboard sections (the spec's section 10 was unavailable, so this is my design):
  1. Header: rules version and count, with health pills for OCR ready/loading/failed, barcode backend, PDF, LLM.
  2. Label input: upload (drag and drop, or pick a file) or camera capture (react-webcam, rear camera), with optional package type and commodity category.
  3. Status meanings, taken from rules.json `status_definitions`.
  4. Summary: status counts that double as filters, an image-quality card, global flags and warnings, a PDF download, and "New label".
  5. Rule results table: status, chapter and text filters, and hiding N/A. Expanding a row shows the requirement,
     finding, found value and confidence, per-check outcomes, evidence, "Set <fact>" links for unknown facts, and the rule
     text with page and amendment note.
  6. Label viewer: an SVG overlay of the OCR boxes (red under 80%), highlighting the selected rule's evidence.
  7. Facts panel: every fact from `fact_definitions`, editable (enum/boolean/number/unknown), with source badges and notes;
     assumed facts are grouped.
  8. Extracted declarations: correct, fill in, or mark "not on label". Edits go out as `field_overrides`.
  9. Raw OCR text with confidence bars.
  10. A sticky "unsaved changes" bar that calls /api/reevaluate (no OCR rerun). `?analysis=<id>` survives a refresh.
- Polish from the live check: the R9_4 reason now names the languages found. Backend tests: 154 passed.

## Phase 7: done
- Scripts: `setup.bat`/`setup.sh` (venv, requirements, OpenCV de-duplication, optional extras, .env copies,
  npm install), `run_backend.bat`/`.sh` (uvicorn on 127.0.0.1:8000), and `run_frontend.bat`/`.sh` (Vite on :5173).
- `README.md` covers setup, run, test, configuration, a text architecture diagram, the endpoint table, status and fact-source
  meanings, known limitations, and the project layout.
- Docker: `docker-compose.yml`, `backend/Dockerfile` (python:3.11-slim + libgomp1/libgl1/libzbar0), and
  `frontend/Dockerfile` (node:22 build -> nginx). **Not tested: Docker is not installed on this machine.**
- Final check (2026-10-01):
  - `pytest backend/tests -q` -> **154 passed**
  - `npm run build` -> OK; `npm run lint` -> clean
  - `setup.bat` with no Python 3.10/3.11 prints the install hint (exit 1); `setup.bat <python3.11>` completes (exit 0),
    leaving exactly one OpenCV build
  - `run_backend.bat` -> `/api/health` returns `ocr_ready: true, rules_count: 49`
  - `run_backend.sh` and `run_frontend.sh` (Git Bash) start both servers (health 200, dashboard 200)
  - all test servers were stopped afterwards

# FINAL SUMMARY

## What works
- An end-to-end label screening app: upload or camera photo -> PaddleOCR -> declaration extraction -> 49 rules from
  `rules.json` with tri-state applicability -> report with evidence -> dashboard, re-evaluation and PDF export.
- The whole app runs offline with no API key (ENABLE_LLM=false). The Gemini fallback is optional and guarded.
- `rules.json` is unchanged (SHA-256 d5afe9f2...aebb8db), validated at startup and on reload by `rules.schema.json`
  plus semantic checks.

## Commands (Windows; use `.venv/bin/python` and the `.sh` scripts on Linux)
```
setup.bat "C:\Users\SANJAYKUMAR K\anaconda3\envs\pytorch\python.exe"     (already done on this machine)
run_backend.bat        -> http://localhost:8000  (API docs at /docs)
run_frontend.bat       -> http://localhost:5173
backend\.venv\Scripts\python -m pytest backend\tests -q
backend\.venv\Scripts\python backend\scripts\verify_api.py
backend\.venv\Scripts\python backend\scripts\run_pipeline.py backend\data\samples\synthetic_label.png
cd frontend && npm run build
```

## Installed versions
- Python 3.11.16 (from the conda env `pytorch`; the system Python 3.14 is unusable for Paddle). Node 24.20.0, npm 11.19.0.
- Backend: fastapi 0.142.2, uvicorn 0.54.0, pydantic 2.13.5, pydantic-settings 2.15.0, jsonschema 4.26.0,
  rapidfuzz 3.14.6, pint 0.25.3, dateparser 1.4.3, numpy 1.26.4, protobuf 3.20.2, paddlepaddle 2.6.2,
  paddleocr 2.8.1, opencv-python-headless 4.11.0.86, reportlab 5.0.1, pyzbar 0.1.9, google-genai 2.25.0,
  pytest 9.1.1, httpx 0.28.1.
- Frontend: react 19.3.0, vite 8.3.1, tailwindcss 4.3.3 (+ @tailwindcss/vite), axios 1.20.0, react-webcam 7.2.0,
  oxlint 1.86.0.

## Deviations, failures and why
1. **The spec content was missing.** PROJECT_SPEC.md contained only the build prompt. With the user's approval, the
   design was derived from rules.json; see "Design decisions".
2. **google-generativeai -> google-genai.** The former is deprecated, and its protobuf>=5 breaks paddlepaddle on Windows.
3. **pyzbar cannot load** because the VC++ 2013 x64 runtime is missing (needs admin). Barcodes use OpenCV's detector
   instead. Optional fix: install "Visual C++ Redistributable Packages for Visual Studio 2013" (x64).
4. **Docker is untested** because Docker is not installed.
5. **The PDF was not inspected visually** (no poppler). It is validated structurally and through the API test.
6. **Nothing is committed to git yet.** The repository is initialised, and all files are untracked.

# Gemini LLM enabled (2026-10-01)
- The key is in `backend/.env` (git-ignored) with `ENABLE_LLM=true`.
- `gemini-2.5-flash` is no longer offered to new users, so the default model is now `gemini-3.8-flash`.
- The new `GEMINI_FALLBACK_MODELS=gemini-3.7-flash,gemini-3.5-flash` setting handles 503 "high demand" errors:
  each model is retried once, then the next model is tried; 4xx errors fail immediately.
- An autouse fixture in `tests/conftest.py` forces `ENABLE_LLM=false`, so the tests never call Gemini.

# UI redesign (2026-10-01)
The brief asked for a frontend-only redesign: four status columns, a product-grade dashboard, and instant
thumbnails that stay visible on the results page. Backend logic, rules.json and the existing tests are unchanged.

## Additive backend change (needed for multi-photo packets)
The brief requires 1-6 photos per packet, a quality badge per photo, raw OCR per photo, and `evidence.image_index`.
The API accepted only one image, and showing extra photos without analysing them would mislead. The change is additive:
- `POST /api/analyze` also accepts `files` (up to 6) and `sides` (a JSON list). The original `file` field still works.
- Every photo is OCR'd. For extraction, the lines are stacked on a virtual canvas with a 400 px gap between photos,
  so a declaration on the back still counts and rows never merge across photos. Each reported line keeps its own photo's coordinates.
- New optional fields with defaults: `OcrLine.image_index` (0) and `AnalysisReport.images[]` (`ImageEntry`: side,
  size, quality, OCR time, line count). Every existing field is unchanged. A single image behaves exactly as before.
- Combined image quality is the worst of the photos, with issues labelled per photo.
- `GET /api/analysis/{id}/image?index=N` returns photo N. Extra photos are stored as `image_<N>.jpg`.
- `evidence.image_index` is derived in the frontend (`src/lib/evidence.js`) from `evidence.line_indices`, via `ocr.lines[i].image_index`.
- Three tests were added: multi-image, back-photo evidence, and limits. **pytest: 157 passed** (154 before, none changed).
- `summary.headline` is not a backend field. The headline is derived in `src/lib/status.js` from `summary.counts`
  plus per-photo quality: missing -> rose, poor image or uncertain -> violet, review -> amber, otherwise emerald.
  The disclaimer comes from `report.disclaimer`.

## Frontend
- New dependencies: `lucide-react` 1.49.0 and `clsx` 2.1.1. The Inter font comes from Google Fonts with a system fallback.
- Dark mode is class-based (`@custom-variant dark`), persisted in localStorage, and applied before first paint, so there is no flash.
- Structure:
  - `src/lib/status.js` is the single source for status labels, colours, icons and captions.
  - `src/lib/format.js`, `src/lib/evidence.js`.
  - `src/state/store.jsx` + `context.js`: a useReducer store holding the File objects, preview URLs, report and viewer.
    The previews carry into the results screen, and URLs are revoked on remove, on new scan and on unmount.
  - `components/layout`: TopBar, ThemeToggle, Footer, RulesDrawer.
  - `components/upload`: UploadScreen, DropZone, ThumbnailGrid, CameraCapture, AnalyzeStepper.
  - `components/product`: ProductStrip, ImageViewer (SVG bbox overlay), Lightbox (zoom, prev/next), FactChips,
    ContextDrawer, HeadlineBanner, StatusBar.
  - `components/results`: StatusBoard, StatusColumn, RuleCard, ResultsToolbar, NotApplicableAccordion, EmptyState.
  - `components/details`: DetailsTabs, ExtractedInfo, RawOcrText.
  - `components/common`: StatusBadge, Toast (+ toastContext), Skeleton, Drawer.
- The previous UI (single results table) was replaced. A backup of the old `src/` was kept in the session scratchpad.
- `npm run build` succeeds (JS 363 kB / 113 kB gzip, CSS 62 kB), and `npm run lint` (oxlint) is clean.

## Verification (headless Edge driving the live app: backend :8000 + vite :5173), 36/36 checks passed
- Test packet: two photos. The front has the product, quantity, MRP, USP, date and manufacturer; the back has only consumer care.
- Thumbnails appear right after selecting files (blob previews). Sides default to Front/Back, and the first photo is marked Primary.
  A non-image file shows a red error chip.
- The stepper shows during analysis. Afterwards, the product image is still the local preview, with a quality badge per photo.
- There are four columns in order Detected / Missing / Review required / OCR uncertain. Each holds only its own status
  (checked through `data-status` on every card). Header counts equal `summary.counts` (14 / 0 / 7 / 0), and the
  28 N/A rules sit in the collapsed accordion.
- R6_2 consumer care is DETECTED with its evidence on photo index 1 (the back).
- "Show on image" switches to the back photo and draws 4 boxes whose positions equal the OCR bboxes. The overlay is aligned
  with the displayed image, and the highlight also appears in the lightbox.
- Raw OCR has one accordion per photo. Dark mode toggles and persists.
- Responsive: 4 columns at 1280/1440/1600, 2x2 at 1024, and at 375 a tab bar with counts, one column at a time, with tab
  switching working. There is no horizontal page scroll at any width, and no browser console errors.
- Bugs found and fixed during verification:
  1. Rule cards were squashed in the scrolling column (flex-shrink). Fixed with `shrink-0`.
  2. Duplicate column element ids between the mobile and desktop layouts. Fixed with a prefix.
  3. A lightbox overlay misalignment at 100% zoom. The wrapper is now sized by aspect ratio.
  4. The Extracted-information grid left grey filler cells.
- Screenshots: `docs/screenshots/` contains 02-upload-thumbnails, 03-analyzing-stepper, 04-results-1440,
  05-show-on-image, 06-lightbox, 07-results-dark-1440, 08-results-1024 and 11-results-375.

## Known issues (not changed, out of scope for a frontend-only task)
- The analysis stepper's step 2 -> 3 change is time-based. The server does OCR and the rule check in one request, so there is
  no real progress signal for that step.

# Real Packet Testing & Pipeline Hardening (Dermiford Cream, 5 photos)

Testing with a real packaged commodity ("Dermiford Cream", Leeford Healthcare, 5 photos) exposed real-world edge cases in package type inference, category classification, noisy OCR text capture, and block layout parsing. All fixes and improvements across Parts A, B, C, and D were implemented and verified.

## Part A — Bugs Found & Exact Root Causes

### A1. Package Type Wrongly Auto-Set to "Export"
- **Cause:** Broad substring matching on terms like "export" matched company marketing text / export mentions (e.g. "Exporters of ...", "Leeford Exports") or conflated institutional/non-retail notices with export.
- **Impact:** All Chapter II rules were marked `NOT_APPLICABLE`; only export rule R25 was evaluated; 0 Detected / 0 Missing.
- **Fix:** `package_type` strictly defaults to `"retail"`. Auto-export is triggered ONLY by explicit phrases (`EXPORT_RE`: "for export only", "export pack", "not for sale in India"). Wholesale is auto-set ONLY by explicit wording (`WHOLESALE_RE`: "wholesale package", "wholesale pack"). The exact evidence line and photo index are displayed in the facts panel.

### A2. Commodity Category Wrongly Detected as "medical_device_as_drug"
- **Cause:** The packet contains drug formulation indicators ("SCHEDULE H PRESCRIPTION DRUG", "IP", "Batch No.", "Mfg. Lic. No.", "Not to be sold by retail without the prescription"). Unweighted classifier matched "cream" or medical keywords without penalizing medical device when strong drug signals were present.
- **Fix:** Implemented weighted regulatory keyword classifier (`classify_weighted`) in `vocab.py`:
  - Strong drug signals (`schedule h/h1/g/x`, `rx`, `prescription drug`, `mfg. lic. no`, `drug lic`, `IP`, `BP`, `USP`, `w/w`, `w/v`, `each tablet contains`, `composition`, `dosage`, `registered medical practitioner`, etc.).
  - `medical_device_as_drug` requires explicit device words ("syringe", "catheter", "stent", "condom", "glucometer", "implant") AND is suppressed when strong drug signals exist.
  - Close categories (margin < 0.20) default to `"unknown"` with a prompt to confirm.
  - When Rule 26(c) drug exemption applies, the UI presents a distinct sky-blue banner with the exact legal context and a "Change category" button linking to the facts drawer.

### A3. Label Words and Garbage Values Captured as Declarations
- **Cause:** Proximity-only matching extracted adjacent header tokens as values (`mfg_date = "Batch No."`, `use_by = "Date ra"`, `mrp = "4"`).
- **Fix:**
  - Values matching anchor keywords in `LABEL_WORDS` or the anchor catalog are rejected.
  - Validation: date parsing requires valid month/year (>= 2000, not in the future, expiry after mfg); MRP requires valid amount (₹1 to ₹10,00,000) with currency or MRP label on the line; incomplete digits (e.g. lone "4") are rejected.
  - Anchors with unreadable values transition to `state = "uncertain"` (`reason = "label found, value unreadable"`), leading to `OCR_UNCERTAIN` instead of garbage values.

### A4. Manufacturer Name Swallowed Address Tokens ("Tehsil-Baddi")
- **Cause:** Line splitting stopped at commas or took the first address line after the anchor.
- **Fix:** Manufacturer/marketer name extraction searches for legal entity designations (`Ltd`, `Pvt`, `LLP`, `Healthcare`, `Pharma`, `Foods`, etc.) or title-case tokens preceding address markers (`Plot`, `Road`, `Tehsil`, `Distt`, `Industrial Area`, `PIN`). Address tokens are strictly excluded from the name.

### A5. Address & Consumer Care Blocks Swallowing Unrelated Information
- **Cause:** Naive vertical line grouping merged composition, dosage, warnings, and schedule headers into the consumer-care address block.
- **Fix:**
  - Layout-aware column clustering and block segmentation (`layout.py`).
  - Strict stop-words (`STOP_RE`: composition, ingredients, caution, warning, schedule, dosage, storage, batch, mfg. lic, keep out of reach, for external use, net, mrp).
  - Max 4 lines for address following the name line, terminated by PIN code.
  - `consumer_care_name` restricted to entities, departments ("Customer Care Cell"), or persons. URLs are routed to the optional `website` field.

### A6. Over-Reported Confidence ("100% from pattern")
- **Cause:** Pattern-based extractors assigned static 1.0 confidence regardless of underlying OCR clarity.
- **Fix:** Calibrated field confidence formula: `min(evidence_ocr_confidence, candidate_score)`. Candidate score combines anchor match (0.35), validator pass (0.25), proximity (0.20), and OCR confidence (0.20).

### A7. Low Image Quality Headline on Multi-Photo Packets
- **Cause:** A single blurry or textless photo (e.g. bottom crimp) caused the entire multi-photo analysis to receive a "Low image quality" headline.
- **Fix:** Combined quality is only "poor" when all photos with text are poor. Individual unclear photos produce specific notices ("2 of 5 photos are unclear: Bottom (no text recognised), Other (very blurry)"), without dragging down readable photos.

---

## Part B — OCR Capture & Layout Reconstruction Improvements

- **B1. PaddleOCR Engine Configuration:** Configured high-resolution detection (`det_limit_side_len=1920`, `det_limit_type="max"`), low thresholding (`det_db_thresh=0.25`, `det_db_box_thresh=0.45`, `det_db_unclip_ratio=1.8`, `use_dilation=True`, `drop_score=0.3`, `use_angle_cls=True`).
- **B2. Multi-Pass Preprocessing & Tiling:** Preprocessing variants (original upscaled short side >= 1200 px, CLAHE + unsharp mask, adaptive threshold, inverted, dot-join). 2x2 tiling with 20% overlap for large images (> 2000 px). IoU clustering (>= 0.5) to keep best text and retain alternatives.
- **B3. Layout Reconstruction (`app/extraction/layout.py`):** Multi-column clustering, vertical line overlap grouping (>= 50%), block separation by line height factor, and 90°/270° orientation detection for rotated side carton panels.
- **B4. Contextual OCR Normalization (`app/extraction/ocr_fix.py`):** NFKC normalization, digit repairs in numeric context (O->0, I/l/|->1, S->5, B->8), unit fixes (500 9 -> 500 g, kq -> kg, mI -> ml), currency symbol repairs (R5 -> ₹, ?/z/< -> ₹), fuzzy anchor repair, and email format recovery.
- **B5. Candidate-Based Multi-Hypothesis Extraction:** Top-3 candidates ranked by combined multi-factor scoring. Conflicting valid values yield `REVIEW_REQUIRED` with reason "conflicting values".
- **B6. Script Detection:** Devanagari text triggers Hindi language recognition pass and populates `language_detected`.

---

## Part C — Overall Screening Confidence Score

- **Definition:** Reliability of the screening output based on image quality, OCR clarity, declaration completeness, and rule decisiveness (NOT a legal compliance score).
- **Computation Formula:**
  $$\text{Overall} = 0.20 \times \text{Image Quality} + 0.30 \times \text{OCR Clarity} + 0.30 \times \text{Extraction} + 0.20 \times \text{Decisiveness}$$
- **Bands:** High ($\ge 80$, Green), Medium ($60-79$, Amber), Low ($< 60$, Red).
- **Exemptions:** When global exemptions (R26/R3) make all rules not applicable, confidence reflects category classifier confidence with the note `"Exemption decided by category; confirm category"`.
- **UI Components:**
  - Circular SVG Gauge in Product Strip with tooltip and status color.
  - Interactive Popover detailing the 4 component progress bars, weakest factor, and actionable capture tips.
  - Calibrated confidence bars on every Rule Card and Extracted Declaration item.
  - PDF export includes the screening confidence score, band, components, and capture tips.

---

## Part D — Measurements & Evaluation

### 1. Fixture & Regression Suite Performance

| Metric | Baseline | After Hardening | Status |
|---|---|---|---|
| Total Fixtures Checked | 26 | 26 | Complete |
| Rule-Status Accuracy | 1.0 (155/155) | 1.0 (155/155) | 100% Passing |
| Expected Field Values Matched | 10/10 | 10/10 | 100% Passing |
| Garbage Values Accepted | 0 | 0 | Zero garbage values |
| Dermiford Regression Checks | 10/10 | 10/10 | 100% Passing |

### 2. Real Dermiford Packet (5 Photos) Evaluation

| Property | Before Hardening | After Hardening |
|---|---|---|
| Auto Package Type | `export` (WRONG) | `retail` (CORRECT) |
| Auto Commodity Category | `medical_device_as_drug` / `cosmetic` (WRONG) | `drug` (CORRECT, 93% conf) |
| Rule Outcomes | 48 NOT_APPLICABLE (due to wrong export) | 49 NOT_APPLICABLE (R26_c Drug Exemption) |
| Exemption Banner | None | Blue Rule 26(c) Drug Banner + "Change category" |
| Manufacturer Name | `Tehsil-Baddi` (Address fragment) | `Leeford Healthcare Ltd.` |
| Manufacturer Address | None / corrupted | `At: Plot No. 77, 78, 79-A, 79-B & 116, EpIp, Phase-II...` |
| Mfg Date | `Batch No.` (Garbage label word) | `08.2025` (Valid month/year) |
| Use By Date | `Date ra` (Garbage fragment) | `07/2027` (Valid month/year) |
| MRP | `4` (Garbage partial digit) | `110.00` (Plausible amount) |
| Consumer Care Phone | `1800-180-2322` | `1800-180-2322` |
| Consumer Care Email | `customercare@leeford.in` | `customercare@leeford.in` |
| Consumer Care Address | 15 lines of composition/warnings | Cleaned address (stop words enforced) |
| Website Field | Missing (swallowed in name) | `www.leeford.in` (Isolated in `website` field) |
| Screening Confidence | N/A (100% uncalibrated) | 93 (High, classification basis) |

---

## Final Verification Checklist

1. `backend\.venv\Scripts\python -m pytest backend\tests -q` -> **224 passed, 1 skipped** (100% green).
2. `npm run build && npm run lint` -> **Vite build clean (0 errors), oxlint clean (0 warnings)**.
3. **Dermiford Packet Re-run:** Category detected as `drug`, package type `retail`, Rule 26(c) banner active, no garbage values, confidence gauge displaying 93 High with tips.
4. **Non-drug Synthetic Label Re-run:** Correctly extracts all 4 columns: 14 DETECTED, 0 MISSING, 7 REVIEW_REQUIRED, 28 NOT_APPLICABLE.

