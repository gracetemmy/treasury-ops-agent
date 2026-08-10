# Winning Strategy — KeeperHub Agents Onchain Hackathon

Working document. Not part of the product; delete before submission if you want,
but the checklist at the bottom is the thing that actually decides your placement.

---

## 1. What the hackathon is actually asking for

Stripped of marketing language, the organisers said four things:

1. **KeeperHub must be your onchain execution layer.** That is the *only* hard
   requirement. Agent framework is free choice (CrewAI is fine and explicitly listed).
2. **It must really execute.** "A working transaction that executes through
   KeeperHub beats a polished demo that never touches a chain." They are
   pre-emptively punishing vapourware. Execution is "weighted heavily."
3. **They want the boring hard part, not the clever part.** Their thesis is that
   agents can already *decide*; what breaks is the *last mile* — failed txs, gas
   spikes, MEV, no observability. Your build should be visibly about failure
   handling, not about a smart LLM.
4. **Two-stage judging.** Stage 1 is a paper/code screen against the 5 criteria to
   pick 10 finalists. Stage 2 is a **live pitch** that decides the ranking.

That last point changes your priorities. To win 1st you must survive two different
filters:

| Stage | Filter | What wins it |
|---|---|---|
| 1 | Scored review of repo + video + tx link | Breadth of KeeperHub surfaces, code cleanliness, a real tx link that resolves |
| 2 | Live pitch to a panel | A live run that works on the first try, and one memorable idea |

A build optimised only for stage 1 gets shortlisted and then loses. Budget time
for the pitch.

### The 5 criteria, and how they're really scored

| Criterion | What they'll look for | Cheapest way to score high |
|---|---|---|
| Does it execute onchain via KeeperHub? | A block-explorer link they can click | Multiple real txs, not one |
| Use of KeeperHub surfaces | MCP server, CLI, x402, MPP, workflow builder, audit trail | Most teams will use exactly one (MCP). Using 4+ is a cheap differentiator |
| Reliability & observability | Retries, gas handling, audit trail | Show a *deliberately induced failure* recovering |
| Originality & real-world usefulness | "Would anyone actually run this?" | Pick an unglamorous, genuinely manual pain point |
| Integration quality & DX | Clean code | One module owning the integration, tests, real README |

---

## 2. Verdict on your current build

**The concept is right. Keep it.** Recurring treasury disbursement (payroll, grants,
vendors) is a strong pick for three specific reasons:

- It is genuinely done manually today, so criterion 4 answers itself.
- It is *naturally* high-volume — recurring payments mean many real transactions,
  which feeds criterion 1 better than a one-shot demo.
- Every KeeperHub surface has an honest reason to exist in it (gas timing, private
  routing for payroll amounts, audit trail for governance, x402 for metering).
  You are not bolting features on to score points; they belong.

Do not change direction. The gap is not the idea — it is that **nothing has
executed yet**, and you are using one surface out of six.

### Current score, honestly

| Criterion | Status | Note |
|---|---|---|
| Executes onchain via KeeperHub | ❌ **0** | No `execute_transfer` has ever run. Right now this submission scores zero on the heaviest criterion. |
| Use of KeeperHub surfaces | ⚠️ ~1/6 | MCP ✅. CLI ❌, x402 ❌, MPP ❌, workflow builder ❌, KeeperHub's own audit trail ❌ (you built your own instead of *also* reading theirs). |
| Reliability & observability | ⚠️ Partial | Backoff + polling + hash-chained log is real work. But see bugs below — it retries errors that can never succeed, and never demonstrates a recovery. |
| Originality & usefulness | ✅ Strong | Best part of the submission. |
| Integration quality & DX | ✅ Good, with rot | Clean module boundary. But no git repo, no tests, no licence, and the README contradicts the code. |

### What you did well (keep, don't touch)

- **`keeperhub_mcp.py` as the single integration seam.** Textbook. Say this out
  loud in the pitch.
