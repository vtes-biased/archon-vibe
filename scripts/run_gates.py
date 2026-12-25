#!/usr/bin/env python3
"""Run the non-autofix lint gates in one Python process.

Run: mise run gates
"""

import importlib
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

GATES: dict[str, str] = {
    "permission-drift": "check_permission_drift",
    "comment-blocks": "check_comment_blocks",
    "dark-variant": "check_dark_variant",
    "fold-grammar": "check_fold_grammar",
    "locale-parity": "check_locale_parity",
    "public-api-isolation": "check_public_api_isolation",
    "event-run-coverage": "check_event_run_coverage",
    "model-drift": "check_model_drift",
    "migration-pairing": "check_migration_pairing",
    "help-mockups": "check_help_mockups",
    "function-imports": "check_function_imports",
}


def main(argv: list[str] | None = None) -> int:
    selected = argv if argv is not None else sys.argv[1:]
    names = selected or list(GATES)
    unknown = [name for name in names if name not in GATES]
    if unknown:
        print(f"Unknown gate(s): {', '.join(unknown)}", file=sys.stderr)
        return 2

    rc = 0
    for name in names:
        mod = importlib.import_module(GATES[name])
        try:
            gate_rc = mod.main()
        except SystemExit as exc:
            gate_rc = exc.code if isinstance(exc.code, int) else 1
            if isinstance(exc.code, str):
                print(exc.code, file=sys.stderr)
        if gate_rc:
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
