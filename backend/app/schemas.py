"""Pydantic models shared by the OCR pipeline, the rule engine and the API."""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

Status = Literal["DETECTED", "MISSING", "REVIEW_REQUIRED", "NOT_APPLICABLE", "OCR_UNCERTAIN"]
STATUS_ORDER: tuple[Status, ...] = ("MISSING", "REVIEW_REQUIRED", "OCR_UNCERTAIN", "DETECTED", "NOT_APPLICABLE")
FactSource = Literal["user", "auto", "assumed", "default", "unknown"]
FieldSource = Literal["anchor", "pattern", "presumed", "reference", "visual", "llm", "user"]
QualityLevel = Literal["good", "fair", "poor"]

UNKNOWN = "unknown"


# --------------------------------------------------------------------------- OCR

class OcrLine(BaseModel):
    index: int
    text: str
    confidence: float = Field(ge=0.0, le=1.0)
    bbox: list[float] = Field(description="Axis-aligned box [x0, y0, x1, y1] in original image pixels")
    polygon: Optional[list[list[float]]] = Field(default=None, description="PaddleOCR quadrilateral [[x1, y1], [x2, y2], [x3, y3], [x4, y4]] in original image pixels")
    image_index: int = Field(default=0, description="Which uploaded image the line comes from (0 = primary)")
    variant: Optional[str] = Field(default=None, description="OCR pass that produced the kept text")
    alternatives: list[dict[str, Any]] = Field(default_factory=list, description="Disagreeing readings from other passes")

    @property
    def height(self) -> float:
        return max(0.0, self.bbox[3] - self.bbox[1])


class ImageQuality(BaseModel):
    width: int = 0
    height: int = 0
    blur_score: float = 0.0
    brightness: float = 0.0
    contrast: float = 0.0
    glare_fraction: float = Field(default=0.0, description="Share of blown-out (specular glare) pixels")
    mean_ocr_confidence: Optional[float] = None
    quality: QualityLevel = "good"
    issues: list[str] = Field(default_factory=list)
    photos_total: Optional[int] = Field(default=None, description="Multi-photo packets: number of photos")
    unclear_photos: list[str] = Field(default_factory=list, description="e.g. 'Bottom (no text recognised)'")


class ColourDot(BaseModel):
    colour: Literal["green", "red", "brown"]
    bbox: list[float]
    in_top_region: bool
    score: float


class VisualSignals(BaseModel):
    barcodes: list[dict[str, Any]] = Field(default_factory=list)
    barcode_backend: str = "none"
    colour_dots: list[ColourDot] = Field(default_factory=list)
    contrast: dict[str, float] = Field(default_factory=dict, description="field -> contrast ratio (1..21)")
    text_height_px: dict[str, float] = Field(default_factory=dict)
    net_quantity_clear_space: Optional[dict[str, Any]] = None


# --------------------------------------------------------------------------- packet

class BatchInfo(BaseModel):
    batch_number: Optional[str] = None
    lot_number: Optional[str] = None
    manufacture_date: Optional[str] = None
    packing_date: Optional[str] = None
    best_before: Optional[str] = None
    expiry_date: Optional[str] = None
    use_by: Optional[str] = None
    date_relationship_status: Optional[str] = None  # e.g., "VALID", "REVIEW_REQUIRED", None
    date_relationship_reason: Optional[str] = None
    source_images: list[str] = Field(default_factory=list)


class ExtractedField(BaseModel):
    value: Any = None
    raw_text: str = ""
    confidence: float = 0.0
    line_indices: list[int] = Field(default_factory=list)
    bbox: Optional[list[float]] = None
    polygon: Optional[list[list[float]]] = None
    coordinate_system: str = "original_image"
    source: FieldSource = "anchor"
    parsed: dict[str, Any] = Field(default_factory=dict)
    note: Optional[str] = None
    state: Literal["found", "uncertain"] = Field(
        default="found", description="'uncertain': the label was found but no valid value could be read")
    reason: Optional[str] = None
    score: Optional[float] = Field(default=None, description="Candidate score 0..1 (anchor, validator, proximity, OCR)")
    alternatives: list[dict[str, Any]] = Field(default_factory=list, description="Next-best candidates (top-3)")
    source_images: list[str] = Field(default_factory=list)
    primary_source: Optional[str] = None
    image_index: int = 0


