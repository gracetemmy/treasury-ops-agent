# Clockwork — Site Generation Prompt (filled in)

Every `[ ... ]` from the KeeperHub template is answered below from the actual
codebase, not from imagination. Figures come from `audit/audit_log.jsonl` via
`export_live.py`, which confirms every hash against Base Sepolia before the
number is allowed onto the page.

**The one rule for whoever generates this site:** do not add a guardrail,
metric, or integration that isn't in §1.3. Section 8 lists what we have *not*
built. A site that overclaims is worse than a plain one, because the entire
pitch is "the numbers are checkable."

---

## PROMPT

Design and build a landing page for **Clockwork**, an autonomous onchain
treasury operations agent that executes recurring disbursements through
KeeperHub and leaves a tamper-evident audit trail behind every one. Style:
dark, precise, data-dense, professional fintech/treasury product — not a
generic crypto landing page. No rocket ships, no glowing orbs, no "revolutionize."

### 1. What it does

- **Core function**: Handles recurring onchain disbursements — payroll, vendor
  payments, and grant milestones — by calling KeeperHub's `execute_transfer`
  through an MCP tool layer. Three payment types are configured in
  `config/payment_schedule.yaml`: `payroll-core-team` (0.001 ETH / 30d),
  `grant-milestone-1` (0.002 ETH / 90d), `vendor-infra` (0.0005 ETH / 30d).
  Native ETH transfers on Base Sepolia (chain `84532`).

- **How it decides**: A due-date evaluation, not a cron firing blindly.
  `scheduler.py` reads each payment's `frequency_days`, compares it against
  `last_run` held separately in `audit/schedule_state.json`, and runs only
  what is actually due (`is_due()`). `--daemon` re-evaluates once a day;
  `--once` runs what's due and exits; `--force <id>` runs one payment now for
  a live demo. Keeping `last_run` out of the YAML means the schedule file
  stays a clean declaration of intent and can't be corrupted by state writes.

- **Guardrails / limits** — these four are real and shipped; do not invent others:
  1. **Simulation gate.** Every transfer is simulated first
     (`execute_transfer(..., simulate=True)`). If simulation fails, the
     broadcast never happens and the run is recorded as
     `aborted_simulation_failed`. This has already fired in production: one
     run predicted a revert, cost nothing, and never touched the chain.
  2. **Deterministic idempotency keys.** `payment_id:period:runN`, derived
     from the same audit log both passes read, so a retry cannot double-pay.
     Simulations get a separate `:sim` namespace so a simulate call can never
     collide with a real broadcast.
  3. **Hash-chained audit log.** Each entry chains to the previous one;
     `verify.py` re-walks the chain and re-checks every hash against the RPC.
     Current state: **tamper-evident check PASS**.
  4. **Conservative failure classification.** A settled transfer can never be
     misfiled as a permanent error, and a missing status is reported as
     `unknown` rather than assumed either way. 13/13 tests cover this,
     including the substring bug that once recorded a confirmed payment as
     failed — the log was left unedited and the site explains it instead.

  Also present: `preflight.py` refuses to start on a missing key or unfunded
  treasury, and warns below 0.002 ETH.

- **Output per action**: One audit entry per run — timestamp, trigger,
  simulation result, tx hash, block number, gas, and outcome — which is the
  single source for the dashboard. Failures and aborts are shown, not hidden.
  Exact breakdown of the 14 entries (verified against `dashboard.js`, not
  from memory): **11 confirmed** onchain, **1 aborted** at simulation,
  **2 `unknown`** (the API returned no status field, so we say "unknown"
  rather than guessing either way). One of the 11 was originally written to
  the log as a failure by the 409 substring bug; the entry is left unedited
  because the log is hash-chained, and the site explains the discrepancy
  instead of quietly correcting it.

- **Who uses it / dual interface**: Human → the dashboard at `/dashboard.html`
  (filterable, sortable audit table + charts). Agent → the same operations as
  MCP tools in `keeperhub_mcp.py`, callable by any MCP-speaking client.

