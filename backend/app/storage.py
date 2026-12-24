"""Stores each analysis (report JSON + uploaded image) under backend/data/results/<analysis_id>/."""
from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Optional

from app.config import get_settings
from app.schemas import AnalysisReport, Packet

_ID_RE = re.compile(r"^[a-f0-9]{16}$")
IMAGE_EXTENSIONS = (".jpg", ".png", ".webp", ".bmp", ".tif")


class NotFound(KeyError):
    pass


def new_analysis_id() -> str:
    return uuid.uuid4().hex[:16]


def results_dir() -> Path:
    s = get_settings()
    d = s.resolve(s.results_dir)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _dir(analysis_id: str) -> Path:
    if not _ID_RE.match(analysis_id or ""):
        raise NotFound(analysis_id)
    return results_dir() / analysis_id


def save_report(report: AnalysisReport) -> None:
    d = _dir(report.analysis_id)
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "report.json.tmp"
    tmp.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    tmp.replace(d / "report.json")


def save_image(analysis_id: str, data: bytes, extension: str) -> None:
    ext = extension.lower() if extension.lower() in IMAGE_EXTENSIONS else ".png"
    d = _dir(analysis_id)
    d.mkdir(parents=True, exist_ok=True)
    (d / f"image{ext}").write_bytes(data)


def save_base_packet(analysis_id: str, packet: Packet) -> None:
    """The packet as extracted (before user overrides), so re-evaluation never stacks edits."""
    (_dir(analysis_id) / "base_packet.json").write_text(packet.model_dump_json(), encoding="utf-8")


def load_base_packet(analysis_id: str) -> Packet:
    p = _dir(analysis_id) / "base_packet.json"
    if not p.exists():
        raise NotFound(analysis_id)
    return Packet.model_validate_json(p.read_text(encoding="utf-8"))


def load_report(analysis_id: str) -> AnalysisReport:
    p = _dir(analysis_id) / "report.json"
    if not p.exists():
        raise NotFound(analysis_id)
    return AnalysisReport.model_validate(json.loads(p.read_text(encoding="utf-8")))


def save_extra_image(analysis_id: str, index: int, data: bytes) -> None:
    """Additional packet photos (index >= 1) are stored as image_<index>.jpg; index 0 stays image.<ext>."""
    d = _dir(analysis_id)
    d.mkdir(parents=True, exist_ok=True)
    (d / f"image_{int(index)}.jpg").write_bytes(data)


def image_path(analysis_id: str, index: int = 0) -> Path:
    d = _dir(analysis_id)
    if index:
        p = d / f"image_{int(index)}.jpg"
        if p.exists():
            return p
        raise NotFound(analysis_id)
    for ext in IMAGE_EXTENSIONS:
        p = d / f"image{ext}"
        if p.exists():
            return p
    raise NotFound(analysis_id)


def find_image(analysis_id: str) -> Optional[Path]:
    try:
        return image_path(analysis_id)
    except NotFound:
        return None
