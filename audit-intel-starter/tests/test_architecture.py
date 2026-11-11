"""Architecture guards (attribute A17, PLAN.md T1.12; CLAUDE.md rules 4, 10).

The engine must be deterministic: no LLM and no network call anywhere in
`src/auditintel/`. This is a static check over every module's imports, so
it holds for code paths no test happens to execute. It is evidence of
*design*; it does not prove the absence of a call smuggled in through
`importlib` or `eval`, and says nothing yet about the later AI layer,
which `docs/audit/limitations.md` lists as not built.
"""

from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "auditintel"

FORBIDDEN_IMPORT_PREFIXES = (
    # LLM / AI SDKs
    "anthropic", "openai", "langchain", "google.generativeai", "cohere", "mistralai",
    # network clients and raw sockets
    "requests", "httpx", "aiohttp", "urllib.request", "urllib3", "http.client", "socket",
    "ftplib", "smtplib",
)

FORBIDDEN_CALL_NAMES = frozenset({"eval", "exec", "__import__"})


def _modules() -> list[Path]:
    return sorted(SRC.rglob("*.py"))


def _imports(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def test_no_llm_or_network_imports_in_engine() -> None:
    offenders = []
    for path in _modules():
        for name in _imports(ast.parse(path.read_text(encoding="utf-8"))):
            if any(name == p or name.startswith(p + ".") for p in FORBIDDEN_IMPORT_PREFIXES):
                offenders.append(f"{path.relative_to(SRC)}: {name}")
    assert not offenders, offenders


def test_no_dynamic_code_execution_in_engine() -> None:
    """Closes the obvious hole in the import scan: eval/exec/__import__
    could load a forbidden module without an import statement."""
    offenders = []
    for path in _modules():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in FORBIDDEN_CALL_NAMES
            ):
                offenders.append(f"{path.relative_to(SRC)}:{node.lineno}: {node.func.id}")
    assert not offenders, offenders


def test_scan_covers_every_package() -> None:
    """Guard the guard: the scan must actually see the engine packages."""
    seen = {p.relative_to(SRC).parts[0] for p in _modules() if len(p.relative_to(SRC).parts) > 1}
    for package in ("connectors", "engine", "evidence", "model", "reperform", "review", "rules"):
        assert package in seen
