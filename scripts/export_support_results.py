"""Export all-time support aggregates from the configured PostgreSQL database."""
import os
import sys
from datetime import timezone
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sqlalchemy import text

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))
os.chdir(root / "backend")
from app.db.session import SessionLocal
from app.services.support_analytics import support_metrics

dest = root / "docs/results/support"
dest.mkdir(exist_ok=True)
with SessionLocal() as db:
    if db.get_bind().dialect.name != "postgresql":
        raise SystemExit("Export requires the project PostgreSQL database.")
    db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
    db.execute(text("SET LOCAL TIME ZONE 'UTC'"))
    metrics = support_metrics(db, None, None)
    revision = db.scalar(text("select version_num from alembic_version"))
    stamp = db.scalar(text("select current_timestamp")).astimezone(timezone.utc).isoformat(timespec="seconds")

charts = {
    "status": ("Complaints by current status", metrics["status"]),
    "category": ("Complaints by category", metrics["category"]),
    "submissions": ("Complaints submitted by day", metrics["submissions"]),
    "resolutions": ("Recorded resolutions by day", metrics["resolutions"]),
    "reports": ("Saved reports by creation day", metrics["reports"]),
    "notifications": ("Notification readership", metrics["notifications"]),
    "workload": ("Pending cases by anonymous reviewer", metrics["workload"]),
}
for stem, (title, values) in charts.items():
    fig, ax = plt.subplots(figsize=(9, max(4, len(values)*0.34+2)), layout="constrained")
    if any(values.values()):
        bars = ax.barh([str(k) for k in values], list(values.values()), color="#047857")
        ax.bar_label(bars, padding=3)
        ax.set_xlabel("Records")
        ax.xaxis.get_major_locator().set_params(integer=True)
    else:
        ax.axis("off")
        ax.text(0.5, 0.5, "No recorded activity", ha="center", va="center", transform=ax.transAxes)
    ax.set_title(title)
    fig.text(0.01, 0.01, f"SmartFood AI PostgreSQL · All dates through {stamp}", fontsize=8)
    for suffix in ("png", "svg"):
        fig.savefig(dest / f"{stem}.{suffix}", dpi=160)
    plt.close(fig)
heading = "## Phase 6D support activity"
summary = dest.parent / "RESULTS_SUMMARY.md"
existing = summary.read_text(encoding="utf8").partition(heading)[0].rstrip()
section = [
    heading, "",
    f"Read-only PostgreSQL snapshot at {stamp}, migration `{revision}`. All dates are UTC.",
    f"The database contains {metrics['total']} submitted complaints, {sum(metrics['reports'].values())} saved analysis reports "
    f"and {sum(metrics['notifications'].values())} in-app notifications.", "",
    "Complaint status, category and workload counts exclude drafts. Pending includes submitted, under review and additional information required. "
    "Unrecognized categories are grouped under other. Workload counts pending cases by anonymous reviewer rank, with unassigned cases separate.",
    "Daily submissions and reports use creation time. Resolution trends count audited transitions into Resolved by event date. "
    "Mean resolution time measures hours from submission to that event and is unavailable without a timed resolution. "
    "Readership uses the current read flag of stored notifications. Empty charts indicate zero recorded activity.", "",
]
for key, (title, _) in charts.items():
    section.append(f"- {title} [PNG](support/{key}.png) · [SVG](support/{key}.svg)")
summary.write_text(existing + "\n\n" + "\n".join(section) + "\n", encoding="utf8")
print(section[2], section[3])
