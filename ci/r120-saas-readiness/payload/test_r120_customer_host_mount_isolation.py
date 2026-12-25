"""Regression tests for the real customer-host mounts in app.py."""
from __future__ import annotations

import ast
from pathlib import Path


def _app_ast() -> ast.Module:
    root = Path(__file__).resolve().parents[1]
    return ast.parse((root / "app.py").read_text(encoding="utf-8"))


def test_customer_auth_router_mount_requires_isolated_host():
    tree = _app_ast()
    parents = {
        child: node
        for node in ast.walk(tree)
        for child in ast.iter_child_nodes(node)
    }
    mounts = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "create_customer_auth_router"
    ]
    assert len(mounts) == 1, "Expected exactly one customer-auth router mount"
    guard = parents[mounts[0]]
    while guard is not None and not isinstance(guard, ast.If):
        guard = parents.get(guard)
    assert guard is not None, "Customer-auth mount must be conditional"
    expected = ast.parse(
        "DB_SESSION_FACTORY is not None and customer_host_auth_enabled(os.environ)",
        mode="eval",
    ).body
    assert ast.dump(guard.test) == ast.dump(expected)


def test_customer_lifecycle_refuses_shared_host_before_router_mount():
    tree = _app_ast()
    expected = ast.parse(
        'CUSTOMER_LIFECYCLE_ENABLED and os.getenv("TRADER_CUSTOMER_HOST_MODE", "").strip().lower() != "isolated"',
        mode="eval",
    ).body
    guards = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.If) and ast.dump(node.test) == ast.dump(expected)
    ]
    assert len(guards) == 1, "Lifecycle activation must have one explicit isolated-host guard"
    assert any(
        isinstance(node, ast.Raise)
        and isinstance(node.exc, ast.Call)
        and isinstance(node.exc.func, ast.Name)
        and node.exc.func.id == "RuntimeError"
        for node in guards[0].body
    ), "Shared-host lifecycle activation must fail closed"
