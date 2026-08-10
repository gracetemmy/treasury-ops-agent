# Treasury Ops Agent

An autonomous agent that handles recurring onchain disbursements — payroll,
grant streams, vendor payments — for a DAO or protocol. It executes real
transfers through **KeeperHub's MCP server**, retries on failure, and every
action lands in a tamper-evident audit record. Built for the KeeperHub
Agents Onchain Hackathon.

## Why this maps to the judging criteria

| Criterion | How this project addresses it |
|---|---|
| Executes onchain via KeeperHub | **3 real transactions confirmed on Base Sepolia** (hashes below). Every disbursement goes through `execute_transfer` on KeeperHub's live MCP server (`https://app.keeperhub.com/mcp`), polled to completion via `get_direct_execution_status`. No mock mode. |
| Use of KeeperHub surfaces | Connects natively over **MCP** (not REST), driving the `mcp` client directly. Uses `list_integrations`, `search_protocol_actions`, `execute_transfer`, `execute_protocol_action`, `get_direct_execution_status`. |
| Reliability & observability | Simulate-before-broadcast gating, exponential backoff that distinguishes transient from permanent failures, execution polling instead of assuming instant completion, deterministic idempotency keys to prevent double-payment on retry, and a hash-chained audit log recording trigger → simulation → tx → gas → outcome → timestamp. |
| Originality & real-world usefulness | Recurring treasury disbursement is a real, unglamorous pain point most DAOs still do manually. Produces multiple real executions, not one showcase transaction. |
| Integration quality & DX | Clean module boundary: `keeperhub_mcp.py` is the only file that talks to KeeperHub. Agents call our own audit-logging wrappers (`tools/keeperhub_tools.py`), never raw MCP tools, so the audit trail can't be skipped by an LLM improvising. |

## Proof it actually executed

Three independent disbursements, confirmed onchain and reconciled against a
public RPC (`python verify.py`), not just KeeperHub's own response:

