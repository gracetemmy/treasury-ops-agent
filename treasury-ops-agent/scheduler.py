"""
Loads config/payment_schedule.yaml, figures out which payments are due,
and kicks off the crew for each one. Also supports forcing a single
payment to run immediately, which is what you want for a live pitch demo.

Usage:
  python scheduler.py --once        # run whatever is due right now, then exit
  python scheduler.py --force <id>  # force one payment to run now regardless of due date
  python scheduler.py --daemon      # check for due payments once a day, forever
"""
import argparse
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

import yaml
from dotenv import load_dotenv
from apscheduler.schedulers.blocking import BlockingScheduler

from agents.crew import run_for_payment

load_dotenv()

CONFIG_PATH = Path(__file__).parent / "config" / "payment_schedule.yaml"
STATE_PATH = Path(__file__).parent / "audit" / "schedule_state.json"


def load_payments() -> list[dict]:
    with open(CONFIG_PATH) as f:
        return yaml.safe_load(f)["payments"]


def load_state() -> dict:
    if not STATE_PATH.exists():
        return {}
    with open(STATE_PATH) as f:
        return json.load(f)


def save_state(state: dict) -> None:
    with open(STATE_PATH, "w") as f:
        json.dump(state, f, indent=2)


def is_due(payment: dict, state: dict) -> bool:
    last_run = state.get(payment["id"])
    if last_run is None:
        return True
    last_run_dt = datetime.fromisoformat(last_run)
    next_due = last_run_dt + timedelta(days=payment["frequency_days"])
    return datetime.now(timezone.utc) >= next_due


def run_due_payments() -> None:
    payments = load_payments()
    state = load_state()

    due = [p for p in payments if is_due(p, state)]
    if not due:
        print("No payments due.")
        return

    for payment in due:
        print(f"--- Running crew for due payment: {payment['id']} ---")
        run_for_payment(payment)
        state[payment["id"]] = datetime.now(timezone.utc).isoformat()
        save_state(state)


def force_run(payment_id: str) -> None:
    payments = load_payments()
    match = next((p for p in payments if p["id"] == payment_id), None)
    if not match:
        raise SystemExit(f"No payment with id '{payment_id}' in {CONFIG_PATH}")

    print(f"--- Forcing crew run for payment: {payment_id} ---")
    run_for_payment(match)

    state = load_state()
    state[payment_id] = datetime.now(timezone.utc).isoformat()
    save_state(state)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--once", action="store_true", help="Run due payments once, then exit")
    group.add_argument("--force", metavar="PAYMENT_ID", help="Force one payment to run now")
    group.add_argument("--daemon", action="store_true", help="Check for due payments once a day, forever")
    args = parser.parse_args()

    if args.once:
        run_due_payments()
    elif args.force:
        force_run(args.force)
    elif args.daemon:
        sched = BlockingScheduler()
        sched.add_job(run_due_payments, "interval", days=1, next_run_time=datetime.now())
        print("Scheduler running, checking for due payments once a day. Ctrl+C to stop.")
        sched.start()
