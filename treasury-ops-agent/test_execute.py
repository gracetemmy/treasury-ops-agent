"""
Direct execution test - the real thing, no LLM in the loop.

Calls the same execute_payment tool the agent crew uses, so this exercises
the real code path (KeeperHub execute_transfer -> poll -> audit log) while
isolating it from LLM non-determinism. Run this BEFORE trusting the full
crew, and before a live pitch.

THIS MOVES REAL (testnet) FUNDS. Run preflight.py first.

Usage:
  python test_execute.py                       # smallest payment (vendor-infra)
  python test_execute.py payroll-core-team     # a specific payment
  python test_execute.py vendor-infra 3        # that payment, 3 occurrences

The repeat count exists because the idempotency key is derived per
OCCURRENCE (payment_id:YYYY-MM:runN, N = prior entries for that id in the
audit log). Each pass through the loop therefore mints a genuinely new key
and broadcasts a real transaction, rather than colliding with the previous
one and being handed back a cached result. That distinction is the whole
point: a repeat that silently returned the SAME tx hash would inflate the
transaction count with duplicates, which is exactly the sort of fake
evidence this project's audit trail exists to rule out.
"""
import json
import sys
import time
from pathlib import Path

import yaml
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

from tools.keeperhub_tools import execute_payment  # noqa: E402
from audit import audit_log  # noqa: E402

CONFIG_PATH = Path(__file__).parent / "config" / "payment_schedule.yaml"
EXPLORER = "https://sepolia.basescan.org/tx/"

# Between occurrences: nonce ordering upstream is happier with a short gap,
# and it keeps timestamps distinguishable in the audit trail.
GAP_SECONDS = 4


def run_once(payment: dict) -> tuple[str, str | None]:
    """Execute one occurrence. Returns (outcome, tx_hash)."""
    raw = execute_payment.run(
        payment_id=payment["id"],
        recipient=payment["recipient"],
        token_address=payment.get("token_address") or "",
        amount=str(payment["amount"]),
    )
    entry = json.loads(raw) if isinstance(raw, str) else raw

    outcome = str(entry.get("outcome", ""))
    tx = entry.get("submitted_tx")

    if tx and str(tx).startswith("0x") and len(str(tx)) == 66:
        print(f"    tx       : {tx}")
        print(f"    explorer : {EXPLORER}{tx}")
    elif tx:
        print(f"    reference (not a tx hash): {tx}")
    else:
        print("    no tx hash returned")
    print(f"    outcome  : {outcome}")

    return outcome, tx


def main() -> int:
    payment_id = sys.argv[1] if len(sys.argv) > 1 else "vendor-infra"
    try:
        repeats = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    except ValueError:
        print("repeat count must be an integer")
        return 1
    if repeats < 1:
        print("repeat count must be >= 1")
        return 1

    payments = yaml.safe_load(CONFIG_PATH.read_text())["payments"]
    payment = next((p for p in payments if p["id"] == payment_id), None)
    if payment is None:
        print(f"No payment with id '{payment_id}'")
        return 1

    total = float(payment["amount"]) * repeats

    print("=" * 62)
    print(" DIRECT EXECUTION TEST - THIS MOVES REAL TESTNET FUNDS")
    print("=" * 62)
    print(f"  Payment    : {payment['id']} ({payment['type']})")
    print(f"  Recipient  : {payment['recipient']}")
    print(f"  Amount     : {payment['amount']} ETH x {repeats} = {total:.4f} ETH")
    print(f"  Token      : {payment.get('token_address') or 'native'}")
    print("\nSubmitting through KeeperHub...\n")

    sent, failed = [], 0

    for i in range(1, repeats + 1):
        print(f"  [{i}/{repeats}] {payment['id']}")
        try:
            outcome, tx = run_once(payment)
        except Exception as e:  # noqa: BLE001 - report, don't abort the batch
            print(f"    ERROR: {type(e).__name__}: {e}")
            failed += 1
        else:
            if outcome.startswith("execution_failed") or "fail" in outcome.lower():
                failed += 1
            elif tx and str(tx).startswith("0x") and len(str(tx)) == 66:
                sent.append(tx)
        print()
        if i < repeats:
            time.sleep(GAP_SECONDS)

    unique = set(sent)
    print("=" * 62)
    print(f" broadcast   : {len(sent)}")
    print(f" unique tx   : {len(unique)}")
    print(f" failed      : {failed}")
    print(f" chain valid : {audit_log.verify_chain()}")

    # If these disagree, the occurrence counter is not doing its job and the
    # server handed back a cached result. Say so loudly rather than counting
    # the same transaction twice.
    if len(unique) != len(sent):
        print("\n WARNING: duplicate tx hashes returned - idempotency keys")
        print(" collided, so these are NOT distinct transactions.")
        return 1

    return 1 if failed and not sent else 0


if __name__ == "__main__":
    sys.exit(main())
