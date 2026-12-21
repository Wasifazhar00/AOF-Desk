"""User-taught label aliases stored locally, scoped by form and target sheet.

The rule store is deliberately plain JSON so users can back it up, inspect it,
and edit it without retraining a model. No document contents are stored here.
"""
from __future__ import annotations

import json
import re
import shutil
import hashlib
import os
import uuid
from datetime import datetime
from pathlib import Path
import sys
from typing import Any


def normalize_label(value: str) -> str:
    value = str(value or "").casefold().strip()
    value = re.sub(r"[\u064b-\u065f\u0670\u0640]", "", value)
    value = re.sub(r"[^\w\u0600-\u06ff]+", " ", value, flags=re.UNICODE)
    return " ".join(value.split())


def _rule_alias_keys(rule: dict[str, Any]) -> set[str]:
    """Return normalized English and Urdu aliases, including merged aliases."""
    values = [
        rule.get("alias", ""), rule.get("urdu_alias", ""),
        *(rule.get("aliases", []) if isinstance(rule.get("aliases"), list) else []),
        *(rule.get("urdu_aliases", []) if isinstance(rule.get("urdu_aliases"), list) else []),
    ]
    return {normalize_label(value) for value in values if normalize_label(value)}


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
    """Return the current rule path and safely migrate rules from older releases."""
    from .portable_paths import portable_folder, portable_root

    root = portable_root()
    target = portable_folder("Learning") / "label_rules.json"
    if target.exists():
        return target

    # Earlier versions stored label_rules.json directly in AOF-Desk-Data.
    # A read-only Program Files install now falls back to LOCALAPPDATA, so
    # check both the selected data root and the old executable-adjacent root.
    legacy_paths = [root / "label_rules.json"]
    if getattr(sys, "frozen", False):
        executable_root = Path(sys.executable).resolve().parent / "AOF-Desk-Data"
        if executable_root not in {root, root.resolve()}:
            legacy_paths.append(executable_root / "label_rules.json")

    for legacy in legacy_paths:
        if not legacy.is_file():
            continue
        temporary = target.with_name(target.name + ".migration.tmp")
        try:
            payload = json.loads(legacy.read_text(encoding="utf-8"))
            if (not isinstance(payload, dict)
                    or not isinstance(payload.get("rules"), list)
                    or not isinstance(payload.get("audit", []), list)):
                continue
            temporary.unlink(missing_ok=True)
            shutil.copy2(legacy, temporary)
            copied = json.loads(temporary.read_text(encoding="utf-8"))
            if not isinstance(copied, dict) or not isinstance(copied.get("rules"), list):
                temporary.unlink(missing_ok=True)
                continue
            temporary.replace(target)

            # Preserve the most recent local snapshots too; never overwrite a
            # newer backup already present in the destination.
            old_backups = legacy.parent / "rule_backups"
            new_backups = target.parent / "rule_backups"
            if old_backups.is_dir():
                new_backups.mkdir(parents=True, exist_ok=True)
                snapshots = sorted(
                    old_backups.glob("label_rules_*.json"),
                    key=lambda item: item.stat().st_mtime,
                    reverse=True,
                )
                for snapshot in snapshots[:20]:
                    destination = new_backups / snapshot.name
                    if not destination.exists():
                        try:
                            shutil.copy2(snapshot, destination)
                        except OSError:
                            continue
            break
        except (OSError, json.JSONDecodeError, ValueError):
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
    return target



