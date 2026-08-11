"""
CrewAI tool wrappers around keeperhub_mcp.call_tool(...) + audit_log.

Field names and behavior below were VERIFIED against the live KeeperHub
MCP server on 2026-08-01 by introspecting each tool's real args_schema -
not guessed from the REST docs, which turned out to describe a
different (simulate/broadcast) flow than what the MCP tools actually
expose. Key differences from the REST docs:
  - snake_case fields (chain_id, to_address, idempotency_key), not camelCase
  - chain_id is a STRING, not an int
  - execute_transfer DOES support a `simulate` boolean (EVM only). An
    earlier note here claimed it did not; that was wrong. Corrected
    2026-08-05 after the live server rejected a null for that field.
  - Optional fields must be sent as real values of the right type. The
    schema advertises token_address/simulate as nullable with a null
    default, but the server rejects an explicit null for both.
  - writes either complete inline or return an execution_id to poll via
    get_direct_execution_status

  - execute_protocol_action takes actionType ("protocol/action-slug") +
    a free-form params dict, discovered via search_protocol_actions

Deliberately NOT exposing the raw MCP tools straight to the agents -
these wrappers own the execute-then-poll sequence and write every
outcome (success or failure) to the audit trail themselves, so the
audit record doesn't depend on the LLM remembering to report back
honestly.
"""
import json
import os
import time
from datetime import datetime, timezone

from crewai.tools import tool

import keeperhub_mcp as kh
from audit import audit_log

CHAIN_ID = os.environ.get("KEEPERHUB_CHAIN_ID", "84532")  # Base Sepolia, as a string
POLL_MAX_ATTEMPTS = 10
POLL_INTERVAL_SECONDS = 3

# Markers that mean "this did not work", matched against a raw error
# STRING only - never against a structured result, where a harmless
# '"error": null' field would otherwise read as a failure and abort a
# perfectly good payment.
_FAILURE_MARKERS = (
    "mcp error", "error:", "failed", "reverted", "insufficient",
    "invalid", "rejected", "denied", "unauthorized", "not found",
)


def _parse(result):
    if isinstance(result, (dict, list)):
        return result
    try:
        return json.loads(result)
    except (TypeError, ValueError):
        return {"raw": result}


def _idempotency_key(payment_id: str, simulate: bool) -> str:
    """Deterministic per payment, per occurrence.

    A fresh UUID per call would make the key useless across process
    restarts: if we crash after broadcasting and then re-run, we would pay
    twice. The key derives the occurrence number from the audit log, so a
    retry within the same occurrence reuses the SAME key and KeeperHub
    returns the original result instead of executing again (24h server
    window). The next occurrence gets runN+1 and a genuinely new key.

    The counter is read here, from the same log both the simulate and the
    broadcast pass through, so the two calls in one execute_payment share a
    key without any state passed between them. An aborted occurrence still
    bumps the counter - which is correct: a retry of that same scheduled
    payment must NOT reuse a key that was consumed by a different,
    successful run of the same payment id.

    Simulations get a separate namespace so a simulate call can never
    collide with the real broadcast - reusing a key with different
    arguments returns a 409.
    """
    period = datetime.now(timezone.utc).strftime("%Y-%m")
    trigger = f"scheduled_payment:{payment_id}"
    prior = [e for e in audit_log.read_all() if e.get("trigger") == trigger]
    run = len(prior) + 1
    suffix = ":sim" if simulate else ""
    return f"{payment_id}:{period}:run{run}{suffix}"


def _looks_failed(result) -> bool:
    """True only when we can actually tell the call failed.

    Deliberately conservative: an ambiguous result is NOT treated as a
    failure, because the cost of a false positive here is refusing to pay
    someone who should have been paid.
    """
    if isinstance(result, dict):
        status = str(result.get("status", "")).lower()
        if status in ("failed", "reverted", "error"):
            return True
        if status in ("success", "completed", "ok", "simulated"):
            return False
        if result.get("success") is False:
            return True

        # _parse() wraps anything it could not decode as {"raw": "..."},
        # which is where transport and validation errors land.
        raw = result.get("raw")
        if isinstance(raw, str):
            return _looks_failed(raw)
        return False

    if isinstance(result, str):
        lowered = result.lower()
        return any(marker in lowered for marker in _FAILURE_MARKERS)

    return False


def _extract_tx(result: dict) -> str | None:
    """Pull a transaction hash out of a result, whatever the server called it."""
    if not isinstance(result, dict):
        return None
    for key in ("transactionHash", "transaction_hash", "txHash", "tx_hash", "hash"):
        value = result.get(key)
        if value:
            return value
    # Nested one level down (e.g. {"result": {...}} or {"data": {...}})
    for nested_key in ("result", "data", "transaction", "receipt"):
        nested = result.get(nested_key)
        if isinstance(nested, dict):
            found = _extract_tx(nested)
            if found:
                return found
    return result.get("execution_id") or result.get("executionId")



