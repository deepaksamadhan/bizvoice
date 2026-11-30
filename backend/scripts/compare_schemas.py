"""Compare two schema snapshots (structural; ignores row_count)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from scripts.schema_snapshot import normalize_for_compare  # noqa: E402


def main(path_a: str, path_b: str) -> int:
    a = normalize_for_compare(json.loads(Path(path_a).read_text()))
    b = normalize_for_compare(json.loads(Path(path_b).read_text()))
    mismatches: list[str] = []

    if a["extensions"] != b["extensions"]:
        mismatches.append(f"extensions: {a['extensions']} != {b['extensions']}")

    tables_a = set(a["tables"])
    tables_b = set(b["tables"])
    if tables_a != tables_b:
        mismatches.append(f"tables: only_a={tables_a - tables_b} only_b={tables_b - tables_a}")

    for t in sorted(tables_a & tables_b):
        ta, tb = a["tables"][t], b["tables"][t]
        for key in (
            "columns",
            "primary_key",
            "foreign_keys",
            "unique_constraints",
            "check_constraints",
            "indexes",
        ):
            if ta[key] != tb[key]:
                mismatches.append(f"{t}.{key} differs")
                mismatches.append(f"  A={json.dumps(ta[key], default=str)[:500]}")
                mismatches.append(f"  B={json.dumps(tb[key], default=str)[:500]}")

    if mismatches:
        print("SCHEMA MISMATCH:")
        for m in mismatches:
            print(m)
        return 1

    print("SCHEMA MATCH OK")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: compare_schemas.py live.json other.json", file=sys.stderr)
        raise SystemExit(2)
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
