from __future__ import annotations

import json
import sys

from .sage_runtime import compute_determinant_signal, compute_permanent_signal


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m gct_multiplicity_lab.backends.sage_runner <determinant|permanent>")

    mode = sys.argv[1]
    payload = json.loads(sys.stdin.read())
    if mode == "determinant":
        result = compute_determinant_signal(payload)
    elif mode == "permanent":
        result = compute_permanent_signal(payload)
    else:
        raise SystemExit(f"Unknown mode: {mode}")

    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
