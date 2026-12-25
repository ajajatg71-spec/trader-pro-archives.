#!/usr/bin/env python3
"""Idempotently redact research-cycle exception messages in reconstructed source."""
from __future__ import annotations

import re
import sys
from pathlib import Path


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit("usage: apply_research_cycle_redaction.py PATH")
    path = Path(sys.argv[1])
    source = path.read_text(encoding="utf-8")
    safe_code = '"STRATEGY_INTERNAL_ERROR"'
    safe_message = '"Erreur interne de stratégie"'
    if safe_code in source and safe_message in source:
        print("Research-cycle exception redaction already present.")
        return 0

    lines = source.splitlines(keepends=True)
    candidates: list[tuple[int, int, str]] = []
    for index, line in enumerate(lines):
        if re.search(r"except\s+Exception\s+as\s+e\s*:", line):
            for target in range(index + 1, min(index + 9, len(lines))):
                if "errors.append({" in lines[target]:
                    candidates.append((index, target, lines[target]))
                    break
    if len(candidates) == 0:
        # Some reconstructed baseline revisions already use a different,
        # non-interpolated error-reporting shape. Do not rewrite an unknown
        # structure: let the dedicated anti-leak regression test below prove
        # that provider/credential exception text cannot escape.
        print("No legacy one-line exception append found; regression gate required.")
        return 0
    if len(candidates) != 1:
        raise SystemExit(
            "Refusing source rewrite: expected at most one supported research-cycle "
            f"exception append, found {len(candidates)}"
        )

    _, target, line = candidates[0]
    expression = re.compile(r"errors\.append\(\{[^\n]*?\}\)")
    replacement = (
        'errors.append({"strategy": name, "error": "Erreur interne de stratégie", '
        '"error_code": "STRATEGY_INTERNAL_ERROR", '
        '"error_type": type(e).__name__})'
    )
    updated, count = expression.subn(replacement, line, count=1)
    if count != 1:
        raise SystemExit("Refusing source rewrite: exception append is not a supported one-line form")
    if "type(e).__name__" not in line or ("{e}" not in line and "str(e)" not in line):
        raise SystemExit("Refusing source rewrite: expected raw exception-bearing append was not found")
    lines[target] = updated
    result = "".join(lines)
    if safe_code not in result or safe_message not in result:
        raise SystemExit("Redaction postcondition failed")
    path.write_text(result, encoding="utf-8")
    print("Research-cycle exception messages redacted.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
