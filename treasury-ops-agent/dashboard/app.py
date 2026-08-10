"""
Live dashboard: shows the audit trail (trigger -> simulation -> tx -> gas ->
outcome -> timestamp) as it's written, plus a chain-verification indicator
and a CSV export - this is the compliance-grade record the pitch leans on.
"""
import os
import re
import sys
from pathlib import Path

import yaml
from flask import Flask, jsonify, render_template, send_file

sys.path.insert(0, str(Path(__file__).parent.parent))
from audit import audit_log  # noqa: E402

app = Flask(__name__)

ROOT = Path(__file__).parent.parent
SCHEDULE_PATH = ROOT / "config" / "payment_schedule.yaml"
TX_HASH_RE = re.compile(r"^0x[0-9a-fA-F]{64}$")


def _payment_amounts() -> dict:
    """payment_id -> amount, read fresh from the schedule.

    Read per-request rather than cached at import so editing the schedule
    doesn't require restarting the dashboard mid-demo.
    """
    try:
        payments = yaml.safe_load(SCHEDULE_PATH.read_text())["payments"]
        return {p["id"]: float(p["amount"]) for p in payments}
    except Exception:  # noqa: BLE001 - a bad schedule must not 500 the dashboard
        return {}


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/audit")
def api_audit():
    entries = list(reversed(audit_log.read_all()))
    amounts = _payment_amounts()

    # Only count entries that actually settled AND carry a real tx hash -
    # never an execution_id or a simulated/aborted run, or the headline
    # figure would overstate what really moved onchain.
    total = 0.0
    for e in entries:
        trigger = e.get("trigger") or ""
        if e.get("outcome") != "completed":
            continue
        if not trigger.startswith("scheduled_payment:"):
            continue
        if not TX_HASH_RE.match(str(e.get("submitted_tx") or "")):
            continue
        total += amounts.get(trigger.split(":", 1)[1], 0.0)

    return jsonify({
        "entries": entries,
        "chain_valid": audit_log.verify_chain(),
        "total_disbursed": round(total, 8),
    })


@app.route("/export/csv")
def export_csv():
    out_path = Path(__file__).parent.parent / "audit" / "audit_export.csv"
    audit_log.export_csv(str(out_path))
    return send_file(out_path, as_attachment=True, download_name="treasury_audit_trail.csv")


if __name__ == "__main__":
    port = int(os.environ.get("DASHBOARD_PORT", 5000))
    app.run(debug=True, port=port)
