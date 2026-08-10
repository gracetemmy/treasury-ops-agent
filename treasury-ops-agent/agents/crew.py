"""
Three-agent crew for one due payment:

1. Readiness Checker  - confirms a wallet integration exists and the
                         treasury has funds before anything is attempted
2. Treasury Executor  - swaps (if needed) and executes the disbursement via KeeperHub
3. Compliance Auditor - confirms the audit trail entry is complete and flags anomalies

Kept deliberately simple (sequential process, narrow tool sets per agent)
so the demo is predictable during a live pitch rather than depending on
open-ended LLM improvisation.
"""
import os

from crewai import Agent, Task, Crew, Process

from tools.keeperhub_tools import (
    check_wallet_ready,
    discover_protocol_actions,
    execute_payment,
    swap_to_stable,
)

# Free tier via Google AI Studio (aistudio.google.com) - reads GEMINI_API_KEY
# from the environment. Override the model in .env if gemini-2.0-flash isn't
# available on your account.
LLM_MODEL = os.environ.get("GEMINI_MODEL", "gemini/gemini-2.0-flash")

readiness_agent = Agent(
    role="KeeperHub Readiness Checker",
    goal="Confirm a wallet integration exists before any execution is attempted.",
    backstory=(
        "You never let the executor guess. You call check_wallet_ready first, "
        "and report clearly whether it's safe to proceed."
    ),
    tools=[check_wallet_ready, discover_protocol_actions],
    llm=LLM_MODEL,
    verbose=True,
)

treasury_execution_agent = Agent(
    role="Treasury Disbursement Executor",
    goal=(
        "Execute the due payment through KeeperHub reliably: swap to the "
        "payout token first if the payment requires it, then execute the "
        "transfer."
    ),
    backstory=(
        "You are responsible for actually moving treasury funds. You always "
        "use KeeperHub's execution layer rather than signing transactions "
        "yourself, and you never invent a transaction hash - only what "
        "execute_payment/swap_to_stable actually returns counts."
    ),
    tools=[execute_payment, swap_to_stable],
    llm=LLM_MODEL,
    verbose=True,
)

compliance_audit_agent = Agent(
    role="Compliance & Audit Recorder",
    goal=(
        "Confirm that the disbursement produced a complete, verifiable audit "
        "trail entry and flag anything that looks incomplete or anomalous."
    ),
    backstory=(
        "You represent the DAO's governance and compliance function. You do not "
        "trust a payment happened just because an agent says so - you check that "
        "the audit log actually recorded trigger, tx, gas, and outcome."
    ),
    tools=[],
    llm=LLM_MODEL,
    verbose=True,
)


def build_crew_for_payment(payment: dict) -> Crew:
    readiness_task = Task(
        description=(
            f"Before processing payment '{payment['id']}', call check_wallet_ready "
            "to confirm a web3 wallet integration exists. Report clearly whether "
            "it's safe to proceed."
        ),
        expected_output="A readiness confirmation, or a clear list of blockers.",
        agent=readiness_agent,
    )

    execute_task_description = (
        f"Process due payment '{payment['id']}' of {payment['amount']} "
        f"(token_address={payment.get('token_address') or 'native'}) "
        f"to recipient {payment['recipient']}. "
    )
    if payment.get("swap_needed"):
        execute_task_description += (
            f"This payment requires a swap first: call swap_to_stable with "
            f"action_type='{payment['swap_action_type']}' and "
            f"params={payment['swap_params']} before executing the disbursement. "
        )
    execute_task_description += (
        "Then call execute_payment with payment_id, recipient, token_address, "
        "and amount exactly as given above - do not alter them."
    )

    execute_task = Task(
        description=execute_task_description,
        expected_output="The audit log entry produced by executing (or attempting) the payment.",
        agent=treasury_execution_agent,
        context=[readiness_task],
    )

    audit_task = Task(
        description=(
            "Review the audit log entry produced for this payment. Confirm it "
            "contains trigger, submitted_tx, gas_used, and outcome, and flag it "
            "explicitly if the outcome was not a clean success."
        ),
        expected_output="A compliance confirmation or a flagged anomaly.",
        agent=compliance_audit_agent,
        context=[execute_task],
    )

    return Crew(
        agents=[readiness_agent, treasury_execution_agent, compliance_audit_agent],
        tasks=[readiness_task, execute_task, audit_task],
        process=Process.sequential,
        verbose=True,
    )


def run_for_payment(payment: dict) -> str:
    crew = build_crew_for_payment(payment)
    return crew.kickoff()
