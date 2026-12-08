"""Permission boundaries for runtime REA investigations."""
from __future__ import annotations

import urllib.parse
from pathlib import Path
from typing import List, Tuple

from automation.permission_levels import get_permission_manager


class InvestigationPermissions:
    """Enforces approved target paths, URL schemes, and non-execution guarantees for REA."""

    ALLOWED_SCHEMES = {"http", "https"}

    def __init__(self, approved_dirs: Optional[List[Path]] = None):
        self.approved_dirs: List[Path] = [Path(d).resolve() for d in (approved_dirs or [])]
        self._perm = get_permission_manager()

    def add_approved_dir(self, path: str | Path) -> None:
        resolved = Path(path).resolve()
        if resolved not in self.approved_dirs:
            self.approved_dirs.append(resolved)

    def validate_target(self, target: str, owner_authorized: bool = True) -> Tuple[bool, str]:
        if not owner_authorized:
            return False, "Owner authorization is required to investigate any application or website."

        parsed = urllib.parse.urlparse(target)
        if parsed.scheme in self.ALLOWED_SCHEMES and parsed.netloc:
            # Disallow credentialed URLs
            if parsed.username or parsed.password:
                return False, "URLs containing embedded credentials are blocked."
            return True, "Authorized HTTP/HTTPS target"

        p = Path(target).resolve()
        if self._perm.is_path_forbidden(str(p)):
            return False, f"Target path touches protected/secret location: {p}"
        if not p.exists():
            return False, f"Target does not exist: {p}"

        if self.approved_dirs:
            inside = any(p == root or root in p.parents for root in self.approved_dirs)
            if not inside:
                return False, f"Target {p} is outside approved investigation directories."
        return True, "Authorized local investigation target"
