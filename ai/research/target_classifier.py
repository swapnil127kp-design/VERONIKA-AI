"""Target classifier for VERONIKA Runtime REA investigations."""
from __future__ import annotations

import urllib.parse
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class TargetKind(str, Enum):
    WEBSITE = "website"
    JAVASCRIPT_ELECTRON = "javascript_electron"
    ANDROID_APK = "android_apk"
    DOTNET_ASSEMBLY = "dotnet_assembly"
    NATIVE_BINARY = "native_binary"
    PYTHON_SOURCE = "python_source"
    ARCHIVE = "archive"
    UNKNOWN = "unknown"


@dataclass
class TargetClassification:
    target: str
    kind: TargetKind
    recommended_method: str
    requires_native_decompiler: bool = False
    notes: str = ""


class TargetClassifier:
    """Classifies supplied URLs, packages, binaries, and source directories."""

    def classify(self, target: str) -> TargetClassification:
        parsed = urllib.parse.urlparse(target)
        if parsed.scheme in ("http", "https") and parsed.netloc:
            return TargetClassification(
                target=target,
                kind=TargetKind.WEBSITE,
                recommended_method="browser_dom_and_asset_inspection",
                notes="Inspect DOM, JS bundles, Three.js/animation hints, and public assets.",
            )

        p = Path(target)
        suffix = p.suffix.lower()
        if suffix == ".apk":
            return TargetClassification(
                target=target,
                kind=TargetKind.ANDROID_APK,
                recommended_method="apk_container_and_rea_android",
                notes="Inspect APK entries, manifests, DEX/native libs, and assets without executing.",
            )
        if suffix in (".exe", ".dll", ".so", ".dylib"):
            return TargetClassification(
                target=target,
                kind=TargetKind.NATIVE_BINARY,
                recommended_method="rea_native_decompiler",
                requires_native_decompiler=True,
                notes="Requires rea-agents + Ghidra/Hopper/IDA provider for full decompilation.",
            )
        if suffix == ".asar" or (p.is_dir() and (p / "package.json").exists()):
            return TargetClassification(
                target=target,
                kind=TargetKind.JAVASCRIPT_ELECTRON,
                recommended_method="javascript_electron_static",
                notes="Inspect package.json, JS/TS modules, Electron main/renderer, and UI components.",
            )
        if p.is_dir() and any(p.glob("*.py")):
            return TargetClassification(
                target=target,
                kind=TargetKind.PYTHON_SOURCE,
                recommended_method="python_source_inspection",
            )
        if suffix in (".zip", ".aab", ".jar"):
            return TargetClassification(
                target=target,
                kind=TargetKind.ARCHIVE,
                recommended_method="archive_inventory",
            )
        return TargetClassification(
            target=target,
            kind=TargetKind.UNKNOWN,
            recommended_method="metadata_only",
            notes="Format not directly recognized; inspect static metadata only.",
        )
