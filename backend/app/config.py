"""Application settings, read from backend/.env (all optional)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    rules_path: str = "rules/rules.json"
    rules_schema_path: str = "rules/rules.schema.json"
    results_dir: str = "data/results"

    ocr_lang: str = "en"
    ocr_use_gpu: bool = False
    ocr_warmup_on_startup: bool = True
    ocr_conf_threshold: float = 0.80
    max_upload_mb: int = 15

    # OCR capture (B1/B2). 'fast' = one pass; 'accurate' = preprocessing variants, tiling, rotated pass,
    # merged-line refinement and an optional Devanagari pass.
    ocr_mode: str = "accurate"
    ocr_workers: int = 3                 # parallel recognisers for the variants (each holds its own model)
    ocr_det_limit_side_len: int = 1920   # PaddleOCR default 960 shrinks photos and loses small label text
    ocr_det_limit_type: str = "max"
    ocr_det_db_thresh: float = 0.25
    ocr_det_db_box_thresh: float = 0.45
    ocr_det_db_unclip_ratio: float = 1.8
    ocr_use_dilation: bool = True
    ocr_drop_score: float = 0.3          # keep weak lines; they are marked uncertain downstream
    ocr_min_short_side: int = 1200       # upscale so the short side is at least this many pixels
    ocr_tile_above: int = 2000           # tile (2x2, 20% overlap) photos whose long side exceeds this
    ocr_devanagari: str = "auto"         # auto: run a Hindi pass and keep lines in Devanagari script; off

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    enable_llm: bool = False
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    gemini_fallback_models: str = "gemini-3.7-flash,gemini-3.5-flash"

    # --- Database & Authentication ---
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "legal_metrology_db"
    jwt_secret_key: str = "cpc-legal-metrology-secret-key-super-secure-2026"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 1440
    cookie_secure: bool = False
    rate_limit_max_attempts: int = 5
    rate_limit_lockout_seconds: int = 300

    # --- Feature 1: Smart Image Quality Checker ---
    quality_blur_poor_thresh: float = 40.0
    quality_blur_fair_thresh: float = 100.0
    quality_brightness_dark_thresh: float = 40.0
    quality_brightness_fair_dark_thresh: float = 70.0
    quality_brightness_overexposed_thresh: float = 235.0
    quality_glare_fraction_thresh: float = 0.03
    quality_min_dimension_px: int = 300
    quality_fair_dimension_px: int = 600

    # --- Feature 4: Bulk Product Screening ---
    bulk_max_files: int = 20
    bulk_max_concurrent_workers: int = 2

    def resolve(self, relative: str) -> Path:
        """Resolve a path from settings against the backend directory."""
        p = Path(relative)
        return p if p.is_absolute() else (BACKEND_DIR / p)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def gemini_fallback_model_list(self) -> list[str]:
        return [m.strip() for m in self.gemini_fallback_models.split(",") if m.strip()]

    @property
    def llm_active(self) -> bool:
        return self.enable_llm and bool(self.gemini_api_key.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