class LabelLearningStore:
    """Stores aliases and explicit corrections, with optional form/sheet scope."""

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else default_rules_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.rules: list[dict[str, Any]] = []
        self.audit: list[dict[str, Any]] = []
        self._usage_dirty = False
        self.recovered_corrupt_file: Path | None = None
        if self.path.exists():
            try:
                payload = json.loads(self.path.read_text(encoding="utf-8"))
                if (not isinstance(payload, dict)
                        or not isinstance(payload.get("rules"), list)
                        or not isinstance(payload.get("audit", []), list)
                        or any(not isinstance(rule, dict) for rule in payload["rules"])
                        or any(not isinstance(entry, dict) for entry in payload.get("audit", []))):
                    raise ValueError("Learning rules file has an invalid structure.")
                self.rules = payload["rules"]
                self.audit = payload.get("audit", [])
            except (OSError, json.JSONDecodeError, ValueError):
                # Preserve damaged rules instead of silently replacing them with
                # an empty store. The recovery copy remains available to the user.
                stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
                recovery = self.path.with_name(
                    f"{self.path.stem}.corrupt-{stamp}{self.path.suffix}"
                )
                try:
                    os.replace(self.path, recovery)
                except OSError as move_error:
                    raise OSError(
                        "The local learning rules file is damaged and could not be "
                        "preserved for recovery. No learning data was overwritten."
                    ) from move_error
                self.recovered_corrupt_file = recovery
                self.rules = []
                self.audit = []

    def teach(self, alias: str, field: str, *, form: str = "*",
              target_sheet: str = "", target_cell: str = "",
              note: str = "", region_anchor: dict[str, Any] | None = None,
              urdu_alias: str = "", approved_by: str = "",
              field_type: str = "", template_fingerprint: str = "") -> None:
        alias_key = normalize_label(alias)
        field_key = str(field).strip()
        if not alias_key or not field_key:
            raise ValueError("Both the label and the canonical field are required.")
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        previous = next((r for r in self.rules if
            r.get("normalized_alias") == alias_key and
            r.get("form", "*") == (form.strip() or "*") and
            r.get("target_sheet", "") == target_sheet.strip() and
            r.get("target_cell", "") == target_cell.strip()), {})
        urdu_key = normalize_label(urdu_alias)
        rule = {"alias": alias.strip(), "normalized_alias": alias_key,
                "urdu_alias": urdu_alias.strip(),
                "normalized_urdu_alias": urdu_key,
                "field": field_key, "form": form.strip() or "*",
                "target_sheet": target_sheet.strip(), "target_cell": target_cell.strip(),
                "note": note.strip(), "enabled": bool(previous.get("enabled", True)),
                "created_at": previous.get("created_at", now), "updated_at": now,
                "last_used_at": previous.get("last_used_at"),
                "hit_count": int(previous.get("hit_count", 0)),
                "override_count": int(previous.get("override_count", 0)),
                "last_override_at": previous.get("last_override_at"),
                "approved_by": str(approved_by or previous.get("approved_by", "")).strip(),
                "field_type": str(field_type or previous.get("field_type", "")).strip(),
                "template_fingerprint": str(template_fingerprint or previous.get("template_fingerprint", "")).strip()}
        if region_anchor:
            rule["region_anchor"] = {
                "page_index": int(region_anchor.get("page_index", 0)),
                "rect": [float(value) for value in region_anchor.get("rect", [])],
                "page_size": [float(value) for value in region_anchor.get("page_size", [])],
            }
            if region_anchor.get("template_fingerprint"):
                rule["region_anchor"]["template_fingerprint"] = str(region_anchor["template_fingerprint"])
                rule["template_fingerprint"] = str(region_anchor["template_fingerprint"])
        self.rules = [r for r in self.rules if not (
            r.get("normalized_alias") == alias_key and
            r.get("form", "*") == rule["form"] and
            r.get("target_sheet", "") == rule["target_sheet"] and
            r.get("target_cell", "") == rule["target_cell"])]
        self.rules.append(rule)
        self.audit.append({"action": "teach_or_update", "alias": alias.strip(),
                           "field": field_key, "form": rule["form"],
                           "approved_by": rule["approved_by"], "timestamp": now})
        self.audit = self.audit[-500:]
        self.save()

    def record_event(self, action: str, *, approved_by: str = "operator",
                     details: dict[str, Any] | None = None) -> None:
        """Persist a privacy-safe workflow event without customer values or file paths.

        Only allowlisted counters and a save-mode enum are retained, preventing
        arbitrary metadata, extracted text, identifiers, and paths from being logged.
        """
        event = {
            "action": re.sub(r"[^a-z0-9_]+", "_", str(action).casefold())[:40],
            "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
            "approved_by": str(approved_by or "operator").strip()[:100],
        }
        supplied = details if isinstance(details, dict) else {}
        for key in ("update_count", "clear_count", "field_count"):
            value = supplied.get(key)
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                event[key] = value
        save_mode = supplied.get("save_mode")
        if save_mode in {"native_excel", "compatibility"}:
            event["save_mode"] = save_mode

        previous_audit = list(self.audit)
        self.audit.append(event)
        self.audit = self.audit[-500:]
        try:
            self.save(backup=False)
        except Exception:
            self.audit = previous_audit
            raise

    def _record_audit(self, action: str, rule: dict[str, Any], approved_by: str = "") -> None:
        self.audit.append({
            "action": action,
            "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
            "approved_by": str(approved_by or rule.get("approved_by", "")).strip(),
            "alias": str(rule.get("alias", "")),
            "field": str(rule.get("field", "")),
            "form": str(rule.get("form", "*")),
            "target_cell": str(rule.get("target_cell", "")),
        })
        self.audit = self.audit[-500:]

    def resolve(self, label: str, *, form: str = "*",
                target_sheet: str = "", target_cell: str = "") -> dict[str, Any] | None:
        key = normalize_label(label)
        matches = [r for r in self.rules if r.get("enabled", True)
                   and key in _rule_alias_keys(r)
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
        selected = matches[0]
        selected["hit_count"] = int(selected.get("hit_count", 0)) + 1
        selected["last_used_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        # Matching can happen many times during one extraction. Persist the
        # complete JSON file once after the batch, not once per matching field.
        self._usage_dirty = True
        return dict(selected)

    def flush_usage_stats(self) -> bool:
        """Persist accumulated rule-hit metadata once after a matching batch."""
        if not self._usage_dirty:
            return False
        self.save(backup=False)
        return True



    def choose_conflict_winner(self, rule_index: int) -> int:
        """Keep the selected mapping enabled and disable its same-alias peers."""
        if not 0 <= rule_index < len(self.rules):
            raise IndexError("Learning rule index is out of range.")
        winner = self.rules[rule_index]
        aliases = {winner.get("normalized_alias"), winner.get("normalized_urdu_alias")} - {None, ""}
        disabled = 0
        for index, rule in enumerate(self.rules):
            if index == rule_index:
                continue
            other_aliases = {rule.get("normalized_alias"), rule.get("normalized_urdu_alias")}
            if (rule.get("form", "*") == winner.get("form", "*")
                    and aliases.intersection(other_aliases) and rule.get("enabled", True)):
                rule["enabled"] = False
                rule["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
                disabled += 1
        if disabled:
            self._record_audit("resolve_conflict", winner)
            self.save()
        return disabled

    def record_override(self, alias: str, *, form: str = "*",
                        target_cell: str = "") -> int:
        """Record that an operator changed a value associated with a learned label."""
        key = normalize_label(alias)
        changed = 0
        for rule in self.rules:
            if (rule.get("enabled", True)
                    and key in _rule_alias_keys(rule)
                    and rule.get("form", "*") in ("*", form)
                    and (not target_cell or rule.get("target_cell", "") in ("", target_cell))):
                rule["override_count"] = int(rule.get("override_count", 0)) + 1
                rule["last_override_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
                changed += 1
        if changed:
            self.save(backup=False)
        return changed

    def effectiveness_warnings(self) -> list[dict[str, Any]]:
        """Flag rules whose operator override ratio suggests a poor mapping."""
        warnings = []
        for rule in self.rules:
            hits = int(rule.get("hit_count", 0))
            overrides = int(rule.get("override_count", 0))
            if hits >= 3 and overrides / max(hits, 1) >= 0.4:
                warnings.append({"rule": rule, "override_rate": overrides / hits})
        return warnings

    @staticmethod
    def page_template_fingerprint(page_size: list[float], page_text: str) -> str:
        """Hash page dimensions and normalized static text."""
        normalized = " ".join(str(page_text or "").casefold().split())
        payload = json.dumps([round(float(page_size[0]), 1), round(float(page_size[1]), 1), normalized],
                             ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def matching_region_anchors(self, *, form: str, template_fingerprint: str) -> list[dict[str, Any]]:
        """Return only region anchors whose stored page fingerprint exactly matches."""
        if not template_fingerprint:
            return []
        return [dict(rule) for rule in self.rules
                if rule.get("enabled", True)
                and rule.get("form", "*") in ("*", form)
                and isinstance(rule.get("region_anchor"), dict)
                and rule["region_anchor"].get("template_fingerprint") == template_fingerprint]

    def set_enabled(self, index: int, enabled: bool) -> None:
        if not 0 <= index < len(self.rules):
            raise IndexError("Learning rule index is out of range.")
        self.rules[index]["enabled"] = bool(enabled)
        self.rules[index]["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        self._record_audit("enable" if enabled else "disable", self.rules[index])
        self.save()

    def save(self, *, backup: bool = True) -> None:
        """Persist rules atomically; keep a verified snapshot before replacement."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if backup and self.path.exists():
            backup_folder = self.path.parent / "rule_backups"
            backup_folder.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            snapshot = backup_folder / f"label_rules_{stamp}.json"
            snapshot_temp = snapshot.with_name(f".{snapshot.name}.{uuid.uuid4().hex}.tmp")
            try:
                shutil.copy2(self.path, snapshot_temp)
                source_hash = hashlib.sha256(self.path.read_bytes()).digest()
                copied_hash = hashlib.sha256(snapshot_temp.read_bytes()).digest()
                if source_hash != copied_hash:
                    raise OSError("Learning rules backup failed SHA-256 verification.")
                os.replace(snapshot_temp, snapshot)
            finally:
                snapshot_temp.unlink(missing_ok=True)
            backups = sorted(backup_folder.glob("label_rules_*.json"),
                             key=lambda item: item.stat().st_mtime, reverse=True)
            for stale in backups[20:]:
                stale.unlink(missing_ok=True)

        payload = {"version": 1, "rules": self.rules, "audit": self.audit[-500:]}
        temporary = self.path.with_name(f".{self.path.name}.{uuid.uuid4().hex}.tmp")
        try:
            with temporary.open("w", encoding="utf-8", newline="") as stream:
                json.dump(payload, stream, ensure_ascii=False, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            check = json.loads(temporary.read_text(encoding="utf-8"))
            if (not isinstance(check, dict) or not isinstance(check.get("rules"), list)
                    or not isinstance(check.get("audit"), list)
                    or any(not isinstance(rule, dict) for rule in check["rules"])
                    or any(not isinstance(entry, dict) for entry in check["audit"])):
                raise OSError("The temporary learning rules file failed validation.")
            os.replace(temporary, self.path)
        finally:
            temporary.unlink(missing_ok=True)
        self._usage_dirty = False

    
    def matching_region_anchor(self, label: str, *, form: str,
                               template_fingerprint: str) -> dict[str, Any] | None:
        """Return an exact alias/form/layout match, independent of destination filtering."""
        if not template_fingerprint:
            return None
        key = normalize_label(label)
        for rule in self.rules:
            aliases = _rule_alias_keys(rule)
            if not rule.get("enabled", True) or key not in aliases:
                continue
            if rule.get("form", "*") not in ("*", form):
                continue
            anchor = rule.get("region_anchor")
            if not isinstance(anchor, dict):
                continue
            saved = anchor.get("template_fingerprint") or rule.get("template_fingerprint", "")
            if saved == template_fingerprint:
                return dict(anchor)
        return None

    def merge_rules(self, rule_indices: list[int], *, approved_by: str = "") -> dict[str, Any]:
        """Merge aliases only when selected rules share the exact same destination."""
        indices = sorted(set(int(index) for index in rule_indices))
        if len(indices) < 2:
            raise ValueError("Select at least two rules to merge.")
        if any(index < 0 or index >= len(self.rules) for index in indices):
            raise IndexError("A selected learning rule no longer exists.")
        selected = [self.rules[index] for index in indices]
        signatures = {
            (rule.get("form", "*"), rule.get("target_sheet", ""),
             rule.get("target_cell", ""), rule.get("field", ""))
            for rule in selected
        }
        if len(signatures) != 1:
            raise ValueError(
                "These rules have different form profiles or Data destinations. "
                "They cannot be safely merged. Choose a winner or tighten the scope instead."
            )
        primary = dict(selected[0])
        aliases, urdu_aliases = [], []
        for rule in selected:
            alias = str(rule.get("alias", "")).strip()
            if alias and alias.casefold() not in {item.casefold() for item in aliases}:
                aliases.append(alias)
            urdu = str(rule.get("urdu_alias", "")).strip()
            if urdu and urdu not in urdu_aliases:
                urdu_aliases.append(urdu)
        primary.update({
            "alias": aliases[0], "normalized_alias": normalize_label(aliases[0]),
            "aliases": aliases,
            "urdu_alias": urdu_aliases[0] if urdu_aliases else "",
            "normalized_urdu_alias": normalize_label(urdu_aliases[0]) if urdu_aliases else "",
            "urdu_aliases": urdu_aliases,
            "hit_count": sum(int(rule.get("hit_count", 0)) for rule in selected),
            "override_count": sum(int(rule.get("override_count", 0)) for rule in selected),
            "enabled": any(rule.get("enabled", True) for rule in selected),
            "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "approved_by": str(approved_by or primary.get("approved_by", "")).strip(),
        })
        for index in reversed(indices):
            self.rules.pop(index)
        self.rules.append(primary)
        self._record_audit("merge_rules", primary, approved_by=approved_by)
        self.save()
        return dict(primary)

    def matching_rules(self, label: str, *, form: str = "*",
                       target_sheet: str = "", target_cell: str = "") -> list[dict[str, Any]]:
        """Return all enabled matches without mutating usage metadata."""
        key = normalize_label(label)
        matches = [rule for rule in self.rules if rule.get("enabled", True)
                   and key in (rule.get("normalized_alias"), rule.get("normalized_urdu_alias"))
                   and rule.get("form", "*") in ("*", form)
                   and rule.get("target_sheet", "") in ("", target_sheet)
                   and (not target_cell or rule.get("target_cell", "") in ("", target_cell))]
        return sorted(matches, key=lambda rule: (
            rule.get("form") == form, rule.get("target_sheet") == target_sheet
        ), reverse=True)

    def test_mapping(self, label: str, *, form: str = "*",
                     target_sheet: str = "Data", target_cell: str = "") -> dict[str, Any]:
        """Dry-run a label resolution without changing the rule store."""
        matches = self.matching_rules(label, form=form, target_sheet=target_sheet,
                                      target_cell=target_cell)
        destinations = {(item.get("target_sheet", ""), item.get("target_cell", ""),
                         item.get("field", "")) for item in matches}
        if not matches:
            return {"status": "unmatched", "matches": []}
        if len(destinations) > 1 and not target_cell:
            return {"status": "conflict", "matches": matches}
        return {"status": "matched", "winner": matches[0], "matches": matches}

    def conflicts(self) -> list[dict[str, Any]]:
        """Group enabled same-scope aliases that point at multiple destinations."""
        groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for rule in self.rules:
            if not rule.get("enabled", True):
                continue
            keys = _rule_alias_keys(rule)
            for key in keys:
                groups.setdefault((key, rule.get("form", "*")), []).append(rule)
        result = []
        for (alias, form), rules in groups.items():
            destinations = {(r.get("target_sheet", ""), r.get("target_cell", ""), r.get("field", ""))
                            for r in rules}
            if len(destinations) > 1:
                result.append({"alias": alias, "form": form, "rules": rules,
                               "reason": "The same normalized label and form scope resolve to multiple destinations."})
        return result

    def preview_import(self, source: str | Path) -> list[dict[str, Any]]:
        """Classify incoming safe mapping metadata without changing local rules."""
        payload = json.loads(Path(source).read_text(encoding="utf-8"))
        if isinstance(payload, dict) and payload.get("schema_version") == 1:
            incoming = payload.get("rules")
            canonical = json.dumps(incoming, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            expected = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            if payload.get("sha256") != expected:
                raise ValueError("Form bundle integrity check failed. The file may be damaged or modified.")
        else:
            incoming = payload.get("rules") if isinstance(payload, dict) else None
        if not isinstance(incoming, list):
            raise ValueError("Invalid label-rules file.")
        preview = []
        for item in incoming:
            if not isinstance(item, dict):
                continue
            alias = str(item.get("alias") or "").strip()
            field = str(item.get("field") or "").strip()
            form = str(item.get("form") or "*").strip() or "*"
            target_sheet = str(item.get("target_sheet") or "").strip()
            target_cell = str(item.get("target_cell") or "").strip().upper()
            if not alias or not field or len(alias) > 160 or len(field) > 160 or len(form) > 120:
                continue
            if target_sheet not in ("", "Data") or (target_cell and not re.fullmatch(r"[A-Z]{1,3}[1-9][0-9]*", target_cell)):
                continue
            normalized = normalize_label(alias)
            existing = next((r for r in self.rules if r.get("normalized_alias") == normalized
                             and r.get("form", "*") == form
                             and r.get("target_sheet", "") == target_sheet
                             and r.get("target_cell", "") == target_cell), None)
            incoming_rule = {"alias": alias, "field": field, "form": form,
                             "target_sheet": target_sheet, "target_cell": target_cell,
                             "urdu_alias": str(item.get("urdu_alias") or "").strip(),
                             "field_type": str(item.get("field_type") or "").strip(),
                             "enabled": bool(item.get("enabled", True))}
            anchor = item.get("region_anchor")
            if isinstance(anchor, dict):
                try:
                    page_index = int(anchor.get("page_index", -1))
                    rect = [float(value) for value in anchor.get("rect", [])]
                    page_size = [float(value) for value in anchor.get("page_size", [])]
                    if (page_index >= 0 and len(rect) == 4 and len(page_size) == 2
                            and all(0 <= value <= 1 for value in rect)
                            and rect[2] > rect[0] and rect[3] > rect[1]
                            and all(value > 0 for value in page_size)):
                        incoming_rule["region_anchor"] = {
                            "page_index": page_index, "rect": rect, "page_size": page_size,
                            "template_fingerprint": str(anchor.get("template_fingerprint") or ""),
                        }
                except (TypeError, ValueError):
                    pass
            if existing is None:
                competing = next((rule for rule in self.rules if
                    rule.get("enabled", True)
                    and rule.get("normalized_alias") == normalized
                    and rule.get("form", "*") == form
                    and (rule.get("target_sheet", ""), rule.get("target_cell", ""))
                        != (target_sheet, target_cell)), None)
                status = "Conflict" if competing else "New"
            elif (existing.get("field") == field and
                  existing.get("urdu_alias", "") == incoming_rule["urdu_alias"] and
                  existing.get("enabled", True) == incoming_rule["enabled"]):
                status = "Unchanged"
            else:
                status = "Changed"
            preview.append({"status": status, "rule": incoming_rule})
        return preview


    def apply_import_preview(self, preview: list[dict[str, Any]],
                             selected_indices: list[int] | None = None) -> int:
        """Apply only operator-selected New/Changed/Conflict rows from a preview."""
        selected = set(range(len(preview))) if selected_indices is None else {int(i) for i in selected_indices}
        accepted = []
        for index, entry in enumerate(preview):
            if index not in selected or entry.get("status") == "Unchanged":
                continue
            if entry.get("status") not in ("New", "Changed", "Conflict"):
                continue
            item = entry.get("rule", {})
            alias = str(item.get("alias") or "").strip()
            field = str(item.get("field") or "").strip()
            form = str(item.get("form") or "*").strip() or "*"
            sheet = str(item.get("target_sheet") or "").strip()
            cell = str(item.get("target_cell") or "").strip().upper()
            if not alias or not field or sheet not in ("", "Data"):
                continue
            if cell and not re.fullmatch(r"[A-Z]{1,3}[1-9][0-9]*", cell):
                continue
            accepted.append((alias, field, form, sheet, cell, item))
        if not accepted:
            return 0
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        for alias, field, form, sheet, cell, item in accepted:
            key = normalize_label(alias)
            previous = next((rule for rule in self.rules
                if rule.get("normalized_alias") == key
                and rule.get("form", "*") == form
                and rule.get("target_sheet", "") == sheet
                and rule.get("target_cell", "") == cell), {})
            clean = {
                "alias": alias, "normalized_alias": key,
                "urdu_alias": str(item.get("urdu_alias") or "").strip(),
                "normalized_urdu_alias": normalize_label(str(item.get("urdu_alias") or "")),
                "field": field, "form": form, "target_sheet": sheet, "target_cell": cell,
                "enabled": bool(item.get("enabled", True)),
                "created_at": previous.get("created_at", now), "updated_at": now,
                "last_used_at": previous.get("last_used_at"),
                "hit_count": int(previous.get("hit_count", 0)),
                "override_count": int(previous.get("override_count", 0)),
                "field_type": str(item.get("field_type") or ""),
                "note": "Imported operator-approved mapping",
                **({"region_anchor": item["region_anchor"]} if item.get("region_anchor") else {}),
            }
            self.rules = [rule for rule in self.rules if not (
                rule.get("normalized_alias") == key and rule.get("form", "*") == form
                and rule.get("target_sheet", "") == sheet and rule.get("target_cell", "") == cell)]
            self.rules.append(clean)
            self._record_audit("import", clean)
        self.save()
        return len(accepted)

    def restore_snapshot(self, snapshot: str | Path) -> int:
        """Restore a validated local rule backup, backing up current rules first."""
        payload = json.loads(Path(snapshot).read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or not isinstance(payload.get("rules"), list):
            raise ValueError("The selected learning backup is invalid.")
        restored = []
        for item in payload["rules"]:
            if not isinstance(item, dict):
                continue
            alias = str(item.get("alias") or "").strip()
            field = str(item.get("field") or "").strip()
            if not alias or not field:
                continue
            restored.append({**item, "normalized_alias": normalize_label(alias),
                             "normalized_urdu_alias": normalize_label(item.get("urdu_alias", ""))})
        if not restored and payload["rules"]:
            raise ValueError("The selected backup contains no valid mappings.")
        self.save()
        self.rules = restored
        self._record_audit("restore", {"alias": "*", "field": str(len(restored)) + " rules", "form": "*"})
        self.save(backup=False)
        return len(restored)

    def export_form_bundle(self, destination: str | Path, form: str) -> Path:
        """Export one form's rules with a stable content hash and schema version."""
        selected = [rule for rule in self.rules if rule.get("form", "*") == form]
        canonical = json.dumps(selected, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        bundle = {"schema_version": 1, "form": form,
                  "sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
                  "rules": selected}
        target = Path(destination)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(bundle, ensure_ascii=False, indent=2), encoding="utf-8")
        return target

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
                fingerprint = str(anchor.get("template_fingerprint") or "")
                if fingerprint and not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
                    continue
                clean_anchor = {"page_index": page_index, "rect": rect, "page_size": page_size,
                                "template_fingerprint": fingerprint}
            validated.append({
                "alias": alias, "normalized_alias": normalize_label(alias),
                "field": field, "form": form, "target_sheet": target_sheet,
                "target_cell": target_cell, "urdu_alias": str(item.get("urdu_alias") or "").strip(),
                "normalized_urdu_alias": normalize_label(str(item.get("urdu_alias") or "")),
                "enabled": bool(item.get("enabled", True)),
                "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "last_used_at": None, "hit_count": 0,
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
