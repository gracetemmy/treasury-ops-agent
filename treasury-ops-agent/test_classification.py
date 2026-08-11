"""
Regression tests for failure classification. Read-only - spends nothing,
makes no network calls.

These exist because of a real bug that cost a real transaction:

    _PERMANENT_ERROR_MARKERS contained the bare string "409", matched as a
    substring against the entire response body. Transaction
    0xbe21acb9852c2e1ed07119dd4090aecf6d1f407f28482734bbb9e7fd9f546f01
    settled successfully on Base Sepolia, but its hash contains "4090",
    so the response was classified as a permanent error and recorded as
    execution_failed with submitted_tx=None. The money moved; the audit
    trail said it didn't.

A 1-in-N chance that any given payroll run is misfiled is not acceptable
in a system whose entire pitch is a trustworthy audit trail, so these
cases are pinned.

    python test_classification.py
"""
import json
import sys

import keeperhub_mcp as kh

# The exact payload that triggered the bug.
THE_REGRESSION = json.dumps({
    "executionId": "zdklo84pnd0txmirfey4b",
    "status": "completed",
    "transactionHash": "0xbe21acb9852c2e1ed07119dd4090aecf6d1f407f28482734bbb9e7fd9f546f01",
    "transactionLink": "https://sepolia.basescan.org/tx/0xbe21acb9852c2e1ed07119dd4090aecf6d1f407f28482734bbb9e7fd9f546f01",
})

# (description, response body, expected _is_permanent result)
CASES = [
    # --- must NOT be treated as failures ---
    ("THE REGRESSION: settled tx whose hash contains 409", THE_REGRESSION, False),
    ("hash containing 409 with no status field",
     json.dumps({"transactionHash": "0xaa4090bb"}), False),
    ("status success", json.dumps({"status": "success"}), False),
    ("status simulated", json.dumps({"status": "simulated"}), False),
    ("hash containing 'notfound'-ish hex is still fine",
     json.dumps({"status": "completed", "transactionHash": "0xdeadbeef"}), False),

    # --- must still be caught ---
    ("real 409 conflict", "HTTP 409 Conflict: idempotency key already used", True),
    ("status 409 phrasing", "request failed with status 409", True),
    ("validation error", "MCP error -32602: validation error", True),
    ("invalid arguments", "Error: invalid arguments for tool", True),
    ("unauthorized", "401 unauthorized - bad api key", True),
    ("insufficient funds", "execution reverted: insufficient funds", True),
    ("would revert", "simulation reports the tx would revert", True),
    ("failed status is not a success status",
     json.dumps({"status": "failed", "error": "not found"}), True),
]


def main() -> int:
    failures = 0
    for description, body, expected in CASES:
        actual = kh._is_permanent(body)
        ok = actual == expected
        if not ok:
            failures += 1
        print(f"  {'PASS' if ok else 'FAIL'}  {description}")
        if not ok:
            print(f"        expected permanent={expected}, got {actual}")

    print()
    print(f"  {len(CASES) - failures}/{len(CASES)} passed")

    if failures:
        print("\n  Classification is wrong. Do not run payments until this is fixed:")
        print("  a misclassified success writes an audit entry with no tx hash.")
        return 1

    print("  Settled transactions cannot be misfiled as permanent errors.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
