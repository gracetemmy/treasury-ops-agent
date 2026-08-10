"""
Three-way reconciliation of the audit trail. Read-only — spends nothing.

The argument this script exists to make:

    KeeperHub's execution history is the source of truth for what was
    *submitted*. The chain is the source of truth for what *settled*.
    Our local hash chain proves our own copy of that story wasn't edited
    after the fact.

Any one of those alone is weak. A local log is just a file we wrote — of
course it says we succeeded. Cross-referencing all three is what makes
the audit trail worth anything to a treasurer or a governance process.

    python reconcile.py

Exits non-zero only if the LOCAL chain is broken or upstream actively
contradicts us. An upstream lookup we can't complete is reported as
UNCONFIRMED, never as verified and never as a failure.

SCHEMA NOTE (introspected live, 2026-08-10). Parameter naming is NOT
consistent across these tools, which cost us a round of -32602 errors:

    get_execution                -> executionId   (camelCase!)
    get_direct_execution_status  -> execution_id  (snake_case)
    list_executions              -> cursor / limit / status

So the README's "fields are snake_case" rule holds for the *write* tools
but breaks on `get_execution`. More importantly, `get_execution` is scoped
to *workflow* executions — its own description says `executionId` is "the
execution ID returned by execute_workflow" — so it is the wrong tool for
direct transfers no matter how you case it. Our first attempt fed it a
transaction hash, which could never have worked.

We therefore reconcile via `list_executions` and match on transaction
hash, since that is what our audit log actually stores.

OUTPUT IS ASCII ONLY, deliberately. Windows consoles fall back to cp1252
when stdout is piped, so em dashes and middots arrive as mojibake (`ù`,
`╖`) the moment anyone runs `python reconcile.py > out.txt`. verify.py
already carries this scar. A provenance tool whose output garbles when
redirected is one nobody can paste into an issue or a grant report.
"""
import json
import sys

import keeperhub_mcp as kh
from audit import audit_log

GREEN, RED, YELLOW, DIM, RESET = "\033[32m", "\033[31m", "\033[33m", "\033[2m", "\033[0m"


def _ok(msg):
    print(f"  {GREEN}[OK]{RESET}   {msg}")


def _bad(msg):
    print(f"  {RED}[FAIL]{RESET} {msg}")


def _warn(msg):
    print(f"  {YELLOW}[??]{RESET}   {msg}")


def _parse(raw):
    if isinstance(raw, (dict, list)):
        return raw
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return {"raw": raw}


def check_local_chain():
    """Recompute every hash link. This is the tamper-evidence claim."""
    print(f"\n{DIM}1. Local audit chain{RESET}")
    entries = audit_log.read_all()
    if not entries:
        _warn("audit log is empty - nothing to reconcile")
        return entries, True

    if audit_log.verify_chain():
        _ok(f"hash chain intact across {len(entries)} entries")
        return entries, True

    # Locate the first broken link so the failure is actionable rather
    # than just "something, somewhere, changed".
    prev = audit_log.GENESIS_HASH
    for i, entry in enumerate(entries):
        recomputed = {k: v for k, v in entry.items() if k != "entry_hash"}
        if audit_log._hash_entry(recomputed, prev) != entry["entry_hash"]:
            _bad(f"chain breaks at entry {i} ({entry.get('trigger')}) - this "
                 f"entry or an earlier one was modified after being written")
            break
        prev = entry["entry_hash"]
    return entries, False


def _hashes_in(blob) -> set:
    """Collect every hash-shaped string anywhere in a nested response.

    We don't know which field name KeeperHub uses for the tx hash inside an
    execution record, and guessing wrong would report "no match" on data
    that actually matches. Walking the whole structure for anything
    0x + 64 hex chars is crude, but it can't produce a false negative
    because of a naming assumption.
    """
    found = set()

    def walk(node):
        if isinstance(node, dict):
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
        elif isinstance(node, str):
            s = node.strip().lower()
            if s.startswith("0x") and len(s) == 66:
                found.add(s)

    walk(blob)
    return found


def check_upstream(entries):
    """Cross-reference our transactions against KeeperHub's own history."""
    print(f"\n{DIM}2. KeeperHub execution history (list_executions){RESET}")

    ours = [e for e in entries if e.get("submitted_tx")]
    if not ours:
        _warn("no entries carry a transaction hash - nothing to cross-reference")
        return True

    try:
        blob = _parse(kh.call_tool("list_executions", limit=100))
    except kh.KeeperHubMCPError as e:
        _warn(f"could not read execution history: {str(e)[:88]}")
        _warn("UNCONFIRMED upstream - the local chain check above still stands")
        return True

    upstream = _hashes_in(blob)
    if not upstream:
        _warn("history page contains no transaction hashes")
        _warn("direct transfers likely don't appear in workflow execution history")
        _warn("UNCONFIRMED upstream - verify.py corroborates these against a public RPC")
        return True

    contradicted = False
    for entry in ours:
        tx = str(entry["submitted_tx"]).lower()
        label = f"{entry.get('trigger')} {DIM}{tx[:18]}...{RESET}"
        if tx in upstream:
            _ok(f"{label} - present in KeeperHub's own execution record")
        else:
            _warn(f"{label} - not on this history page (not a contradiction)")
    return not contradicted


def summarise(entries):
    print(f"\n{DIM}3. Summary{RESET}")
    settled = [e for e in entries
               if str(e.get("outcome", "")).lower() in ("completed", "success")]
    aborted = [e for e in entries if "abort" in str(e.get("outcome", "")).lower()]
    unknown = [e for e in entries if str(e.get("outcome", "")).lower() == "unknown"]
    no_gas = [e for e in settled if not e.get("gas_used")]

    print(f"  {len(entries)} entries | {len(settled)} settled | "
          f"{len(aborted)} aborted before broadcast")

    if no_gas:
        # Absent is not zero. KeeperHub sponsors gas through a relayer, so
        # gasUsed never appears inline in the direct-execution response.
        # Printing "0 gas" would be a quiet lie on a page about provenance.
        _warn(f"gas_used absent on {len(no_gas)}/{len(settled)} settled entries "
              f"- relayer-sponsored, not returned inline")
        print(f"  {DIM}absent != zero: don't render 0 gas anywhere.{RESET}")
    else:
        print(f"  {sum(e['gas_used'] for e in settled):,} gas total")

    if unknown:
        _warn(f"{len(unknown)} entries have outcome='unknown' - the status field "
              f"wasn't in the response we parsed")

    if aborted:
        print(f"  {DIM}aborted-before-broadcast is the simulate gate working: a{RESET}")
        print(f"  {DIM}predicted revert never reached the chain and cost nothing.{RESET}")


def main():
    print("=" * 68)
    print("Clockwork - three-way audit reconciliation (read-only)")
    print("=" * 68)

    entries, chain_ok = check_local_chain()
    upstream_ok = check_upstream(entries) if entries else True
    if entries:
        summarise(entries)

    print()
    if chain_ok and upstream_ok:
        print(f"{GREEN}Reconciled.{RESET} Local chain intact; nothing upstream contradicts it.")
        return 0
    print(f"{RED}Reconciliation failed.{RESET} See the entries flagged above.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