- **Tagline**: "Payroll that runs like clockwork." Alternates:
  "Humans see the treasury. The agent runs it." / "Every payment, provable."

### 2. Landing page hero

- Animated centerpiece: a four-node execution pipeline — **Trigger →
  Simulate → Execute → Audit** — with a pulse travelling left to right,
  each node lighting as the pulse reaches it, then looping. This mirrors the
  real code path, so it's an explanation rather than decoration. Must respect
  `prefers-reduced-motion` (light all four nodes statically instead).
- Hero counters, real values only: **11** transactions confirmed onchain,
  **0.0100 ETH** disbursed, **14** audit entries, **3** payment types,
  **Base Sepolia** as the network. Count-up on scroll, once, not on a loop.
- No asset to supply — generate the pipeline in inline SVG + CSS. Animate
  transform/opacity only, so it stays cheap on a laptop mid-demo.

### 3. Site sections

1. **Hero** — pipeline animation, one-line value prop, CTA: **"See the audit trail"**
   (links to the dashboard — the proof, not a signup form we can't honour).
2. **The problem** — recurring onchain payments are done by hand: someone
   remembers, pastes an address, and hopes. No trail, no idempotency, and a
   double-paid vendor is discovered a month later.
3. **How it works** — 1) Schedule declares intent 2) Agent evaluates what's
   due 3) Simulate, and abort if it would revert 4) Broadcast with an
   idempotency key 5) Chain the result into the audit log. Show real code and
   real schemas, including the two KeeperHub API corrections we had to make
   (`chain_id` is a string; explicit `null` is rejected for optional fields).
4. **Guardrails** — the four in §1.3, each with the evidence for it.
5. **Live audit trail** — the real table from `audit_log.jsonl`: every row
   links to Basescan. Keep the failures visible. A log that only shows
   successes is a highlight reel, not an audit trail.
6. **Trust / security row** — non-custodial: signing happens at KeeperHub, the
   agent holds no keys. Base Sepolia (`84532`) testnet only. Native ETH today.
   Every claim on the page is regenerable from the log by anyone who clones
   the repo: `python verify.py`.
7. **Honest limits** — see §8. Keep this section. It's the most persuasive
   thing on the site.
8. **Footer CTA** — "Clone it and check the numbers yourself." → GitHub:
   `https://github.com/gracetemmy/treasury-ops-agent`

### 4. Visual design direction

- **Palette (dark, default)**: near-black `#0A0C10` base, panels `#12151C`,
  hairline borders `#1F2430`, primary text `#E6E9EF`, muted `#8B93A7`.
- **Accent**: signal green `#3DDC97` for confirmed. Amber `#F5A623` for
  aborted. Grey `#8B93A7` — not red — for `unknown`: an unread status is an
  absence of information, and colouring it red would assert a failure the log
  does not claim. Never green for a state the chain has not actually confirmed.
- **Typography**: system UI stack for prose; JetBrains Mono (or `ui-monospace`)
  for every number, hash, and code block.
- **Numbers/data**: tabular figures (`font-variant-numeric: tabular-nums`) so
  columns don't jitter while counters animate. Hashes truncated middle
  (`0xc2aad4ca…816aac`) with the full value in `title`.
- **Tone**: precise and mechanical. Short sentences. No exclamation marks.

### 5. Dark mode / light mode

Both themes are first-class; dark is the default because this is an ops tool
people read at odd hours.

- **Toggle**: top-right in the header, persistent across all pages. Icon +
  accessible label (`aria-label="Switch to light mode"`), keyboard reachable,
  `aria-pressed` reflecting state. Not a decorative sun/moon with no label.
- **Order of precedence**: a saved choice in `localStorage` (`clockwork-theme`)
  wins; otherwise follow `prefers-color-scheme`; otherwise dark. Respond live
  to OS changes only when the user hasn't made an explicit choice.
