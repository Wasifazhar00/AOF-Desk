"""User-taught label aliases stored locally, scoped by form and target sheet.

The rule store is deliberately plain JSON so users can back it up, inspect it,
and edit it without retraining a model. No document contents are stored here.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


def normalize_label(value: str) -> str:
    value = str(value or "").casefold().strip()
    value = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", value)
    value = re.sub(r"[^\w\u0600-\u06ff]+", " ", value, flags=re.UNICODE)
    return " ".join(value.split())


def _writable_directory(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".aofdesk-write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def default_rules_path() -> Path:
    # In the portable Windows build, keep approved rules beside the EXE when
    # the folder is writable so the whole app folder can travel on a USB drive.
    if getattr(sys, "frozen", False):
        portable = Path(sys.executable).resolve().parent / "AOF-Desk-Data"
        if _writable_directory(portable):
            return portable / "label_rules.json"
    local_root = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    base = local_root / "AOF-Desk"
    base.mkdir(parents=True, exist_ok=True)
    return base / "label_rules.json"


class LabelLearningStore:
    """Stores aliases and explicit corrections, with optional form/sheet scope."""

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else default_rules_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.rules: list[dict[str, Any]] = []
        if self.path.exists():
            try:
                payload = json.loads(self.path.read_text(encoding="utf-8"))
                self.rules = payload.get("rules", [])
            except (OSError, json.JSONDecodeError, AttributeError):
                self.rules = []

    def teach(self, alias: str, field: str, *, form: str = "*",
              target_sheet: str = "", target_cell: str = "",
              note: str = "", region_anchor: dict[str, Any] | None = None) -> None:
        alias_key = normalize_label(alias)
        field_key = str(field).strip()
        if not alias_key or not field_key:
            raise ValueError("Both the label and the canonical field are required.")
        rule = {"alias": alias.strip(), "normalized_alias": alias_key,
                "field": field_key, "form": form.strip() or "*",
                "target_sheet": target_sheet.strip(), "target_cell": target_cell.strip(),
                "note": note.strip()}
        if region_anchor:
            rule["region_anchor"] = {
                "page_index": int(region_anchor.get("page_index", 0)),
                "rect": [float(value) for value in region_anchor.get("rect", [])],
                "page_size": [float(value) for value in region_anchor.get("page_size", [])],
            }
        self.rules = [r for r in self.rules if not (
            r.get("normalized_alias") == alias_key and
            r.get("form", "*") == rule["form"] and
            r.get("target_sheet", "") == rule["target_sheet"] and
            r.get("target_cell", "") == rule["target_cell"])]
        self.rules.append(rule)
        self.save()

    def resolve(self, label: str, *, form: str = "*",
                target_sheet: str = "", target_cell: str = "") -> dict[str, Any] | None:
        key = normalize_label(label)
        matches = [r for r in self.rules if r.get("normalized_alias") == key
                   and r.get("form", "*") in ("*", form)
                   and r.get("target_sheet", "") in ("", target_sheet)
                   and (not target_cell or r.get("target_cell", "") in ("", target_cell))]
        if not matches:
            return None
        destinations = {r.get("target_cell", "") for r in matches}
        if not target_cell and len(destinations - {""}) > 1:
            return None
        matches.sort(key=lambda r: (r.get("form") == form,
                                    r.get("target_sheet") == target_sheet), reverse=True)
        return dict(matches[0])

    def save(self) -> None:
        if self.path.exists():
            backup_folder = self.path.parent / "rule_backups"
            backup_folder.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            shutil.copy2(self.path, backup_folder / f"label_rules_{stamp}.json")
        self.path.write_text(json.dumps({"version": 1, "rules": self.rules},
                                        ensure_ascii=False, indent=2), encoding="utf-8")

    def export_rules(self, destination: str | Path) -> Path:
        target = Path(destination)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({"version": 1, "rules": self.rules},
                                     ensure_ascii=False, indent=2), encoding="utf-8")
        return target

    def import_rules(self, source: str | Path) -> int:
        """Import only validated mapping metadata; ignore arbitrary/customer-data keys."""
        payload = json.loads(Path(source).read_text(encoding="utf-8"))
        incoming = payload.get("rules") if isinstance(payload, dict) else None
        if not isinstance(incoming, list):
            raise ValueError("Invalid label-rules file.")
        validated = []
        for item in incoming:
            if not isinstance(item, dict):
                continue
            alias = str(item.get("alias") or item.get("normalized_alias") or "").strip()
            field = str(item.get("field") or "").strip()
            form = str(item.get("form") or "*").strip() or "*"
            target_sheet = str(item.get("target_sheet") or "").strip()
            target_cell = str(item.get("target_cell") or "").strip().upper()
            if not alias or not field or len(alias) > 160 or len(field) > 160 or len(form) > 120:
                continue
            if target_sheet not in ("", "Data"):
                continue
            if target_cell and not re.fullmatch(r"[A-Z]{1,3}[1-9][0-9]*", target_cell):
                continue
            anchor = item.get("region_anchor")
            clean_anchor = None
            if anchor is not None:
                if not isinstance(anchor, dict):
                    continue
                try:
                    page_index = int(anchor.get("page_index", -1))
                    rect = [float(value) for value in anchor.get("rect", [])]
                    page_size = [float(value) for value in anchor.get("page_size", [])]
                except (TypeError, ValueError):
                    continue
                if (page_index < 0 or len(rect) != 4 or len(page_size) != 2
                        or any(value < 0 or value > 1 for value in rect)
                        or rect[2] <= rect[0] or rect[3] <= rect[1]
                        or any(value <= 0 for value in page_size)):
                    continue
                clean_anchor = {"page_index": page_index, "rect": rect, "page_size": page_size}
            validated.append({
                "alias": alias, "normalized_alias": normalize_label(alias),
                "field": field, "form": form, "target_sheet": target_sheet,
                "target_cell": target_cell,
                # Never import arbitrary notes or extra fields that could contain PII.
                "note": "Imported operator-approved mapping",
                **({"region_anchor": clean_anchor} if clean_anchor else {}),
            })
        if not validated:
            raise ValueError("The rules file contains no valid label mappings.")
        for rule in validated:
            self.rules = [existing for existing in self.rules if not (
                existing.get("normalized_alias") == rule["normalized_alias"]
                and existing.get("form", "*") == rule["form"]
                and existing.get("target_sheet", "") == rule["target_sheet"]
                and existing.get("target_cell", "") == rule["target_cell"])]
            self.rules.append(rule)
        self.save()
        return len(validated)
