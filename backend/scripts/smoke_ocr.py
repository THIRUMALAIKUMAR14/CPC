"""Smoke test: render a label line with OpenCV and read it back with PaddleOCR."""
import numpy as np
import cv2
from paddleocr import PaddleOCR

TEXT = "MRP Rs 50 incl of all taxes"


def main() -> None:
    img = np.full((120, 900, 3), 255, dtype=np.uint8)
    cv2.putText(img, TEXT, (20, 75), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 0, 0), 3, cv2.LINE_AA)

    ocr = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)
    result = ocr.ocr(img, cls=True)

    lines = [(text, conf) for page in (result or []) for _box, (text, conf) in (page or [])]
    for text, conf in lines:
        print(f"{conf:.3f}  {text}")
    if not lines:
        raise SystemExit("OCR returned no text")


if __name__ == "__main__":
    main()
