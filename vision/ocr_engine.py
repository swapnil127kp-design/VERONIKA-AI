"""VERONIKA AI — Local On-Demand OCR Engine."""
from __future__ import annotations

import io
import logging
from typing import Dict

logger = logging.getLogger(__name__)


class OCREngine:
    """Extracts text from images locally using pytesseract/Tesseract when installed."""

    def is_available(self) -> bool:
        try:
            import pytesseract  # noqa: F401
            from PIL import Image  # noqa: F401
            pytesseract.get_tesseract_version()
            return True
        except Exception:
            return False

    def extract_text_from_bytes(self, image_bytes: bytes, lang: str = "eng") -> Dict[str, object]:
        try:
            import pytesseract  # type: ignore
            from PIL import Image  # type: ignore
        except ImportError as exc:
            return {"available": False, "text": "", "error": f"OCR dependency missing: {exc}"}

        try:
            img = Image.open(io.BytesIO(image_bytes))
            text = pytesseract.image_to_string(img, lang=lang).strip()
            return {"available": True, "text": text, "error": ""}
        except Exception as exc:
            return {"available": False, "text": "", "error": f"OCR execution failed: {exc}"}
