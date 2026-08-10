"""
Direct execution test - the real thing, no LLM in the loop.

Calls the same execute_payment tool the agent crew uses, so this exercises
the real code path (KeeperHub execute_transfer -> poll -> audit log) while
isolating it from LLM non-determinism. Run this BEFORE trusting the full
crew, and before a live pitch.

⚠️ THIS MOVES REAL (testnet) FUNDS. Run preflight.py first.

Usage:
  python test_execute.py                    # smallest payment (vendor-infra)
  python test_execute.py payroll-core-team  # a specific payment
"""
import json
import sys
from pathlib import Path

import yaml
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

from tools.keeperhub_tools import execute_payment  # noqa: E402
from audit import audit_log  # noqa: E402

CONFIG_PATH = Path(__file__).parent / "config" / "payment_schedule.yaml"
EXPLORER = "https://sepolia.basescan.org/tx/"


def main() -> int:
    payment_id = sys.argv[1] if len(sys.argv) > 1 else "vendor-infra"

    payments = yaml.safe_load(CONFIG_PATH.read_text())["payments"]
    payment = next((p for p in payments if p["id"] == payment_id), None)
    if payment is None:
        print(f"No payment with id '{payment_id}'")
        return 1

    print("=" * 62)
    print(" DIRECT EXECUTION TEST - THIS MOVES REAL TESTNET FUNDS")
    print("=" * 62)
    print(f"  Payment  : {payment['id']} ({payment['type']})")
    print(f"  Recipient: {payment['recipient']}")
    print(f"  Amount   : {payment['amount']} ETH")
    print(f"  Token    : {payment.get('token_address') or 'native'}")
    print("\nSubmitting through KeeperHub...\n")

    raw = execute_payment.run(
        payment_id=payment["id"],
        recipient=payment["recipient"],
        token_address=payment.get("token_address") or "",
        amount=str(payment["amount"]),
    )

    entry = json.loads(raw) if isinstance(raw, str) else raw

    print("--- Audit entry written ---")
    print(json.dumps(entry, indent=2))

    outcome = str(entry.get("outcome", ""))
    tx = entry.get("submitted_tx")

    print("\n" + "=" * 62)
    if tx and str(tx).startswith("0x") and len(str(tx)) == 66:
        print(f" TX HASH: {tx}")
        print(f" EXPLORER: {EXPLORER}{tx}")
    elif tx:
        print(f" Returned reference (not a tx hash yet): {tx}")

    print(f" OUTCOME: {outcome}")
    print(f" AUDIT CHAIN VALID: {audit_log.verify_chain()}")

    if outcome.startswith("execution_failed") or "fail" in outcome.lower():
        print("\n FAILED - see the raw_result in the audit entry above.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