- **Verifying real MCP schemas instead of trusting the REST docs**, and writing
  the differences down. This is the highest-signal thing in the repo — it proves
  you actually connected. Keep that README section; judges who built the server
  will recognise it immediately.
- **Not handing raw MCP tools to the LLM.** Your `@tool` wrappers own the
  execute-then-poll-then-log sequence, so the audit trail can't be skipped by an
  agent improvising. This is a real reliability argument, and most CrewAI
  submissions will hand the agent raw tools and hope.
- **Hash-chained audit log.** Cheap to build, disproportionately convincing.
- **Cutting the balance pre-check** when you found direct execution didn't support
  it, and documenting why, rather than leaving broken code in. Correct instinct.

---

## 3. Bugs and dead code found (fix these)

1. **No git repository.** `git status` → *not a repository*. Submission requires a
   GitHub link, and "incomplete submissions cannot be judged." This alone is
   currently fatal. Fix first.
2. **`.env` is tracked in your editor and contains a live API key.** `.gitignore`
   covers it, but the key was pasted into a chat session. Rotate it, and verify
   with `git log -p` after your first commit that it never landed.
3. ~~**Dead `simulate` branch**~~ — **void (verified 2026-08-10).** This was
   premised on `simulate` not existing at the MCP layer, which was wrong: it
   does exist (EVM only), and `execute_payment` now simulates before every
   broadcast and refuses to send on a predicted revert. Nothing to delete.
4. ~~**Backoff retries unretryable errors.**~~ — **FIXED (verified 2026-08-10).**
   `keeperhub_mcp.py` defines `KeeperHubPermanentError` and re-raises it without
   backoff ("never retry — the answer will not change"); only transport blips
   retry. The failure-modes criterion is answered.
5. **`_resolve_execution` polls with a fixed 3s × 10 = 30s ceiling and no
   backoff.** A congested tx that takes 45s gets logged as `timed_out_polling`
   and looks like a failure in your demo. Use escalating intervals and a longer
   ceiling.
6. ~~**`idempotency_key` is a fresh UUID**~~ — **FIXED (verified 2026-08-10).**
   `_idempotency_key` (`tools/keeperhub_tools.py:62`) is now
   `payment_id:YYYY-MM`, with a `:sim` namespace so a simulate can never
   collide with the real broadcast. A crash-and-rerun inside the same period
   returns the original result instead of paying twice, so the pitch line is
   safe to say out loud: *"an agent that can't double-pay after a crash."*
   Original finding, kept for the record: a fresh UUID every call
   means it protects you *within* one retry loop but not across process restarts.
   If the scheduler crashes after submitting and you re-run, you double-pay.
   Derive it deterministically from `payment_id` + the period it's paying for
   (e.g. `payroll-core-team:2026-08`). This is a genuinely good pitch line:
   "an agent that can't double-pay after a crash."
7. **README says `OPENAI_API_KEY`; code uses `gemini/gemini-2.0-flash`.** Pick one.
   Contradictory docs read as careless under criterion 5.
8. **Placeholder recipients** (`0xRECIPIENT_PAYROLL`) and
   `REPLACE_WITH_REAL_ACTION_TYPE` in committed config. Fill in real testnet
   addresses. Never let a judge clone a repo that can't run.
9. **`swap_to_stable` is half-alive** — the tool works but has no real
   `action_type` wired in. Either complete it against a real
   `search_protocol_actions` result, or cut it as you cut the balance check.
   Half-features cost more than missing ones.
10. **No tests, no LICENSE.** Open-source hackathon, and their own stack is open
    source. Add MIT + a few tests around `verify_chain()` and error
    classification. Cheap points on criterion 5.

---

## 4. What to build next, in priority order

Ordered by score-per-hour. Do not start item N+1 before N works.

### P0 — Without these you cannot place at all

1. **`git init`, commit, push to GitHub public.** Confirm `.env` is absent from the
   pushed tree.
