from __future__ import annotations
import json
from pathlib import Path

def compare_runs(baseline: str | Path, candidate: str | Path) -> dict:
    b=json.loads((Path(baseline)/"combined_metrics.json").read_text()); c=json.loads((Path(candidate)/"combined_metrics.json").read_text())
    out={"newly_failed":[],"resolved":[],"availability_changes":[]}
    for member in set(b)|set(c):
        old=b.get(member,{}); new=c.get(member,{})
        if old.get("availability") != new.get("availability"): out["availability_changes"].append(member)
        old_fail={x["case_id"] for x in old.get("cases",[]) if x["status"] in {"fail","error"}}
        new_fail={x["case_id"] for x in new.get("cases",[]) if x["status"] in {"fail","error"}}
        out["newly_failed"] += [f"{member}:{x}" for x in new_fail-old_fail]; out["resolved"] += [f"{member}:{x}" for x in old_fail-new_fail]
    return out


