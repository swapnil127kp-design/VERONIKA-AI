"""Safe document text extraction and secret-path exclusion for Second Brain."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Tuple

logger = logging.getLogger(__name__)

IGNORED_DIRS = {
    ".git",
    ".svn",
    ".hg",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".next",
    "dist",
    "build",
    ".gradle",
}

SECRET_FILENAMES = {".env", ".env.local", ".env.production", "credentials.json", "id_rsa", "id_ed25519"}
SECRET_EXTENSIONS = {".pem", ".key", ".pfx", ".p12", ".keystore", ".jks"}

TEXT_EXTENSIONS = {
    ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs",
    ".md", ".txt", ".rst", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg",
    ".html", ".css", ".scss", ".sql", ".ps1", ".sh", ".bat",
    ".kt", ".java", ".xml", ".csv", ".log",
}


def is_secret_or_ignored_path(path: Path) -> bool:
    """Return True if path is a VCS/cache directory or sensitive credential file."""
    parts_lower = {p.lower() for p in path.parts}
    if parts_lower & IGNORED_DIRS:
        return True
    name_lower = path.name.lower()
    if name_lower in SECRET_FILENAMES or name_lower.startswith(".env."):
        return True
    if path.suffix.lower() in SECRET_EXTENSIONS:
        return True
    return False


def extract_document_text(path: Path, max_chars: int = 50_000) -> Tuple[str, str]:
    """Extract readable text from supported files without executing anything.

    Returns (text, status) where status is 'extracted' | 'unsupported' | 'error'.
    """
    if is_secret_or_ignored_path(path):
        return "", "ignored_secret"

    ext = path.suffix.lower()
    if ext in TEXT_EXTENSIONS:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")[:max_chars]
            return text, "extracted"
        except Exception as exc:
            logger.debug("Failed reading %s: %s", path, exc)
            return "", "error"

    if ext == ".pdf":
        try:
            import pypdf  # type: ignore

            reader = pypdf.PdfReader(str(path))
            chunks = [page.extract_text() or "" for page in reader.pages[:25]]
            return "\n".join(chunks)[:max_chars], "extracted"
        except ImportError:
            return "", "unsupported"
        except Exception as exc:
            logger.debug("PDF extraction error for %s: %s", path, exc)
            return "", "error"

    return "", "unsupported"
