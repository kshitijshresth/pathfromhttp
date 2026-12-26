import json
from collections import deque
from pathlib import Path

from pathfromhttp.auth import LEVELS
from pathfromhttp.reach import TargetError, analyze, resolve_target, verdict_for


def _base_reachable(root, base):
    path = Path(root) / ".reach" / base / "graph.json"
    if not path.exists():
        raise FileNotFoundError(f"snapshot not found: {path}")
    data = json.loads(path.read_text())
    parent = {e: None for e in data["entry_points"]}
    queue = deque(data["entry_points"])
    while queue:
        fn = queue.popleft()
        for callee in data["graph"]["edges"].get(fn, []):
            if callee not in parent:
                parent[callee] = fn
                queue.append(callee)
    return set(parent)


def guard(root, watchlist_path, base=None):
    watchlist = json.loads(Path(watchlist_path).read_text())
    if isinstance(watchlist, dict):
        watchlist = watchlist.get("watch", [])
    analysis = analyze(root)
    base_reachable = _base_reachable(root, base) if base else None
    results = []
    for item in watchlist:
        if isinstance(item, str):
            item = {"target": item}
        try:
            target = resolve_target(analysis["graph"], item["target"])
        except TargetError:
            results.append({**item, "verdict": "MISSING", "alerts": ["watched function not found"]})
            continue
        v = verdict_for(analysis, target)
        alerts = []
        reachable = v["verdict"] in ("REACHABLE", "LIKELY_REACHABLE")
        if reachable and base_reachable is not None and target not in base_reachable:
            alerts.append("newly reachable since base snapshot")
        if reachable and base_reachable is None:
            alerts.append("reachable from HTTP")
        max_auth = item.get("max_auth")
        if reachable and max_auth and LEVELS.get(v["auth_level"], 0) < LEVELS.get(max_auth, 0):
            alerts.append(f"entry auth '{v['auth_level']}' weaker than required '{max_auth}'")
        results.append({
            **item,
            "target": target,
            "verdict": v["verdict"],
            "auth_level": v["auth_level"],
            "path": v["path"],
            "alerts": alerts,
        })
    return {"results": results, "alerts": sum(len(r["alerts"]) for r in results)}


def render_guard_text(result):
    lines = []
    for r in result["results"]:
        auth = f", entry auth: {r['auth_level']}" if r.get("auth_level") else ""
        note = f" ({r['note']})" if r.get("note") else ""
        lines.append(f"{r['target']}: {r['verdict']}{auth}{note}")
        for alert in r["alerts"]:
            lines.append(f"  ALERT: {alert}")
        if r["alerts"] and r.get("path"):
            lines.append("  path: " + " -> ".join(r["path"]))
    lines.append(f"{result['alerts']} alert(s)")
    return "\n".join(lines)
