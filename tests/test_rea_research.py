"""Tests for Runtime REA, EvidenceManager, ReconstructionEngine, ResearchMemory, and FeatureAdoptionManager."""
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ai.feature_adoption_manager import FeatureAdoptionManager, FeatureProposal, FeatureState
from ai.research import ReaManager, TargetClassifier, TargetKind
from memory.database import Database
from memory.research_memory import ResearchMemory
from security.investigation_permissions import InvestigationPermissions


def test_rea_target_classifier_and_permissions(tmp_path):
    clf = TargetClassifier()
    assert clf.classify("https://example.com").kind == TargetKind.WEBSITE
    assert clf.classify("app.apk").kind == TargetKind.ANDROID_APK
    assert clf.classify("native.exe").kind == TargetKind.NATIVE_BINARY

    perms = InvestigationPermissions(approved_dirs=[tmp_path])
    ok, _ = perms.validate_target("https://example.com", owner_authorized=True)
    assert ok is True
    bad_cred, _ = perms.validate_target("https://user:pass@example.com", owner_authorized=True)
    assert bad_cred is False
    bad_auth, _ = perms.validate_target("https://example.com", owner_authorized=False)
    assert bad_auth is False


def test_rea_investigates_js_app_and_apk_safely_with_provenance(tmp_path):
    db = Database(db_path=tmp_path / "rea.db")
    rmem = ResearchMemory(database=db)
    perms = InvestigationPermissions(approved_dirs=[tmp_path])
    rea = ReaManager(permissions=perms, research_memory=rmem)

    # Create sample JS/Three.js app
    js_app = tmp_path / "sample_ui"
    js_app.mkdir()
    (js_app / "package.json").write_text('{"name":"orb-demo","dependencies":{"three":"0.185.1","react":"19.0.0"}}', encoding="utf-8")
    (js_app / "LICENSE").write_text("MIT License\nCopyright (c) 2026 Demo", encoding="utf-8")
    (js_app / "scene.js").write_text("import * as THREE from 'three'; const ws = new WebSocket('ws://localhost');", encoding="utf-8")

    res = rea.investigate(str(js_app), owner_authorized=True)
    assert res["success"] is True
    assert "Three.js" in res["evidence"]["artifacts"]["detected_technologies"]
    assert res["evidence"]["artifacts"]["license"]["permissive_detected"] is True
    assert len(res["mapped_features"]) >= 1

    # Verify saved in ResearchMemory
    found = rmem.search_reports("sample_ui")
    assert len(found) == 1

    # Create synthetic APK zip
    apk_file = tmp_path / "demo.apk"
    with zipfile.ZipFile(apk_file, "w") as zf:
        zf.writestr("AndroidManifest.xml", "binary-manifest-placeholder")
        zf.writestr("classes.dex", "dex-bytes")
        zf.writestr("assets/orb.html", "<html></html>")

    apk_res = rea.investigate(str(apk_file), owner_authorized=True)
    assert apk_res["success"] is True
    assert apk_res["evidence"]["artifacts"]["has_android_manifest"] is True
    assert "classes.dex" in apk_res["evidence"]["artifacts"]["dex_files"]


def test_feature_adoption_blocks_available_without_tests_and_approval(tmp_path):
    db = Database(db_path=tmp_path / "fam.db")
    fam = FeatureAdoptionManager(database=db)
    fam.register_proposal(
        FeatureProposal(
            feature_id="feat-galaxy-lod",
            name="Galaxy LOD Clustering",
            description="Cluster zoomed-out nodes",
            source="MASTER_DIRECTIVE",
        )
    )

    with pytest.raises(ValueError):
        fam.transition("feat-galaxy-lod", FeatureState.AVAILABLE, test_passed=False, owner_approved=True)

    with pytest.raises(ValueError):
        fam.transition("feat-galaxy-lod", FeatureState.AVAILABLE, test_passed=True, owner_approved=False)

    promoted = fam.transition("feat-galaxy-lod", FeatureState.AVAILABLE, test_passed=True, owner_approved=True)
    assert promoted["status"] == "AVAILABLE"