- **Implementation**: one `data-theme="dark|light"` attribute on `<html>`,
  with every colour as a CSS custom property redefined under
  `:root[data-theme="light"]`. No duplicated stylesheet, no per-component
  overrides.
- **No flash of wrong theme**: set the attribute in a tiny blocking script in
  `<head>`, before the stylesheet loads — a theme that flickers on every
  navigation reads as broken. (If a strict CSP with `script-src 'self'` is in
  force, ship this as a small separate `theme.js` rather than inline, or the
  browser will block it and the flash comes back.)
- **Light palette**: `#FFFFFF` base, panels `#F7F8FA`, borders `#E3E6EC`,
  text `#11141A`, muted `#5B6373`. Darken the accents for contrast on white —
  green `#12855C`, amber `#9A6200`, grey `#5B6373`. The dark-mode green fails
  contrast on white; do not reuse it.
- **Both themes must clear WCAG AA (4.5:1) for body text and 3:1 for large
  text and chart strokes.** State must never be carried by hue alone — keep
  the text label ("confirmed" / "aborted" / "unknown") next to every colour
  chip, so it survives both themes and colour blindness.
- Chart gridlines, axis labels, table zebra striping, focus rings, and the
  code-block background all need light-mode values. These are what generators
  usually forget, and they're what makes light mode look half-finished.
- `<meta name="theme-color">` for both schemes.

### 6. Technical notes

- Plain HTML/CSS/JS, no framework, no build step. It deploys as static files
  and must also work opened straight off disk over `file://` — so internal
  links keep explicit `.html` extensions.
- No dependencies beyond a webfont. Charts hand-rolled in SVG; do not pull in
  a charting library for six series.
- Responsive to 360px. The audit table becomes stacked cards on mobile rather
  than a horizontally scrolling grid.
- Hosting: Vercel, deploy root `clockwork-site/`, strict CSP with
  `script-src 'self'`.
- **Data must not be hand-typed.** The audit array is generated by
  `export_live.py` and spliced in by `sync_dashboard.py`;
  `python sync_dashboard.py --check` fails if the site and the log disagree.
  Hand-copying it is exactly how the numbers drifted the first time.

### 7. Real values to use

| Field | Value |
|---|---|
| Network | Base Sepolia, chain `84532` |
| Treasury | `0x55ecA5fb6EE191Df88f44b33261C0d5405392234` |
| Recipient (demo) | `0x5cb5004D84FD4dB57b00105C60235d0f52591cD5` |
| Audit entries | 14 |
| Confirmed onchain | 11 |
| Total disbursed | 0.0100 ETH |
| Aborted at simulation | 1 |
| `unknown` outcome (no status returned) | 2 |
| Entries whose outcome is literally `failed` | 0 |
| Classification tests | 13/13 passing |
| Explorer | `https://sepolia.basescan.org/tx/` |

### 8. Do NOT claim (not built)

The template's example guardrails are mostly *not* implemented here. Leaving
them on the page would be the one thing that sinks this project under
questioning, because a judge can read the repo.

- **No spend caps, balance floors, cooldowns, or approval thresholds** in the
  execution path. `preflight.py` warns on low balance at startup; it does not
  gate a transfer. Say "simulation gate + idempotency + hash-chained audit,"
  which is true, rather than a four-item guardrail list that isn't.
- **Not multi-chain, not multi-token.** Base Sepolia and native ETH only.
  `swap_needed` exists in the schema but no swap has ever executed.
- **Testnet only.** No mainnet transaction has ever been sent. Amounts are
  fractions of a testnet ETH — do not dress them up as "$96,420 payroll."
- **No audit, no compliance certification, no custody claims** beyond "the
  agent holds no signing key."
- **The CrewAI orchestration path has not been run end to end.** The shipped
  transfers went through the tool layer directly.
- **No 42 recipients.** One recipient address, three payment definitions.