2. **Fund the wallet** (`0x55ecA5fb6EE191Df88f44b33261C0d5405392234`) with Base
   Sepolia ETH from a faucet.
3. **Fill in real recipient addresses** in `payment_schedule.yaml`.
4. **Run one real `execute_transfer` end to end.** Capture the tx hash and confirm
   it resolves on the Base Sepolia explorer. *Until this exists you have no
   submission.* Then run 2–3 more so you can claim volume.

### P1 — This is what separates 1st from 10th

5. **Add KeeperHub surfaces. This is your single biggest scoring gap.** Judges
   named six; you use one. Realistic additions, easiest first:
   - **KeeperHub's own audit trail / execution history** — read it back and show it
     side by side with your local hash-chained log. Powerful framing: "KeeperHub's
     record is the source of truth; my chain proves *my* copy wasn't edited."
   - **CLI** — use it for at least one operation (e.g. a `make verify` that lists
     integrations via CLI). Trivially cheap, explicitly named in the criteria.
   - **Workflow builder** (`create_workflow` / `execute_workflow`) — you already
     found the reason to need it: rebuild the balance pre-flight check you cut.
     That turns a documented retreat into a documented win.
   - **x402 / MPP** — highest originality payoff. Expose your agent as a paid
     service other agents can call per-execution. Almost nobody will do this, and
     the organisers built it, so they want to see it used.
6. **Demonstrate a failure recovering.** Add a `--chaos` flag that injects a
   transient failure on the first attempt so the backoff visibly kicks in and the
   audit log shows `attempt 1 failed → attempt 2 succeeded`. Reliability is a
   scored criterion and you currently only *claim* it. Showing it live is worth
   more than any amount of README prose.
7. **Surface gas decisioning.** Their stack sells "smart gas estimation" and
   "private routing." Record, per execution: gas price observed, whether the agent
   *chose to wait*, whether private routing was used. Even if KeeperHub does the
   work, logging the decision proves you understand why it matters — and gives you
   something to point at on screen.

### P2 — Pitch polish (do only after P0/P1)

8. **Upgrade the dashboard from log viewer to control room.** Right now it renders
   a table. For the live pitch you want, on one screen: a **"Run payroll now"
   button**, the decision trace (due → gas check → submitted → confirmed), the
   live tx hash as a clickable explorer link, gas used, and the *Audit chain
   verified* badge. Your pitch is four minutes; you cannot be tabbing between a
   terminal and a browser.
9. **Batching.** "Batches where sensible" is in your own concept and you haven't
   built it. Three payments due → one batched execution is a concrete gas-saving
   story with a number attached. Numbers win pitches.
10. **Tests + LICENSE + a clean README** aimed at a judge who has 6 minutes and
    23 other submissions to read.

---

## 5. What to remove

- ~~The dead `simulate` branch in `keeperhub_mcp.py`.~~ Void — see §3.3.
- `swap_to_stable`, *unless* you wire a real action type into it.
- Whichever of `OPENAI_API_KEY` / Gemini you're not using.

> **Correction (verified 2026-08-04):** an earlier draft of this document claimed
> the `keeperhub_mcp.py` docstring listed stale REST-doc tool names. That was
> wrong — I checked against the live server and both `get_wallet_integration`
> and `execute_check_and_execute` are real, exposed tools. The docstring is
> accurate, just *incomplete* (the server exposes 35 tools). Nothing to remove there.

---

## 5a. Live verification run — 2026-08-04

Read-only. Spent nothing, moved nothing.

**✅ Confirmed working**
- MCP connection + auth against `https://app.keeperhub.com/mcp` — **35 tools exposed**
- `list_integrations` returns a real `web3` wallet integration matching `.env`:
  `0x55ecA5fb6EE191Df88f44b33261C0d5405392234` (`isManaged: false`)
- Your own code path (`keeperhub_mcp.call_tool`) works end to end against the live server

