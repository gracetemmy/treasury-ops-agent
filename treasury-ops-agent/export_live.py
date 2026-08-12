"""
Generate the dashboard's LIVE array from the audit log. Read-only.

The site used to carry a hand-typed copy of these rows, which is how the
numbers drifted out of sync with reality in the first place. This derives
every field from the audit log and confirms each hash against a public RPC,
so the dashboard cannot claim a transaction the chain doesn't have.

    python export_live.py > ../clockwork-site/live-data.js

Fields deliberately left null when unknown:
  gas    - relayer-sponsored, never returned inline. null renders as an
           em dash. Absent is not zero.
  block  - only set when the RPC actually returns a receipt.

"the node says no such transaction" and "we could not reach the node" are
different answers and are NOT collapsed together. Treating a timeout as
"unconfirmed" silently rewrote a settled transfer to amount 0 and made
sync_dashboard.py --check fail on network weather rather than on staleness.
A lookup that cannot be completed aborts the whole export instead.
"""
import json
import sys
import time
from pathlib import Path

import requests
import yaml
from dotenv import load_dotenv

BASE = Path(__file__).parent
load_dotenv(BASE / ".env")

RPC = "https://sepolia.base.org"
LOG = BASE / "audit" / "audit_log.jsonl"
SCHEDULE = BASE / "config" / "payment_schedule.yaml"

CATEGORY = {"payroll": "payroll", "grant": "grants", "vendor": "vendor"}


def rpc_receipt(tx_hash: str, attempts: int = 3) -> tuple[dict | None, bool]:
    """Fetch a receipt.

    Returns (receipt, lookup_ok). lookup_ok is False only when the question
    could not be answered - unreachable node, HTTP error, unparseable body,
    or a JSON-RPC error object. A successful call that returns null means the
    chain genuinely has no receipt, which is an answer, not a failure.
    """
    for attempt in range(attempts):
        try:
            r = requests.post(RPC, json={
                "jsonrpc": "2.0", "id": 1,
                "method": "eth_getTransactionReceipt",
                "params": [tx_hash],
            }, timeout=15)
            r.raise_for_status()
            body = r.json()
            if "error" in body:
                raise RuntimeError(body["error"])
            return body.get("result"), True
        except Exception:  # noqa: BLE001 - never fabricate a block from a failure
            if attempt == attempts - 1:
                return None, False
            time.sleep(1.5 * (attempt + 1))
    return None, False


def main() -> int:
    payments = {p["id"]: p for p in yaml.safe_load(SCHEDULE.read_text())["payments"]}
    rows = [json.loads(line) for line in LOG.read_text().splitlines() if line.strip()]

    out = []
    unresolved: list[str] = []
    for entry in rows:
        trigger = entry.get("trigger", "")
        pid = trigger.split(":", 1)[1] if ":" in trigger else trigger
        payment = payments.get(pid, {})
        outcome = str(entry.get("outcome", ""))
        tx = entry.get("submitted_tx")

        # A settled transaction whose entry was misfiled as a failure still
        # has its hash inside the recorded error payload. Surface it rather
        # than pretending the transfer never happened - but keep the outcome
        # exactly as recorded, because the log is hash-chained and must not
        # be rewritten to look tidier than it was.
        recovered = None
        if not tx and "transactionHash" in outcome:
            start = outcome.find('"transactionHash"')
            fragment = outcome[start:start + 120]
            for piece in fragment.replace('"', " ").split():
                if piece.startswith("0x") and len(piece) == 66:
                    recovered = piece
                    break

        candidate = tx or recovered
        block = None
        confirmed = False
        if candidate:
            receipt, lookup_ok = rpc_receipt(candidate)
            if not lookup_ok:
                unresolved.append(candidate)
            elif receipt:
                block = int(receipt["blockNumber"], 16)
                confirmed = receipt.get("status") == "0x1"

        short = outcome.split(":")[0].strip()
        display = "aborted" if short.startswith("aborted") else short

        note = ""
        if recovered:
            note = "settled onchain but recorded as failed - 409 substring bug, log left unedited"
        elif display == "aborted":
            note = "simulation failed - never broadcast"
        elif display == "unknown":
            note = "no status field in the parsed response"
        elif confirmed:
            note = "relayer-sponsored - gas not returned inline"

        out.append({
            "ts": entry.get("timestamp", "")[:19],
            "trigger": pid,
            "cat": CATEGORY.get(payment.get("type", ""), "vendor"),
            "outcome": display,
            "raw": outcome[:80] if outcome != display else None,
            "amount": float(payment.get("amount", 0)) if confirmed else 0,
            "tx": candidate,
            "gas": entry.get("gas_used"),
            "block": block,
            "confirmed": confirmed,
            "note": note,
        })

    # Emitting a partial array would quietly downgrade settled transfers to
    # amount 0 and report a smaller total than the treasury actually paid.
    # Refuse to produce anything instead, so the caller fails loudly.
    if unresolved:
        print(
            f"ERROR: {len(unresolved)} receipt lookup(s) could not be completed "
            f"against {RPC}.\n"
            "       This is a connectivity failure, not evidence the transfers "
            "are unconfirmed.\n"
            "       Nothing written - re-run when the RPC is reachable.",
            file=sys.stderr,
        )
        for h in unresolved:
            print(f"       unresolved: {h}", file=sys.stderr)
        return 2

    settled = sum(1 for r in out if r["confirmed"])
    print("  /* GENERATED by export_live.py - do not hand-edit.")
    print(f"     {len(out)} audit entries, {settled} confirmed onchain via {RPC} */")
    print("  var LIVE = [")
    for r in out:
        print("    " + json.dumps(r) + ",")
    print("  ];")

    print(f"\n// entries={len(out)} confirmed={settled}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
