# SPDX-License-Identifier: Apache-2.0
"""Materialize the Hermes managed-scope .env from Secret-backed env vars."""
import json
import os
from pathlib import Path


def main() -> int:
    raw_dir = os.environ.get("HERMES_MANAGED_DIR", "").strip()
    if not raw_dir:
        raise SystemExit("HERMES_MANAGED_DIR is required")
    keys = [
        key.strip()
        for key in os.environ.get("HERMES_MANAGED_KEYS", "").split(",")
        if key.strip()
    ]
    if not keys:
        raise SystemExit("HERMES_MANAGED_KEYS is required")
    target = Path(raw_dir)
    target.mkdir(parents=True, exist_ok=True)
    lines = []
    for key in keys:
        value = os.environ.get(key, "")
        if not value:
            raise SystemExit(f"managed scope secret key {key} is missing or empty")
        if "\n" in value or "\r" in value:
            raise SystemExit(f"managed scope value for {key} contains a newline")
        lines.append(f"{key}={json.dumps(value)}\n")
    temporary = target / ".env.tmp"
    temporary.write_text("".join(lines), encoding="utf-8")
    temporary.chmod(0o600)
    temporary.replace(target / ".env")
    print(f"Wrote managed scope .env with {len(keys)} key(s) to {target / '.env'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
