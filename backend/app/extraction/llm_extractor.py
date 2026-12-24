"""Optional Gemini fallback (ENABLE_LLM=true and GEMINI_API_KEY set). Off by default.

The LLM only fills subfields the rule-based extractor missed, and a value is kept only if it can be
found in the OCR text (fuzzy match >= 90). LLM-sourced fields are marked source='llm'; the engine
never reports them as DETECTED (they become REVIEW_REQUIRED).
"""
from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Optional, Protocol

from rapidfuzz import fuzz

from app.config import Settings, get_settings
from app.extraction.extractor import apply_overrides
from app.normalizers import match_key
from app.schemas import Packet

log = logging.getLogger(__name__)

LLM_SUBFIELDS = [
    "manufacturer_name", "manufacturer_address", "packer_name", "packer_address", "importer_name", "importer_address",
    "country_of_origin", "generic_name", "net_quantity", "mfg_date", "best_before", "use_by", "mrp",
    "consumer_care_name", "consumer_care_address", "consumer_care_phone", "consumer_care_email", "unit_sale_price",
]
MIN_SUPPORT = 90.0

PROMPT = """You read OCR text from an Indian packaged-commodity label.
Return a JSON object with exactly these keys: {keys}.
Each value must be copied verbatim from the OCR text (the declared value only, without the label word),
or null if it is not present. Do not guess, translate or normalise.

OCR text:
<<<
{text}
>>>"""


import threading

_client_cache: dict[str, Any] = {}
_client_lock = threading.Lock()
_rate_limited_until: float = 0.0


def _get_client(api_key: str):
    with _client_lock:
        if api_key not in _client_cache:
            from google import genai
            _client_cache[api_key] = genai.Client(api_key=api_key)
        return _client_cache[api_key]


class GenerateFn(Protocol):
    def __call__(self, prompt: str) -> str: ...


def _gemini(settings: Settings) -> GenerateFn:
    from google.genai import errors, types

    client = _get_client(settings.gemini_api_key)
    models = [settings.gemini_model] + [m for m in settings.gemini_fallback_model_list if m != settings.gemini_model]

    def generate(prompt: str) -> str:
        # 5xx (overload, timeouts): retry once, then try the next model; 4xx (bad key, bad request) fail at once
        last: Optional[Exception] = None
        for model in models:
            for attempt in range(2):
                try:
                    resp = client.models.generate_content(
                        model=model,
                        contents=prompt,
                        config=types.GenerateContentConfig(temperature=0, response_mime_type="application/json"),
                    )
                    if model != settings.gemini_model:
                        log.info("LLM answered by fallback model %s", model)
                    return resp.text or "{}"
                except errors.ServerError as exc:
                    last = exc
                    log.warning("Gemini %s unavailable (%s)", model, getattr(exc, "code", exc))
                    if attempt == 0:
                        time.sleep(1.5)
        raise last if last else RuntimeError("no Gemini model configured")

    return generate


def _supported(value: str, packet: Packet) -> Optional[int]:
    """Row index whose text supports the value, or None."""
    v = match_key(value)
    if len(v) < 2:
        return None
    best: tuple[float, Optional[int]] = (0.0, None)
    for row in packet.rows:
        score = fuzz.partial_ratio(v, match_key(row.text))
        if score > best[0]:
            best = (score, row.index)
    return best[1] if best[0] >= MIN_SUPPORT else None


def _parse_json(text: str) -> dict[str, Any]:
    text = text.strip()
    m = re.search(r"\{.*\}", text, re.DOTALL)
    return json.loads(m.group(0) if m else text)


def fill_missing(packet: Packet, generate: Optional[GenerateFn] = None,
                 settings: Optional[Settings] = None) -> tuple[Packet, list[str], list[str]]:
    """Return (packet, filled subfields, warnings). No-op unless the LLM is enabled or `generate` is given."""
    global _rate_limited_until
    settings = settings or get_settings()
    if generate is None:
        if not settings.llm_active:
            return packet, [], []
        if time.time() < _rate_limited_until:
            return packet, [], ["LLM extraction skipped (API quota currently exhausted; backing off)."]
        try:
            generate = _gemini(settings)
        except Exception as exc:
            return packet, [], [f"LLM unavailable: {type(exc).__name__}: {exc}"]

    missing = [s for s in LLM_SUBFIELDS if packet.get(s) is None]
    if not missing or not packet.rows:
        return packet, [], []
    try:
        raw = generate(PROMPT.format(keys=", ".join(missing), text=packet.full_text[:6000]))
        data = _parse_json(raw)
    except Exception as exc:
        err_msg = str(exc)
        if any(w in err_msg for w in ("429", "RESOURCE_EXHAUSTED", "Quota exceeded", "503", "UNAVAILABLE", "ServerError")):
            _rate_limited_until = time.time() + 60.0
        log.warning("LLM extraction failed: %s", exc)
        return packet, [], [f"LLM extraction failed: {type(exc).__name__}"]

    accepted: dict[str, str] = {}
    rows_for: dict[str, int] = {}
    warnings: list[str] = []
    for key in missing:
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            continue
        row = _supported(value, packet)
        if row is None:
            warnings.append(f"LLM value for {key} not found in OCR text; discarded.")
            continue
        accepted[key] = value.strip()
        rows_for[key] = row
    if not accepted:
        return packet, [], warnings

    out = apply_overrides(packet, accepted)
    for key, row_index in rows_for.items():
        f = out.fields[key]
        row = packet.rows[row_index]
        f.source = "llm"
        f.confidence = row.confidence
        f.line_indices = row.line_indices
        f.bbox = row.bbox
        f.note = "Extracted by the LLM fallback; verify on the label."
    return out, list(accepted), warnings
