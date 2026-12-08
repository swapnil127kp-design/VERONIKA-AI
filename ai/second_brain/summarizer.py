"""Lightweight extractive summarizer for Second Brain documents."""
from __future__ import annotations

import re
from typing import List


def summarize_text(text: str, filename: str = "", max_chars: int = 360) -> str:
    """Generate a concise factual summary from headings, docstrings, and leading lines."""
    if not text or not text.strip():
        return f"Empty or binary file: {filename}" if filename else ""

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    highlights: List[str] = []

    for ln in lines[:40]:
        if ln.startswith(("#", '"""', "'''", "//", "/*")):
            cleaned = re.sub(r'^[#/*"\'\s]+', "", ln).strip()
            if cleaned and cleaned not in highlights:
                highlights.append(cleaned)
        elif re.match(r"^(class |def |async def |export function |export class |interface )", ln):
            highlights.append(ln[:100])
        if len(" | ".join(highlights)) >= max_chars:
            break

    if not highlights:
        highlights = [ln[:140] for ln in lines[:3]]

    summary = " | ".join(highlights)
    if len(summary) > max_chars:
        summary = summary[: max_chars - 3].rstrip() + "..."
    return summary
