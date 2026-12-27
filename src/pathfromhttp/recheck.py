import json
from pathlib import Path

from pathfromhttp.premises import premises
from pathfromhttp.reach import TargetError, analyze, resolve_target, verdict_for


def recheck(root, accepted_path):
    accepted = json.loads(Path(accepted_path).read_text())
    if isinstance(accepted, dict):
        accepted = accepted.get("accepted", [])
    analysis = analyze(root)
    results = []
    for item in accepted:
        if isinstance(item, str):
            item = {"target": item}
        try:
            target = resolve_target(analysis["graph"], item["target"])
        except TargetError:
            results.append({**item, "status": "MISSING",
                            "alert": "accepted target no longer exists"})
            continue
        v = verdict_for(analysis, target)
        expected = item.get("expected_verdict", "NOT_REACHABLE")
        max_auth = item.get("max_auth")
        alert = None
        if v["verdict"] != expected and v["verdict"] in (
                "REACHABLE", "LIKELY_REACHABLE"):
            alert = (f"accepted as {expected}, now {v['verdict']}"
                     + (f" via {v['path'][0]}" if v["path"] else ""))
        elif max_auth and v["auth_level"] != max_auth and v["path"]:
            from pathfromhttp.auth import LEVELS
            if LEVELS.get(v["auth_level"], 0) < LEVELS.get(max_auth, 0):
                alert = (f"entry auth weakened: {v['auth_level']} "
                         f"below accepted {max_auth}")
        results.append({**item, "target": target, "verdict": v["verdict"],
                        "auth_level": v["auth_level"], "path": v["path"],
                        "status": "ALERT" if alert else "holds",
                        "alert": alert})
    return {"results": results,
            "alerts": sum(1 for r in results if r["status"] == "ALERT")}


def render_recheck_text(result):
    lines = []
    for r in result["results"]:
        note = f" ({r['note']})" if r.get("note") else ""
        lines.append(f"{r['target']}: {r.get('verdict', r['status'])}{note}")
        if r.get("alert"):
            lines.append(f"  ALERT: {r['alert']}")
            if r.get("path"):
                lines.append("  path: " + " -> ".join(r["path"]))
    lines.append(f"{result['alerts']} accepted risk(s) no longer hold")
    return "\n".join(lines)
