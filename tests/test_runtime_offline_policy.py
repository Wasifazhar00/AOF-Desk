"""Static policy test: the installed application must not need network access."""
from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / "src" / "aofdesk"
FORBIDDEN_ROOTS = {
    "requests",
    "urllib",
    "httpx",
    "socket",
    "huggingface_hub",
    "pip",
}


def test_application_runtime_has_no_network_or_package_manager_imports():
    violations = []
    for path in ROOT.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".", 1)[0]
                    if root in FORBIDDEN_ROOTS:
                        violations.append(f"{path.relative_to(ROOT)}:{node.lineno}: import {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                module = (node.module or "").split(".", 1)[0]
                if module in FORBIDDEN_ROOTS:
                    violations.append(f"{path.relative_to(ROOT)}:{node.lineno}: from {node.module}")
            elif isinstance(node, ast.Attribute):
                if (isinstance(node.value, ast.Name)
                        and node.value.id == "torch" and node.attr == "hub"):
                    violations.append(f"{path.relative_to(ROOT)}:{node.lineno}: torch.hub")
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if "pip install" in node.value.casefold():
                    violations.append(f"{path.relative_to(ROOT)}:{node.lineno}: runtime pip install string")
    assert not violations, "Forbidden runtime network/package-manager references:\\n" + "\\n".join(violations)