class Candidate(BaseModel):
    """A weak (fuzzy or low-confidence) sighting of a declaration, used to prefer OCR_UNCERTAIN over MISSING."""
    anchor: str
    line_index: int
    text: str
    score: float
    confidence: float


class Row(BaseModel):
    """OCR boxes merged into one visual text row, in reading order."""
    index: int
    text: str
    line_indices: list[int]
    bbox: list[float]
    confidence: float
    height: float
    image_index: int = 0
    column: int = 0
    block: int = 0
    raw_text: str = Field(default="", description="Text before OCR normalisation")
    fixes: list[str] = Field(default_factory=list, description="OCR normalisation fixes applied to this line")


class Packet(BaseModel):
    fields: dict[str, ExtractedField] = Field(default_factory=dict)
    candidates: dict[str, list[Candidate]] = Field(default_factory=dict)
    lines: list[OcrLine] = Field(default_factory=list)
    rows: list[Row] = Field(default_factory=list)
    image_height: float = 0.0
    full_text: str = ""
    signals: dict[str, Any] = Field(default_factory=dict, description="Hints for the facts builder")
    batch: Optional[BatchInfo] = None

    def get(self, name: str) -> Optional[ExtractedField]:
        """A usable value: present, non-empty and not 'uncertain'."""
        f = self.fields.get(name)
        if f is None or f.state == "uncertain" or f.value in (None, "", [], {}):
            return None
        return f

    def uncertain(self, name: str) -> Optional[ExtractedField]:
        f = self.fields.get(name)
        return f if f is not None and f.state == "uncertain" else None


# --------------------------------------------------------------------------- engine

class Evidence(BaseModel):
    subfield: Optional[str] = None
    text: str = ""
    line_indices: list[int] = Field(default_factory=list)
    bbox: Optional[list[float]] = None
    polygon: Optional[list[list[float]]] = None
    confidence: Optional[float] = None
    source: Optional[str] = None


class CheckOutcome(BaseModel):
    check: str
    passed: Optional[bool] = Field(description="None = not evaluated / skipped")
    status_on_fail: Optional[Status] = None
    detail: str = ""


class RuleResult(BaseModel):
    rule_id: str
    rule_no: str
    sub_rule: str
    chapter: str
    title: str
    field: str
    requirement: str
    severity: str
    check_mode: str
    validation_type: str
    status: Status
    reason: str
    found_value: Any = None
    detected_value: Any = None
    confidence: Optional[float] = None
    source_image: Optional[str] = None
    ocr_box: Optional[list[float]] = None
    ocr_polygon: Optional[list[list[float]]] = None
    applicability: Optional[str] = "APPLICABLE"
    evidence: list[Evidence] = Field(default_factory=list)
    checks: list[CheckOutcome] = Field(default_factory=list)
    unknown_facts: list[str] = Field(default_factory=list)
    depends_on_facts: list[str] = Field(default_factory=list)
    instruction: Optional[str] = None
    other_law_note: Optional[str] = None
    source_text: str = ""
    source_page: Optional[int] = None
    amendment_note: Optional[str] = None


class GlobalFlag(BaseModel):
    id: str
    level: Literal["info", "warning"]
    message: str
    facts: list[str] = Field(default_factory=list)


class FactsResult(BaseModel):
    facts: dict[str, Any]
    sources: dict[str, FactSource]
    notes: dict[str, str] = Field(default_factory=dict)
    classification: Optional[dict[str, Any]] = Field(
        default=None, description="Commodity classifier: category, confidence, margin, scores, evidence")


class ConfidenceInfo(BaseModel):
    """How reliable the screening result is (photo quality, OCR clarity, extraction, decisiveness).
    It is NOT a compliance score."""
    overall: int = Field(ge=0, le=100)
    band: Literal["High", "Medium", "Low"]
    components: dict[str, Optional[int]] = Field(
        default_factory=dict, description="image_quality, ocr_clarity, extraction, decisiveness (0-100)")
    weakest_factor: Optional[str] = None
    tips: list[str] = Field(default_factory=list)
    basis: Literal["screening", "classification"] = "screening"
    note: Optional[str] = None
    per_image: dict[str, int] = Field(default_factory=dict, description="image_quality per photo (0-100)")
    fields: dict[str, float] = Field(default_factory=dict, description="Calibrated confidence per field (0-1)")
    meaning: str = ("How reliable this screening result is, based on photo quality, OCR clarity and how clearly each "
                    "declaration was found. It is NOT a compliance score.")


