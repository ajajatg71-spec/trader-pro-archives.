"""Update the B2-D mount assertion for the B2-F opt-in runtime gate."""
from __future__ import annotations

import ast
import sys
from pathlib import Path

if len(sys.argv) != 2:
    raise SystemExit("usage: fix_r120_b2d_mount_test.py TEST_PATH")

path = Path(sys.argv[1])
source = path.read_text(encoding="utf-8")
tree = ast.parse(source)
target = next(
    (
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "test_customer_api_router_is_not_mounted_by_production_composition"
    ),
    None,
)
if target is None:
    raise SystemExit("Expected B2-D route-mount assertion was not found")

first_line = min([target.lineno, *(item.lineno for item in target.decorator_list)])
lines = source.splitlines()
replacement = [
    "def test_customer_api_router_is_opt_in_and_uses_separate_runtime_factories():",
    "    from pathlib import Path",
    "    app_source = (Path(__file__).resolve().parents[1] / 'app.py').read_text(encoding='utf-8')",
    "    assert 'CUSTOMER_API_SETTINGS = get_customer_api_deployment_settings(os.environ)' in app_source",
    "    assert 'CUSTOMER_API_ENABLED = CUSTOMER_API_SETTINGS is not None' in app_source",
    "    assert 'CUSTOMER_DATABASE_URL = CUSTOMER_API_SETTINGS.database_url' in app_source",
    "    assert 'CUSTOMER_ORIGIN = CUSTOMER_API_SETTINGS.customer_origin' in app_source",
    "    assert 'session_factory=CUSTOMER_DATA_SESSION_FACTORY' in app_source",
    "    assert 'auth_session_factory=DB_SESSION_FACTORY' in app_source",
    "    assert 'reserve_api_attempt=DB_ORDER_REPOSITORY.reserve_user_auth_attempt' in app_source",
]
lines[first_line - 1 : target.end_lineno] = replacement
path.write_text("\n".join(lines) + "\n", encoding="utf-8")
