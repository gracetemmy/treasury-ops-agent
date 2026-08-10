"""
Post-execution verification. Read-only.

Prints the audit trail, re-verifies the hash chain, and independently
confirms every recorded transaction against a public RPC - deliberately
NOT via KeeperHub, so the check doesn't depend on the same system that
produced the record.

Usage:
  python verify.py
"""
import json
import urllib.request
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

from audit import audit_log  # noqa: E402

RPC = "https://sepolia.base.org"
EXPLORER = "https://sepolia.basescan.org/tx/"
HEADERS = {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0 (verify)"}

TREASURY = "0x55ecA5fb6EE191Df88f44b33261C0d5405392234"
RECIPIENT = "0x5cb5004D84FD4dB57b00105C60235d0f52591cD5"


def rpc(method: str, params: list):
    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    req = urllib.request.Request(RPC, data=payload.encode(), headers=HEADERS)
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read()).get("result")


def balance(address: str) -> float:
    return int(rpc("eth_getBalance", [address, "latest"]), 16) / 10**18


def main() -> int:
    entries = audit_log.read_all()
    chain_ok = audit_log.verify_chain()

    print("=" * 70)
    print(f" AUDIT TRAIL - {len(entries)} entries | hash chain valid: {chain_ok}")
    print("=" * 70)

    confirmed = 0
    for e in entries:
        tx = e.get("submitted_tx")
        label = e["trigger"].replace("scheduled_payment:", "")
        print(f"\n  {label:<20} {e['outcome']}")
        if e.get("gas_used"):
            print(f"  {'':<20} gas used: {e['gas_used']}")

        if not tx or not str(tx).startswith("0x") or len(str(tx)) != 66:
            continue

        receipt = rpc("eth_getTransactionReceipt", [tx])
        if receipt is None:
            print(f"  {'':<20} [!] NOT FOUND onchain: {tx}")
            continue

        ok = receipt.get("status") == "0x1"
        confirmed += ok
        # ASCII only: Windows consoles default to cp1252 when output is
        # piped, and emoji raise UnicodeEncodeError there.
        print(f"  {'':<20} {'[CONFIRMED]' if ok else '[REVERTED]'} "
              f"block {int(receipt['blockNumber'], 16)}")
        print(f"  {'':<20} {EXPLORER}{tx}")

    print("\n" + "=" * 70)
    print(" ONCHAIN BALANCES (independent of KeeperHub)")
    print(f"   Treasury  {TREASURY}: {balance(TREASURY):.6f} ETH")
    print(f"   Recipient {RECIPIENT}: {balance(RECIPIENT):.6f} ETH")
    print("=" * 70)
    print(f" {confirmed} transaction(s) confirmed successful onchain.")
    print(f" Audit chain tamper-evident check: {'PASS' if chain_ok else 'FAIL'}")
    return 0 if chain_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
