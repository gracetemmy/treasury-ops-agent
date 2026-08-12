"""
Splice the generated LIVE array into clockwork-site/dashboard.js.

Hand-copying that array is how the dashboard drifted from the audit log the
first time, and hand-copying it a second time reintroduced a paraphrased
`raw` string. So it is copied by machine now:

    python sync_dashboard.py        # rewrite the array in place
    python sync_dashboard.py --check   # exit 1 if the site is stale

Only the array is touched. The explanatory comment above it is hand-written
and deliberately preserved.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).parent
DASHBOARD = BASE.parent / "clockwork-site" / "dashboard.js"
PATTERN = re.compile(r"( {2}var LIVE = )\[.*?\n {2}\];", re.DOTALL)


def generated_array() -> str:
    """Run export_live.py and keep just the `var LIVE = [...]` statement.

    export_live.py exits 2 when it could not reach the RPC. That is not the
    same as the site being stale, and reporting it as staleness would send
    someone hunting for a data bug during a network outage - so it is passed
    through verbatim with its own exit code.
    """
    proc = subprocess.run(
        [sys.executable, str(BASE / "export_live.py")],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr)
        sys.exit(f"cannot verify: export_live.py exited {proc.returncode}")

    match = PATTERN.search(proc.stdout)
    if not match:
        sys.exit("export_live.py produced no LIVE array")
    return match.group(0)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="verify only; do not write")
    args = ap.parse_args()

    source = DASHBOARD.read_text(encoding="utf-8")
    if not PATTERN.search(source):
        sys.exit(f"no LIVE array found in {DASHBOARD.name}")

    updated = PATTERN.sub(lambda _: generated_array(), source, count=1)

    if updated == source:
        print("dashboard.js LIVE array matches the audit log")
        return 0

    if args.check:
        print("STALE: dashboard.js does not match the audit log")
        print("       run: python sync_dashboard.py")
        return 1

    DASHBOARD.write_text(updated, encoding="utf-8", newline="\n")
    print(f"updated {DASHBOARD.name} from the audit log")
    return 0


if __name__ == "__main__":
    sys.exit(main())
