#!/usr/bin/env python3
"""Static, non-importing inventory for Trader Pro R120-A.

No application imports, database connections, environment reads, or secret output.
Heuristic findings are review leads, never authorization proof.
"""
from __future__ import annotations

import ast
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else Path("r120-inventory.json")
HTTP_METHODS = {"get", "post", "put", "patch", "delete", "options", "head", "websocket"}
AUTH_TOKENS = ("current_user", "get_current_user", "require_user", "authenticated",
               "login_required", "auth", "session", "operator", "Depends")
OWNER_TOKENS = ("owner_user_id", "user_id", "tenant_id", "created_by", "account_id")
SINK_TOKENS = ("upload", "download", "export", "file", "storage", "cache", "redis",
               "background", "task", "queue", "websocket", "send_", "email", "smtp",
               "broker", "alpaca", "httpx", "requests.", "urlopen")
EXCLUDED_PARTS = {".venv", "venv", "__pycache__", "node_modules", ".git", ".pytest_cache"}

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

def is_test_path(rel: str) -> bool:
    parts = Path(rel).parts
    return any(p in {"tests", "test", "fixtures"} for p in parts) or Path(rel).name.startswith("test_")

def iter_source_files():
    for path in sorted(ROOT.rglob("*.py")):
        if not any(part in EXCLUDED_PARTS for part in path.relative_to(ROOT).parts):
            yield path

files, routes, models, sinks, router_mounts, parse_errors = [], [], [], [], [], []
for path in iter_source_files():
    rel = path.relative_to(ROOT).as_posix()
    production = not is_test_path(rel)
    try:
        raw = path.read_text(encoding="utf-8")
        tree = ast.parse(raw, filename=rel)
    except (UnicodeDecodeError, SyntaxError) as exc:
        parse_errors.append({"file": rel, "error": type(exc).__name__})
        continue
    files.append({"path": rel, "sha256_source_bytes": hashlib.sha256(path.read_bytes()).hexdigest()})
    lines = raw.splitlines()

    for node in ast.walk(tree):
        if production and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in node.decorator_list:
                name = dotted(dec)
                tail = name.rsplit(".", 1)[-1].lower()
                if tail not in HTTP_METHODS and tail != "api_route":
                    continue
                args = dec.args if isinstance(dec, ast.Call) else []
                route_path = literal(args[0]) if args else None
                method_values = [tail.upper()] if tail != "api_route" else []
                if tail == "api_route" and isinstance(dec, ast.Call):
                    for kw in dec.keywords:
                        if kw.arg == "methods":
                            val = literal(kw.value)
                            if isinstance(val, (list, tuple, set)):
                                method_values = sorted(str(x).upper() for x in val)
                fn_text = ast.get_source_segment(raw, node) or ""
                decorator_text = ast.get_source_segment(raw, dec) or ""
                context = decorator_text + "\n" + fn_text
                routes.append({
                    "file": rel, "line": node.lineno, "function": node.name,
                    "methods": method_values or ["DYNAMIC_OR_UNKNOWN"],
                    "path_literal": route_path, "decorator": name,
                    "auth_markers": [x for x in AUTH_TOKENS if x.lower() in context.lower()],
                    "ownership_markers": [x for x in OWNER_TOKENS if x.lower() in context.lower()],
                    "review_status": "MANUAL_REVIEW_REQUIRED",
                })

        if production and isinstance(node, ast.Call):
            fn = dotted(node.func)
            if fn.endswith("include_router") or fn.endswith("add_api_route"):
                router_mounts.append({
                    "file": rel, "line": node.lineno, "call": fn,
                    "router_or_endpoint": dotted(node.args[0]) if node.args else None,
                    "prefix": next((literal(k.value) for k in node.keywords if k.arg == "prefix"), None),
                    "path": next((literal(k.value) for k in node.keywords if k.arg == "path"), None),
                    "review_status": "MANUAL_REVIEW_REQUIRED",
                })

        if production and isinstance(node, ast.ClassDef):
            bases = [dotted(x) for x in node.bases]
            class_body = ast.get_source_segment(raw, node) or ""
            table_name = None
            foreign_keys = []
            relationships = []
            has_mapped_column = False
            for child in node.body:
                if isinstance(child, (ast.Assign, ast.AnnAssign)):
                    targets = child.targets if isinstance(child, ast.Assign) else [child.target]
                    value = child.value
                    for target in targets:
                        if isinstance(target, ast.Name) and target.id == "__tablename__":
                            table_name = literal(value)
                    if isinstance(value, ast.Call):
                        if dotted(value.func).endswith("mapped_column"):
                            has_mapped_column = True
                        for sub in ast.walk(value):
                            if isinstance(sub, ast.Call) and dotted(sub.func).endswith("ForeignKey") and sub.args:
                                fk = literal(sub.args[0])
                                if fk is not None:
                                    foreign_keys.append(str(fk))
                            if isinstance(sub, ast.Call) and dotted(sub.func).endswith("relationship"):
                                target = child.targets[0] if isinstance(child, ast.Assign) else child.target
                                relationships.append(getattr(target, "id", "unknown"))
            sqlalchemy_like = bool(table_name or has_mapped_column or "DeclarativeBase" in bases)
            if sqlalchemy_like:
                models.append({
                    "file": rel, "line": node.lineno, "class": node.name,
                    "bases": bases, "table_name": table_name,
                    "foreign_keys": sorted(set(foreign_keys)),
                    "relationships": sorted(set(relationships)),
                    "ownership_markers": [x for x in OWNER_TOKENS if x in class_body],
                    "review_status": "MANUAL_REVIEW_REQUIRED",
                })

        if production and isinstance(node, (ast.Call, ast.Attribute)):
            symbol = dotted(node)
            if any(token in symbol.lower() for token in SINK_TOKENS):
                sinks.append({"file": rel, "line": getattr(node, "lineno", 0), "symbol": symbol[:180]})

routes.sort(key=lambda x: (x["file"], x["line"], x["methods"]))
models.sort(key=lambda x: (x["file"], x["line"]))
router_mounts.sort(key=lambda x: (x["file"], x["line"]))
sinks = sorted({(x["file"], x["line"], x["symbol"]) for x in sinks})
sinks = [{"file": f, "line": n, "symbol": s} for f, n, s in sinks]

payload = {
    "schema": "trader-pro-r120-static-inventory-v2",
    "source_file_count": len(files),
    "production_route_count": len(routes),
    "sqlalchemy_model_candidate_count": len(models),
    "router_mount_count": len(router_mounts),
    "production_external_sink_candidate_count": len(sinks),
    "parse_error_count": len(parse_errors),
    "warning": "Static AST inventory only. Review dependency graphs, router prefixes, dynamic routes and data flows manually; missing markers do not prove safety.",
    "files": files, "parse_errors": parse_errors, "routes": routes,
    "models": models, "router_mounts": router_mounts, "external_sink_candidates": sinks,
}
OUT.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({k: payload[k] for k in (
    "schema", "source_file_count", "production_route_count",
    "sqlalchemy_model_candidate_count", "router_mount_count",
    "production_external_sink_candidate_count", "parse_error_count")}, sort_keys=True))
print(f"Inventory written: {OUT}")
