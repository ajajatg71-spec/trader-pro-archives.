#!/usr/bin/env python3
"""Static, non-importing inventory for Trader Pro R120-A.

This script deliberately does not import application modules, connect to databases,
read environment values, or print secrets. It reports source locations for manual
authorization/ownership review; heuristic labels are never treated as proof.
"""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else Path("r120-inventory.json")
HTTP_METHODS = {"get", "post", "put", "patch", "delete", "options", "head", "websocket"}
SINK_TOKENS = (
    "upload", "download", "export", "file", "storage", "cache", "redis",
    "background", "task", "queue", "websocket", "send_", "email", "smtp",
    "broker", "alpaca", "httpx", "requests.", "urlopen",
)
AUTH_TOKENS = (
    "current_user", "get_current_user", "require_user", "authenticated",
    "login_required", "auth", "session", "operator", "Depends",
)
OWNER_TOKENS = ("owner_user_id", "user_id", "tenant_id", "created_by", "account_id")

def dotted(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = dotted(node.value)
        return f"{base}.{node.attr}" if base else node.attr
    if isinstance(node, ast.Call):
        return dotted(node.func)
    return ""

def literal(node: ast.AST | None):
    if node is None:
        return None
    try:
        return ast.literal_eval(node)
    except Exception:
        return None

def source_files():
    for p in ROOT.rglob("*.py"):
        if any(part in {".venv", "venv", "__pycache__", "node_modules", ".git"} for part in p.parts):
            continue
        yield p

routes, models, sinks, files = [], [], [], []
for path in source_files():
    rel = path.relative_to(ROOT).as_posix()
    try:
        raw = path.read_text(encoding="utf-8")
        tree = ast.parse(raw, filename=rel)
    except (UnicodeDecodeError, SyntaxError) as exc:
        files.append({"path": rel, "parse_error": type(exc).__name__})
        continue
    files.append({"path": rel, "sha256_source_bytes": __import__("hashlib").sha256(path.read_bytes()).hexdigest()})
    lines = raw.splitlines()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in node.decorator_list:
                name = dotted(dec)
                tail = name.rsplit(".", 1)[-1].lower()
                if tail in HTTP_METHODS:
                    args = dec.args if isinstance(dec, ast.Call) else []
                    route_path = literal(args[0]) if args else None
                    text = " ".join(lines[max(0, node.lineno-4):min(len(lines), node.end_lineno or node.lineno)])
                    routes.append({
                        "file": rel, "line": node.lineno, "function": node.name,
                        "method": tail.upper(), "path_literal": route_path,
                        "decorator": name,
                        "auth_markers_near_handler": [x for x in AUTH_TOKENS if x.lower() in text.lower()],
                        "ownership_markers_near_handler": [x for x in OWNER_TOKENS if x.lower() in text.lower()],
                        "review_status": "MANUAL_REVIEW_REQUIRED",
                    })
        if isinstance(node, ast.ClassDef):
            bases = [dotted(x) for x in node.bases]
            if any("Base" in b or "Model" in b for b in bases):
                body = ast.get_source_segment(raw, node) or ""
                models.append({
                    "file": rel, "line": node.lineno, "class": node.name,
                    "bases": bases,
                    "table_name": next((literal(k.value) for k in node.keywords if k.arg == "__tablename__"), None),
                    "ownership_markers": [x for x in OWNER_TOKENS if re.search(rf"\b{re.escape(x)}\b", body)],
                    "review_status": "MANUAL_REVIEW_REQUIRED",
                })
        if isinstance(node, (ast.Call, ast.Attribute)):
            value = dotted(node)
            if any(token in value.lower() for token in SINK_TOKENS):
                sinks.append({"file": rel, "line": getattr(node, "lineno", 0), "symbol": value[:180]})

routes.sort(key=lambda x: (x["file"], x["line"], x["method"]))
models.sort(key=lambda x: (x["file"], x["line"]))
sinks = sorted({(x["file"], x["line"], x["symbol"]) for x in sinks})
sinks = [{"file": f, "line": n, "symbol": s} for f, n, s in sinks]
payload = {
    "schema": "trader-pro-r120-static-inventory-v1",
    "source_root": str(ROOT),
    "source_file_count": len(files),
    "parse_error_count": sum("parse_error" in x for x in files),
    "route_count": len(routes),
    "model_candidate_count": len(models),
    "external_sink_candidate_count": len(sinks),
    "warning": "Static inventory only. Markers are heuristic; absence of a marker does not prove a route is public or safe. Review every route and data flow.",
    "files": files, "routes": routes, "model_candidates": models, "external_sink_candidates": sinks,
}
OUT.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({k: payload[k] for k in ("schema", "source_file_count", "parse_error_count", "route_count", "model_candidate_count", "external_sink_candidate_count")}, sort_keys=True))
print(f"Inventory written: {OUT}")