class Summary(BaseModel):
    total: int
    counts: dict[str, int]
    compliance_score: Optional[float] = None
    mandatory_missing: list[str] = Field(default_factory=list)
    needs_attention: list[str] = Field(default_factory=list)
    confidence: Optional[ConfidenceInfo] = None


class EngineOutput(BaseModel):
    results: list[RuleResult]
    global_flags: list[GlobalFlag]
    summary: Summary


# --------------------------------------------------------------------------- API

class ImageInfo(BaseModel):
    filename: str
    content_type: str = ""
    width: int
    height: int
    ocr_input_width: Optional[int] = None
    ocr_input_height: Optional[int] = None


class ImageEntry(BaseModel):
    """One uploaded photo of the packet (front, back, sides...)."""
    index: int
    filename: str
    content_type: str = ""
    side: str = ""
    width: int
    height: int
    ocr_input_width: Optional[int] = None
    ocr_input_height: Optional[int] = None
    quality: ImageQuality
    ocr_duration_ms: int = 0
    line_count: int = 0
    text_rotation: Optional[int] = Field(default=None, description="Degrees the photo's text was rotated (0/90/270); None = not measured")
    ocr_passes: list[str] = Field(default_factory=list, description="OCR passes run on this photo")


class OcrInfo(BaseModel):
    engine: str
    duration_ms: int = 0
    lines: list[OcrLine]


class AnalysisReport(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    analysis_id: str
    revision: int = 1
    created_at: str
    updated_at: str
    rules_version: str
    schema_version: str
    image: ImageInfo
    image_quality: ImageQuality
    images: list[ImageEntry] = Field(default_factory=list, description="All uploaded photos; images[0] is the primary")
    ocr: OcrInfo
    visual: VisualSignals
    packet: Packet
    batch: Optional[BatchInfo] = None
    facts: FactsResult
    user_facts: dict[str, Any] = Field(default_factory=dict)
    field_overrides: dict[str, str] = Field(default_factory=dict)
    results: list[RuleResult]
    global_flags: list[GlobalFlag]
    summary: Summary
    llm_used: bool = False
    warnings: list[str] = Field(default_factory=list)
    disclaimer: str
    screening_type: str = Field(default="standard", description="'standard' | 'pre_printing' | 'bulk'")
    draft_metadata: Optional[dict[str, Any]] = None
    smart_quality: Optional[dict[str, Any]] = None
    correction_guidance: Optional[list[dict[str, Any]]] = None
    batch_id: Optional[str] = None
    reviewer_notes: Optional[str] = None


class SmartQualityResponse(BaseModel):
    filename: str
    overall_status: Literal["good", "fair", "poor"]
    passed: bool
    can_proceed_with_warning: bool
    issues: list[str] = Field(default_factory=list)
    suggested_action: str
    checks: dict[str, Any] = Field(default_factory=dict)
    metrics: dict[str, Any] = Field(default_factory=dict)


class BulkItemResult(BaseModel):
    index: int
    filename: str
    status: Literal["completed", "failed", "pending"]
    scan_id: Optional[str] = None
    product_name: Optional[str] = None
    category: Optional[str] = None
    compliance_score: Optional[float] = None
    status_counts: dict[str, int] = Field(default_factory=dict)
    quality_status: Optional[str] = None
    error: Optional[str] = None


class BulkScreeningResponse(BaseModel):
    batch_id: str
    created_at: str
    total_files: int
    completed_count: int
    failed_count: int
    items: list[BulkItemResult]


class UpdateNotesRequest(BaseModel):
    notes: str
    reviewed_rule_ids: Optional[list[str]] = None


class ReevaluateRequest(BaseModel):
    analysis_id: str
    facts: dict[str, Any] = Field(default_factory=dict)
    field_overrides: dict[str, str] = Field(
        default_factory=dict, description="subfield -> corrected text; empty string removes the field"
    )


class HealthResponse(BaseModel):
    status: Literal["ok"]
    ocr_ready: bool
    ocr_error: Optional[str] = None
    rules_version: str
    rules_count: int
    llm_enabled: bool
    barcode_backend: str
    pdf_available: bool


class RulesReloadResponse(BaseModel):
    reloaded: bool
    rules_version: str

    rules_count: int
    sha256: str