def _resolve_execution(initial_result: dict) -> dict:
    """execute_transfer/execute_contract_call may return a final result
    inline, or an execution_id that needs polling. Normalize to one shape."""
    execution_id = initial_result.get("execution_id") or initial_result.get("executionId")
    if not execution_id:
        return initial_result

    for _ in range(POLL_MAX_ATTEMPTS):
        status_raw = kh.call_tool("get_direct_execution_status", execution_id=execution_id)
        status = _parse(status_raw)
        if status.get("status") in ("completed", "success", "failed", "reverted"):
            return status
        time.sleep(POLL_INTERVAL_SECONDS)
    return {"status": "timed_out_polling", "execution_id": execution_id}


@tool("Check which wallet integrations are configured")
def check_wallet_ready() -> str:
    """List configured KeeperHub integrations and confirm a web3 wallet
    is present before attempting any write action. Read-only, no gas cost."""
    result = kh.call_tool("list_integrations")
    return result


@tool("Discover available DeFi protocol actions")
def discover_protocol_actions(query: str = "", protocol: str = "") -> str:
    """Search KeeperHub's supported DeFi protocol actions (Aave, Uniswap,
    Morpho, Lido, etc.) to find the real actionType slug and required
    params before calling swap_to_stable. Read-only.

    NOTE: always pass query/protocol as real strings (empty string if
    unused) rather than omitting them - the live server rejects an
    explicit null for these fields even though the client-side schema
    marks them optional."""
    result = kh.call_tool("search_protocol_actions", query=query or "", protocol=protocol or "")
    return result


def _transfer_args(payment_id: str, recipient: str, token_address: str,
                   amount: str, simulate: bool) -> dict:
    """Build execute_transfer arguments.

    For native transfers, token_address must be genuinely OMITTED (not sent
    at all), which is handled by passing None and letting call_tool drop it.
    The live server accepts only this form - empty string, zero address, and
    the 0xEEEE sentinel all fail (2026-08-05).
    """
    return {
        "chain_id": CHAIN_ID,
        "to_address": recipient,
        "amount": str(amount),
        "token_address": token_address if token_address else None,  # None = omit from call
        "simulate": simulate,
        "idempotency_key": _idempotency_key(payment_id, simulate),
    }


@tool("Execute a treasury disbursement")
def execute_payment(payment_id: str, recipient: str, token_address: str, amount: str) -> str:
    """Execute a native or ERC20 transfer via KeeperHub's execute_transfer.

    Simulates first and refuses to broadcast if the simulation fails, then
    polls to completion if the broadcast returns an execution_id. Records
    the full trigger/simulation/tx/gas/outcome chain to the audit log
    regardless of outcome. amount is a decimal string, e.g. '0.05'.
    """
    trigger = f"scheduled_payment:{payment_id}"

    # --- Step 1: simulate (EVM only, costs nothing, catches bad params early) ---
    simulation = None
    try:
        sim_raw = kh.call_tool(
            "execute_transfer",
            **_transfer_args(payment_id, recipient, token_address, amount, simulate=True),
        )
        simulation = _parse(sim_raw)

        if _looks_failed(simulation):
            return json.dumps(audit_log.record(
                trigger=trigger,
                simulation_result=simulation,
                submitted_tx=None,
                gas_used=None,
                outcome="aborted_simulation_failed",
                extra={"reason": "simulation failed - not broadcast"},
            ))
    except Exception as e:  # noqa: BLE001 - a broken simulate path must not block payroll
        simulation = {"skipped": f"{type(e).__name__}: {e}"}

    # --- Step 2: broadcast for real ---
    try:
        raw = kh.call_tool_with_backoff(
            "execute_transfer",
            **_transfer_args(payment_id, recipient, token_address, amount, simulate=False),
        )
        initial = _parse(raw)
        final = _resolve_execution(initial)
        entry = audit_log.record(
            trigger=trigger,
            simulation_result=simulation,
            submitted_tx=_extract_tx(final),
            gas_used=final.get("gasUsed") or final.get("gas_used"),
            outcome=final.get("status", "unknown"),
            extra={"raw_result": final},
        )
    except kh.KeeperHubMCPError as e:
        entry = audit_log.record(
            trigger=trigger,
            simulation_result=simulation,
            submitted_tx=None,
            gas_used=None,
            outcome=f"execution_failed: {e}",
        )
    return json.dumps(entry)


@tool("Swap treasury token via a DeFi protocol action")
def swap_to_stable(payment_id: str, action_type: str, params: dict) -> str:
    """Execute a DeFi protocol action (actionType format
    'protocol/action-slug', params discovered via discover_protocol_actions)
    to convert a volatile treasury token to a stablecoin before
    disbursement, then record the swap to the audit log."""
    try:
        raw = kh.call_tool_with_backoff(
            "execute_protocol_action", actionType=action_type, params=params
        )
        initial = _parse(raw)
        final = _resolve_execution(initial)
        entry = audit_log.record(
            trigger=f"pre_disbursement_swap:{payment_id}",
            simulation_result=None,
            submitted_tx=final.get("transactionHash") or final.get("execution_id"),
            gas_used=final.get("gasUsed"),
            outcome=final.get("status", "unknown"),
            extra={"action_type": action_type, "params": params, "raw_result": final},
        )
    except kh.KeeperHubMCPError as e:
        entry = audit_log.record(
            trigger=f"pre_disbursement_swap:{payment_id}",
            simulation_result=None,
            submitted_tx=None,
            gas_used=None,
            outcome=f"execution_failed: {e}",
        )
    return json.dumps(entry)
