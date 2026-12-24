You are working inside my local workspace as an autonomous coding agent. You can run
terminal commands, create/edit files, install packages and run tests. Build the
ENTIRE project described in PROJECT_SPEC.md, end to end, until it runs locally.

=====================================================================
INPUTS ALREADY IN THE WORKSPACE (read first, do not skip)
=====================================================================
1. PROJECT_SPEC.md             full specification (architecture, schemas, engine
                               logic, API, UI, tests, build order). Follow it exactly.
2. backend/rules/rules.json    curated rule reference. NEVER modify this file.
3. docs/*.pdf                  source rules PDF, reference only. Do NOT parse it
                               at runtime.

Read PROJECT_SPEC.md and rules.json fully before writing any code. Then write a
short plan to PROGRESS.md.

=====================================================================
WORKING RULES
=====================================================================
- Run the commands yourself. Do not ask me to run things unless a step truly needs
  me (e.g. installing Python/Node itself, admin rights, API keys).
- Work phase by phase (below). After each phase: run its verification command,
  fix all failures, update PROGRESS.md (done / issues / next), then continue to the
  next phase automatically.
- If a command fails: read the error, fix the cause, retry. Try up to 3 different
  fixes. If still failing, record it in PROGRESS.md with the exact error and move
  on to anything that does not depend on it.
- Never leave placeholder code, TODO stubs or "implement later" functions in
  phases you mark as done.
- Keep all secrets in backend/.env (create backend/.env.example). Gemini is
  OPTIONAL: ENABLE_LLM=false by default, and the app must work fully without a key.
- Use relative paths only. The project must work on Windows and Linux.

=====================================================================
PHASE 0 - ENVIRONMENT CHECK AND SETUP
=====================================================================
1. Detect the OS. Run: python --version (or py -3.10 / py -3.11 on Windows),
   node --version, npm --version, git --version.
   - Python must be 3.10 or 3.11. If only 3.12+ is available, STOP and tell me
     to install Python 3.10/3.11 (PaddlePaddle wheel compatibility).
   - Node must be 18+.
2. Create the virtual environment at backend/.venv with that Python and use it
   for every Python command from now on:
     Windows : backend\.venv\Scripts\python -m pip ...
     Linux   : backend/.venv/bin/python -m pip ...
3. Upgrade pip, setuptools, wheel.
4. git init (if not already) and add a .gitignore (.venv, node_modules,
   __pycache__, data/results, .env).

=====================================================================
PHASE 1 - BACKEND DEPENDENCIES
=====================================================================
Create backend/requirements.txt and install in this order (separately, so a
failure is easy to locate):

Core (must succeed):
  fastapi, uvicorn[standard], python-multipart, pydantic>=2, pydantic-settings,
  jsonschema, rapidfuzz, pint, dateparser, python-dotenv, pytest, httpx

OCR stack (pin versions for stability):
  numpy<2
  paddlepaddle==2.6.2
  paddleocr==2.8.1
  opencv-python-headless  (if paddleocr pulls another opencv build and imports
                           break, uninstall duplicates so exactly ONE opencv
                           package remains)
  Verify with a smoke test script backend/scripts/smoke_ocr.py that creates an
  image with the text "MRP Rs 50 incl of all taxes" using OpenCV putText, runs
  PaddleOCR on it and prints the result. First run downloads models; allow time.
  If the pinned versions fail to install on this OS/Python, try the nearest
  compatible pair, note the final versions in requirements.txt and PROGRESS.md,
  and keep all PaddleOCR calls inside app/ocr/ocr_engine.py so the API version
  difference is isolated there.

Optional (the app must still start if these fail):
  pyzbar       barcode (Linux needs system libzbar0; if unavailable, disable
               barcode detection gracefully with a log warning)
  reportlab    PDF report (use ReportLab instead of WeasyPrint, which needs GTK
               on Windows)
  google-generativeai   only used when ENABLE_LLM=true

Verification: python -c "import fastapi, paddleocr, cv2, rapidfuzz, pint, dateparser"
and the OCR smoke test prints recognised text.

=====================================================================
PHASE 2 - RULES LOADER, SCHEMAS, NORMALIZERS
=====================================================================
Build spec build-order steps 1-3: rules_loader.py, rules/rules.schema.json
(written to match the EXISTING rules.json exactly), Pydantic schemas, normalizers.
Verification: pytest backend/tests/test_rules_loader.py
backend/tests/test_normalizers.py -q  (rules.json must validate).

=====================================================================
PHASE 3 - RULE ENGINE (no OCR involved)
=====================================================================
Build conditions.py (tri-state DSL), validators.py, engine.py, facts_builder.py.
Create all OCR fixtures listed in spec section 11 under backend/tests/fixtures/
with expected statuses.
Verification: pytest backend/tests -q  -> all engine tests pass.
This phase is the core; do not continue until it is green.

=====================================================================
PHASE 4 - OCR PIPELINE AND EXTRACTION
=====================================================================
Build preprocess.py, ocr_engine.py (load model once, singleton), visual.py,
anchors.py, extractor.py, llm_extractor.py (disabled by default).
Verification: script backend/scripts/run_pipeline.py <image> prints raw OCR,
packet JSON and engine results. Test it on a generated synthetic label image
(create one with OpenCV containing: product name, "Mfd by" + address with PIN,
Net Wt 500 g, MRP Rs 120 (incl. of all taxes), Mfg date, consumer care phone and
email).

=====================================================================
PHASE 5 - API
=====================================================================
Build all endpoints from the spec (analyze, reevaluate, rules, rules/reload,
report PDF, health). CORS for http://localhost:5173.
Verification: start uvicorn on port 8000, then with httpx/pytest call
/api/health and POST /api/analyze with the synthetic image; response must match
the report schema. Stop the server after the test.

=====================================================================
PHASE 6 - FRONTEND
=====================================================================
Scaffold with: npm create vite@latest frontend -- --template react
Install: tailwindcss + its Vite setup (follow the current official Tailwind +
Vite install steps), axios, react-webcam. Build every dashboard section from
spec section 10. API base URL from frontend/.env (VITE_API_URL).
Verification: npm run build succeeds with no errors.

=====================================================================
PHASE 7 - RUN SCRIPTS, DOCS, FINAL CHECK
=====================================================================
- Scripts: run_backend (.bat and .sh), run_frontend (.bat and .sh), and a
  top-level README.md with setup, run, test, architecture diagram (text),
  status meanings, and known limitations.
- docker-compose.yml (backend + frontend) as an optional path.
- Final check: full pytest run, npm run build, start backend, hit /api/health.
- Write a final summary in PROGRESS.md: what works, exact commands to run,
  installed versions, anything that failed and why.

Start now with Phase 0.