**❌ Blocking a real transaction**
- Treasury wallet balance is **0 wei** on Base Sepolia — nothing can execute
- All three recipients in `payment_schedule.yaml` are still placeholders

**Surfaces the tool list revealed (updates §4 item 5).** The workflow builder and
execution-history surfaces are all available: `create_workflow`,
`validate_workflow`, `execute_workflow`, `get_execution`, `list_workflows`,
`ai_generate_workflow`, `search_templates` / `deploy_template`,
`tools_documentation`. **`get_execution` is the cheapest big win** — that is
KeeperHub's own audit record, which you can cross-reference against your local
hash chain. `validate_workflow` is a natural preflight step and feeds the
reliability criterion directly.

⚠️ Note `isManaged: false` on the integration. Confirm whether an unmanaged wallet
can sign via `execute_transfer`, or whether you need a KeeperHub-managed wallet.
Find that out *before* demo day, not during it.

---

## 6. Pitch structure for the live round (4 minutes)

1. **15s — the problem, concretely.** "A DAO treasurer pays 12 contributors on the
   1st of every month, by hand, from a multisig."
2. **30s — one sentence of architecture.** CrewAI decides; KeeperHub executes;
   every action is hash-chained. One diagram, no code.
3. **90s — live run.** Click the button. Real tx, real explorer link, real gas.
4. **60s — the failure case.** Run it with `--chaos`. It fails, retries, succeeds.
   Then say the double-pay line: *"and if the process died mid-flight, the
   idempotency key means the retry can't pay twice."* This is the moment that wins.
5. **30s — the audit artifact.** Export CSV. "This is what governance actually
   consumes."
6. **15s — why KeeperHub.** Name the surfaces you used, count them.

Rehearse it end to end at least five times on the real network. The most common
way a shortlisted project loses is a live demo that hangs.

---

## 7. One honest caveat

I can't promise first place — you're judged against unknown submissions by a
panel with their own taste, and a live pitch has luck in it. What I can say is
that the *concept* is above average for this brief, and your current risk is
almost entirely execution, not strategy: no repo, no transaction, one surface.
Close P0 today and P1 this week and you're a credible finalist. The pitch decides
the rest.

---

## Checklist

**P0 — submission-blocking**
- [ ] `git init` + push to public GitHub
- [ ] Confirm `.env` never committed; rotate the leaked KeeperHub API key
- [ ] Fund treasury wallet with Base Sepolia ETH
- [ ] Real recipient addresses in `payment_schedule.yaml`
- [ ] One real `execute_transfer`, tx hash resolving on explorer
- [ ] 2–3 more executions to show volume
- [ ] Demo video showing onchain execution through KeeperHub
- [ ] Submit: GitHub link + video + tx link

**P1 — placement**
- [x] Error classification: retry transport, fail fast on validation/revert
- [x] Deterministic idempotency keys (`payment_id` + period)
- [ ] Polling with escalating backoff and a longer ceiling
- [ ] Read back KeeperHub's own audit/execution history, cross-reference locally
- [ ] Use the KeeperHub CLI for at least one operation
- [ ] Workflow builder: restore the balance pre-flight check
- [ ] x402 / MPP metering — expose the agent as a paid service
- [ ] `--chaos` flag: induced failure recovering, visible in the audit log
- [ ] Log gas decisions (price observed, waited or not, private routing)

**P2 — polish**
- [ ] Dashboard: trigger button, decision trace, live explorer links
- [ ] Batch multiple due payments into one execution
- [ ] Tests for `verify_chain()` + error classification
- [ ] LICENSE (MIT)
- [ ] README rewritten for a judge with 6 minutes
- [x] Remove dead `simulate` branch — void, the branch is live and correct
- [ ] Resolve `swap_to_stable`: complete it or cut it
- [ ] Fix OPENAI vs Gemini contradiction
- [ ] Rehearse the pitch 5× on the real network