| Payment | Amount | Block | Tx |
|---|---|---|---|
| `vendor-infra` | 0.0005 ETH | 45080076 | [`0xc2aad4ca…`](https://sepolia.basescan.org/tx/0xc2aad4ca397cf50f0aa2844f476508dc611c85fb50c771457dcaff96a3816aac) |
| `payroll-core-team` | 0.001 ETH | 45080432 | [`0x4deb9698…`](https://sepolia.basescan.org/tx/0x4deb969881a15de2795131bfae5cdf89475e9e3fdbdbd3d0301cc0626b17d733) |
| `grant-milestone-1` | 0.002 ETH | 45080515 | [`0x6ea6c402…`](https://sepolia.basescan.org/tx/0x6ea6c402d3e9164fdf494fc67567b424c8c981071867f115bfb156ac69ce8da2) |

Treasury went 0.025 → 0.0215 ETH; recipient received exactly 0.0035 ETH.
Balances reconcile to the cent because KeeperHub **sponsored the gas** — the
outer transaction is sent by a relayer, so the transfer executes inside a
bundled call. That's why the top-level tx `value` reads `0` on the explorer
while the recipient balance still increases.

Re-check any time with `python verify.py` (read-only).

## Project structure

```
treasury-ops-agent/
├── keeperhub_mcp.py           # Connects to KeeperHub's live MCP server, retries with backoff
├── scheduler.py                # Determines due payments, triggers the crew
├── agents/crew.py              # 3 CrewAI agents: readiness check, executor, compliance auditor
├── tools/keeperhub_tools.py    # CrewAI tools wrapping verified MCP calls + audit_log
├── audit/audit_log.py          # Tamper-evident (hash-chained) JSONL audit trail + CSV export
├── config/payment_schedule.yaml# The recurring payments the agent manages
├── dashboard/                  # Flask app: live audit trail view for the pitch
├── preflight.py                # Read-only readiness check (spends nothing)
├── test_execute.py             # Direct execution test, no LLM in the loop
├── verify.py                   # Independent onchain verification of the audit trail
└── .env / .env.example
```

## IMPORTANT: real schemas, not the REST docs

KeeperHub's public REST docs don't match the live MCP server. We verified
the actual tool schemas by introspecting them directly, then corrected our
own findings against real execution attempts (2026-08-01, revised 08-05):

- Fields are `snake_case` (`chain_id`, `to_address`, `idempotency_key`), not camelCase
- `chain_id` must be a **string** (`"84532"`), not an int
- `execute_transfer` **does** support a `simulate` boolean (EVM only).
  An earlier version of this README claimed it did not — that was wrong,
  inferred from a partial schema read. It's genuinely useful: we simulate
  first and refuse to broadcast if the simulation reverts.
- **Native transfers require `token_address` to be genuinely omitted from
  the call.** This one cost real debugging time; every other form fails:

  | `token_address` | Result |
  |---|---|
  | omitted entirely | ✅ success |
  | `""` | ❌ 400 "must be a valid hex address" |
  | `"0x000…0"` | ❌ 500 (treated as an ERC20 contract) |
  | `"0xEeee…EEeE"` native sentinel | ❌ 500 |
  | `null` | ❌ MCP `-32602` validation error |

  This is why we **dropped `crewai_tools.MCPServerAdapter`** and drive the
  `mcp` client ourselves: the adapter sends every unsupplied optional as an
  explicit `null`, so it literally cannot express "omit this field" — and
  therefore cannot perform a native ETH transfer at all. `call_tool()` drops
  any kwarg passed as `None` before the request.
- `execute_protocol_action` needs `actionType` ("protocol/action-slug") +
  a free-form `params` dict - discover both via `search_protocol_actions`
- `execute_protocol_action` does **not** support `web3/check-balance` in
  direct-execution mode ("Use workflow execution instead") - we cut the
  balance pre-flight-check feature rather than build workflow creation
  just for that; a real workflow via `create_workflow`/`execute_workflow`
  would be the way to add it back if there's time

If any of this changes, `tools/keeperhub_tools.py` and `keeperhub_mcp.py`
are the only files that need updating.

## Setup

1. `python -m venv .venv && ./.venv/Scripts/pip install -r requirements.txt`
   (already done in this repo's `.venv/`)
2. `.env` already has your real `KEEPERHUB_API_KEY` and the treasury wallet
   address confirmed live via `list_integrations`
   (`0x55ecA5fb6EE191Df88f44b33261C0d5405392234`). **This key was pasted in
   a chat session - rotate it in the KeeperHub dashboard once you're done
   testing, and never paste a real key into chat again.**
3. Add a real `OPENAI_API_KEY` (or swap the LLM in `agents/crew.py`) - the
   CrewAI agents need an LLM to reason with.
4. Fund `0x55ecA5fb6EE191Df88f44b33261C0d5405392234` with a small amount of
   Base Sepolia ETH from a faucet before running a real execution.
5. Edit `config/payment_schedule.yaml` with real recipient addresses.

## Running it

```bash
# 1. Check readiness first - read-only, spends nothing:
python preflight.py

# 2. Execute one payment directly (no LLM - proves the execution path):
python test_execute.py vendor-infra

# 3. Verify everything onchain, independently of KeeperHub:
python verify.py

# Force one payment through the full agent crew (live demo/pitch):
./.venv/Scripts/python scheduler.py --force payroll-core-team

# Run whatever is actually due based on frequency_days:
./.venv/Scripts/python scheduler.py --once

# Start the live dashboard (separate terminal):
cd dashboard && ../.venv/Scripts/python app.py
# then open http://localhost:5000
```

## What's been verified live vs. what hasn't

**Verified with real onchain execution:**
- 3 successful `execute_transfer` calls, confirmed via public RPC (see above)
- Simulate-then-broadcast gating — the simulate step caught a malformed
  `token_address` and correctly refused to broadcast, which is exactly the
  behavior you want guarding payroll
- Audit hash chain verified across all 6 entries (including the failures)
- Connection + auth, `list_integrations`, `search_protocol_actions`

**Still unverified:**
- The full CrewAI agent path (`scheduler.py`). The tool layer it calls is
  proven, but the LLM-driven orchestration on top of it has not been run
  end to end. `test_execute.py` deliberately bypasses the LLM so execution
  can be trusted independently of agent reasoning.
- `swap_to_stable` — no real `actionType` wired in yet, and it still lacks
  the simulate gating that `execute_payment` now has.

## Demo script for the live pitch

1. Show `config/payment_schedule.yaml` — real recurring obligations.
2. Run `scheduler.py --force payroll-core-team` live.
3. Switch to the dashboard — show the disbursement entry land in real
   time, with tx hash, gas used, and outcome.
4. Point at the "Audit chain verified" badge — explain the hash chaining
   makes the log tamper-evident, not just a print statement.
5. Click "Export CSV" — the artifact a DAO's governance/compliance
   process would actually consume.
6. Force a second payment (e.g. `vendor-infra`) to show volume — multiple
   independent real executions, not one showcase tx.

## Known gaps to close before submission

- [x] Fund the treasury wallet with Base Sepolia testnet ETH
- [x] Run a real `execute_transfer` end to end — 3 confirmed transactions
- [ ] Run the full CrewAI path (`scheduler.py --force`) end to end
- [ ] Apply simulate gating to `swap_to_stable` too
- [ ] **Rotate the KeeperHub API key** (it was shared in a chat session)
- [ ] Decide if the swap step is worth re-enabling for a payment (needs a
      real `search_protocol_actions` result wired into `payment_schedule.yaml`)
- [ ] Optional: rebuild balance pre-check via `create_workflow` +
      `execute_workflow` if there's time, since direct execution doesn't support it
