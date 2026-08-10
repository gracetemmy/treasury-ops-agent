"""
Preflight check: can this agent safely execute right now?

Read-only. Spends nothing, moves nothing, needs no LLM. Run this before
any real disbursement (and before a live pitch) to confirm:

  1. Required environment variables are present
  2. The treasury wallet actually holds gas on the target chain
  3. The payment schedule has real recipients, not placeholders

Usage:
  python preflight.py
"""
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

import yaml
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

CHAIN_ID = os.environ.get("KEEPERHUB_CHAIN_ID", "84532")
TREASURY_ADDRESS = os.environ.get("TREASURY_WALLET_ADDRESS", "")
CONFIG_PATH = Path(__file__).parent / "config" / "payment_schedule.yaml"

# Public Base Sepolia endpoints. Several are tried in order because public
# RPCs rate-limit and sometimes reject unknown user agents outright.
RPC_ENDPOINTS = {
    "84532": [
        "https://sepolia.base.org",
        "https://base-sepolia-rpc.publicnode.com",
        "https://base-sepolia.drpc.org",
    ],
    "8453": [
        "https://mainnet.base.org",
        "https://base-rpc.publicnode.com",
    ],
}

EXPLORERS = {
    "84532": "https://sepolia.basescan.org",
    "8453": "https://basescan.org",
}

# Public RPCs 403 the default Python user agent, so send a normal one.
HEADERS = {
    "Content-Type": "application/json",
    "User-Agent": "Mozilla/5.0 (treasury-ops-agent preflight)",
}

OK = "[ OK ]"
WARN = "[WARN]"
FAIL = "[FAIL]"


def rpc_call(url: str, method: str, params: list) -> dict:
    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    req = urllib.request.Request(url, data=payload.encode(), headers=HEADERS)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read())


def get_balance_wei(address: str, chain_id: str):
    """Returns (wei, endpoint_used) or (None, error_summary)."""
    endpoints = RPC_ENDPOINTS.get(chain_id, [])
    if not endpoints:
        return None, f"no RPC endpoint configured for chain {chain_id}"

    errors = []
    for url in endpoints:
        try:
            result = rpc_call(url, "eth_getBalance", [address, "latest"])
            if "error" in result:
                errors.append(f"{url}: {result['error'].get('message')}")
                continue
            return int(result["result"], 16), url
        except urllib.error.HTTPError as e:
            errors.append(f"{url}: HTTP {e.code}")
        except Exception as e:  # noqa: BLE001 - any transport issue means try the next endpoint
            errors.append(f"{url}: {type(e).__name__}")
    return None, "; ".join(errors)


def check_env() -> bool:
    print("\n1. Environment")
    ok = True

    if os.environ.get("KEEPERHUB_API_KEY"):
        print(f"  {OK} KEEPERHUB_API_KEY is set")
    else:
        print(f"  {FAIL} KEEPERHUB_API_KEY missing - nothing can execute")
        ok = False

    if os.environ.get("GEMINI_API_KEY") or os.environ.get("OPENAI_API_KEY"):
        print(f"  {OK} An LLM API key is set")
    else:
        print(f"  {WARN} No LLM key - direct tool calls work, the CrewAI crew will not")

    if TREASURY_ADDRESS:
        print(f"  {OK} TREASURY_WALLET_ADDRESS = {TREASURY_ADDRESS}")
    else:
        print(f"  {WARN} TREASURY_WALLET_ADDRESS not set - skipping the balance check")

    return ok


def check_balance() -> bool:
    print(f"\n2. Treasury funding (chain {CHAIN_ID})")
    if not TREASURY_ADDRESS:
        print(f"  {WARN} Skipped - no address configured")
        return False

    wei, source = get_balance_wei(TREASURY_ADDRESS, CHAIN_ID)
    if wei is None:
        print(f"  {WARN} Could not reach any RPC endpoint ({source})")
        explorer = EXPLORERS.get(CHAIN_ID)
        if explorer:
            print(f"         Check manually: {explorer}/address/{TREASURY_ADDRESS}")
        return False

    eth = wei / 10**18
    print(f"  Balance: {eth:.6f} ETH ({wei} wei) via {source}")

    if wei == 0:
        print(f"  {FAIL} Wallet is EMPTY - no transaction can execute until it is funded")
        print("         Base Sepolia faucet: https://www.alchemy.com/faucets/base-sepolia")
        return False
    if eth < 0.002:
        print(f"  {WARN} Funded but thin - enough for a tx or two, top up before the live pitch")
        return True

    print(f"  {OK} Funded - safe to attempt a real transfer")
    return True


def check_schedule() -> bool:
    print("\n3. Payment schedule")
    if not CONFIG_PATH.exists():
        print(f"  {FAIL} {CONFIG_PATH} not found")
        return False

    payments = yaml.safe_load(CONFIG_PATH.read_text())["payments"]
    all_real = True
    for p in payments:
        recipient = str(p.get("recipient", ""))
        is_real = recipient.startswith("0x") and len(recipient) == 42
        if is_real:
            print(f"  {OK} {p['id']}: {recipient} ({p['amount']})")
        else:
            print(f"  {FAIL} {p['id']}: '{recipient}' is a placeholder, not a real address")
            all_real = False
    return all_real


def main() -> int:
    print("=" * 62)
    print(" TREASURY OPS AGENT - PREFLIGHT (read-only, spends nothing)")
    print("=" * 62)

    env_ok = check_env()
    funded = check_balance()
    schedule_ok = check_schedule()

    print("\n" + "=" * 62)
    if env_ok and funded and schedule_ok:
        print(" READY - you can run a real execution:")
        print("   python scheduler.py --force payroll-core-team")
        return 0

    print(" NOT READY - resolve the items above before executing.")
    if not funded:
        print("   -> Fund the treasury wallet from a Base Sepolia faucet")
    if not schedule_ok:
        print("   -> Replace placeholder recipients in config/payment_schedule.yaml")
    if not env_ok:
        print("   -> Set the missing environment variables in .env")
    return 1


if __name__ == "__main__":
    sys.exit(main())
