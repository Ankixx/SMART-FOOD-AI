"""Export Phase 6E charts from a read-only PostgreSQL snapshot, preserving prior exports."""
import json
import os
from pathlib import Path
import sys
from datetime import timezone

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sqlalchemy import text

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))
os.chdir(root / "backend")
from app.db.session import SessionLocal
from app.services.publishing_analytics import publishing_metrics

dest = root / "docs/results/publishing"
dest.mkdir(exist_ok=True)
with SessionLocal() as db:
    if db.get_bind().dialect.name != "postgresql":
        raise SystemExit("Export requires the configured PostgreSQL database.")
    db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
    db.execute(text("SET LOCAL TIME ZONE 'UTC'"))
    metrics = publishing_metrics(db)
    revision = db.scalar(text("select version_num from alembic_version"))
    stamp = db.scalar(text("select current_timestamp")).astimezone(timezone.utc).isoformat(timespec="seconds")

charts = {
    "total": ("Total application releases", {"Releases":metrics["total"]}),
    "status": ("Release status distribution", metrics["status"]),
    "file_sizes": ("APK file sizes by version", metrics["file_sizes"]),
    "history": ("Release records created by UTC day", metrics["history"]),
    "validation": ("Stored APK signature validation status", metrics["validation"]),
    "content": ("Website content publication status", metrics["content"]),
    "faq": ("FAQ publication status", metrics["faq"]),
    "downloads": ("Download activity", None),
}
for stem, (title, values) in charts.items():
    fig, ax = plt.subplots(figsize=(9, 4.5), layout="constrained")
    fig.set_facecolor("#f6f8f6")
    if values and any(values.values()):
        bars = ax.barh(list(values), list(values.values()), color="#047857")
        ax.bar_label(bars, padding=3)
        ax.set_xlabel("Bytes" if stem == "file_sizes" else "Records")
        ax.xaxis.get_major_locator().set_params(integer=True)
    else:
        ax.axis("off")
        message = "Unavailable: completed downloads are not reliably measured" if values is None else "No records available"
        if stem == "total":
            message = "0 application releases recorded"
        ax.text(.5,.5,message,ha="center",va="center",transform=ax.transAxes,fontsize=14)
    ax.set_title(title,fontsize=17,pad=18)
    fig.text(.01,.01,f"SmartFood AI · Actual PostgreSQL snapshot · {stamp}",fontsize=8)
    for suffix in ("png","svg"):
        output = dest/f"{stem}.{suffix}"
        fig.savefig(output,dpi=160)
        if suffix == "svg":
            output.write_text("\n".join(line.rstrip() for line in output.read_text(encoding="utf8").splitlines())+"\n",encoding="utf8")
    plt.close(fig)

(dest/"snapshot.json").write_text(json.dumps(dict(source="actual PostgreSQL aggregates; no synthetic data",at=stamp,migration=revision,metrics=metrics),indent=2)+"\n",encoding="utf8")
summary = dest.parent/"RESULTS_SUMMARY.md"
start, end = "<!-- phase6e-start -->", "<!-- phase6e-end -->"
section = [start, "## Phase 6E release and website content", "",
           f"Actual, all-time PostgreSQL snapshot at {stamp}; migration `{revision}`. No synthetic application statistics.",
           f"Stored releases: **{metrics['total']}**. Website entries: **{sum(metrics['content'].values())}**. FAQs: **{sum(metrics['faq'].values())}**.", "",
           "Release history counts record creation by UTC date. Sizes count stored APK bytes, excluding missing files. "
           "Signature counts report stored verification outcomes, not production approval. Content/FAQ publication counts reflect public snapshots; "
           "an entry with a draft edit and an older public snapshot counts as published. Download activity is unavailable, not zero. "
           "Empty plots show the absence of stored records. No APK or CMS fixtures were inserted into the live database.", ""]
section += [f"- {title}: [PNG](publishing/{stem}.png) · [SVG](publishing/{stem}.svg)" for stem,(title,_) in charts.items()]
section += ["", "Machine-readable snapshot: [snapshot.json](publishing/snapshot.json).", end]
existing = summary.read_text(encoding="utf8")
if start in existing and end in existing:
    before, rest = existing.split(start,1)
    _, after = rest.split(end,1)
    existing = before.rstrip()+"\n\n"+"\n".join(section)+after
else:
    existing = existing.rstrip()+"\n\n"+"\n".join(section)+"\n"
summary.write_text(existing,encoding="utf8")
print(f"Exported {len(charts)} PNG/SVG pairs; actual releases={metrics['total']}; migration={revision}.")
