"""Static & container behavior analyzer for REA investigations (never executes targets)."""
from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from typing import Dict, List


class BehaviorAnalyzer:
    """Extracts verified structural evidence from local apps, HTML/JS, and APKs."""

    def analyze_javascript_or_web_dir(self, path: Path) -> Dict[str, object]:
        observed: List[str] = []
        frameworks: List[str] = []
        files_checked = 0

        pkg_file = path / "package.json"
        if pkg_file.exists():
            try:
                pkg = json.loads(pkg_file.read_text(encoding="utf-8", errors="replace"))
                deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
                frameworks.extend(sorted(deps.keys())[:25])
                observed.append(f"package.json declares {len(deps)} dependencies")
            except Exception:
                pass

        patterns = {
            "Three.js": re.compile(r"\bthree\b|WebGLRenderer|OrbitControls", re.I),
            "WebSocket": re.compile(r"\bWebSocket\b"),
            "MediaPipe": re.compile(r"mediapipe|HandLandmarker", re.I),
            "React": re.compile(r"react-dom|useState|useEffect"),
            "Next.js": re.compile(r"next/|NextConfig"),
        }
        detected_tech = set()
        for f in list(path.rglob("*"))[:300]:
            if not f.is_file() or f.suffix.lower() not in (".js", ".ts", ".tsx", ".jsx", ".html", ".css"):
                continue
            if any(part in ("node_modules", ".next", ".git") for part in f.parts):
                continue
            files_checked += 1
            text = f.read_text(encoding="utf-8", errors="replace")[:20000]
            for label, pat in patterns.items():
                if pat.search(text):
                    detected_tech.add(label)

        return {
            "files_inspected": files_checked,
            "package_dependencies": frameworks,
            "detected_technologies": sorted(detected_tech),
            "observed_facts": observed,
        }

    def analyze_apk(self, apk_path: Path) -> Dict[str, object]:
        """Inspect APK ZIP container safely without executing or extracting untrusted code."""
        if not apk_path.exists() or not zipfile.is_zipfile(apk_path):
            return {"valid_zip": False, "observed_facts": ["Not a valid APK/ZIP archive"]}

        with zipfile.ZipFile(apk_path, "r") as zf:
            names = zf.namelist()
        dex_files = [n for n in names if n.endswith(".dex")]
        native_libs = [n for n in names if n.startswith("lib/") and n.endswith(".so")]
        assets = [n for n in names if n.startswith("assets/")][:50]
        has_manifest = "AndroidManifest.xml" in names

        return {
            "valid_zip": True,
            "entry_count": len(names),
            "has_android_manifest": has_manifest,
            "dex_files": dex_files,
            "native_libraries": native_libs[:30],
            "sample_assets": assets,
            "limitations": [
                "Static ZIP container inspection only; binary XML/DEX decompilation requires apktool/jadx or rea-agents."
            ],
        }

    def analyze_html_snippet(self, html: str) -> Dict[str, object]:
        scripts = re.findall(r'<script[^>]+src=["\']([^"\']+)["\']', html, re.I)
        links = re.findall(r'<link[^>]+href=["\']([^"\']+)["\']', html, re.I)
        tech = []
        if "three" in html.lower():
            tech.append("Three.js")
        if "mediapipe" in html.lower():
            tech.append("MediaPipe")
        if "websocket" in html.lower():
            tech.append("WebSocket")
        return {
            "script_sources": scripts[:40],
            "stylesheets": links[:25],
            "detected_technologies": tech,
        }
