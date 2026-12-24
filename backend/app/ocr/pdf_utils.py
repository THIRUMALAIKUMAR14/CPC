"""PDF utility for reading and extracting artwork/images from PDF files safely."""
from __future__ import annotations

import io
import logging
from typing import Optional

log = logging.getLogger(__name__)


def extract_images_from_pdf(pdf_bytes: bytes) -> list[tuple[bytes, str]]:
    """Extract embedded images from PDF pages as (bytes, filename) tuples."""
    import pypdf

    images = []
    try:
        reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
        for p_idx, page in enumerate(reader.pages):
            for img_idx, img in enumerate(page.images):
                ext = img.name.split(".")[-1] if "." in img.name else "jpg"
                fname = f"page_{p_idx + 1}_img_{img_idx + 1}.{ext}"
                images.append((img.data, fname))
    except Exception as exc:
        log.warning("PDF extraction error: %s", exc)
    return images
