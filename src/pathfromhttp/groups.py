import json
from collections import defaultdict
from pathlib import Path

from pathfromhttp.reach import TargetError, analyze, resolve_target, verdict_for


def group_targets(root, targets_path):
    targets = json.loads(Path(targets_path).read_text())
    if isinstance(targets, dict):
        targets = targets.get("targets", [])
    analysis = analyze(root)
    by_entry = defaultdict(list)
    by_shared = defaultdict(list)
    results = []
    for item in targets:
        if isinstance(item, str):
            item = {"target": item}
        try:
            target = resolve_target(analysis["graph"], item["target"])
        except TargetError:
            results.append({**item, "verdict": "MISSING"})
            continue
        v = verdict_for(analysis, target)
        results.append({**item, "target": target, "verdict": v["verdict"],
                        "auth_level": v["auth_level"], "path": v["path"]})
        if v["path"]:
            by_entry[v["path"][0]].append(target)
            for fn in v["path"][1:-1]:
                by_shared[fn].append(target)
    entry_groups = [
        {"entry": entry, "targets": sorted(ts),
         "auth_level": analysis["entry_auth"].get(entry)}
        for entry, ts in by_entry.items() if len(ts) > 1
    ]
    shared_groups = [
        {"shared_function": fn, "targets": sorted(set(ts))}
        for fn, ts in by_shared.items() if len(set(ts)) > 1
    ]
    entry_groups.sort(key=lambda g: -len(g["targets"]))
    shared_groups.sort(key=lambda g: -len(g["targets"]))
    return {"results": results, "entry_groups": entry_groups,
            "shared_groups": shared_groups}


def render_groups_text(result):
    lines = [f"{len(result['results'])} target(s)"]
    for r in result["results"]:
        auth = f", entry auth: {r['auth_level']}" if r.get("auth_level") else ""
        lines.append(f"  {r['target']}: {r['verdict']}{auth}")
    for g in result["entry_groups"]:
        lines.append(
            f"root cause: {len(g['targets'])} target(s) enter through "
            f"{g['entry']} (entry auth: {g['auth_level']}) - "
            f"fixing that entry point closes all of them")
    for g in result["shared_groups"]:
        lines.append(
            f"shared path: {len(g['targets'])} target(s) pass through "
            f"{g['shared_function']}")
    if not result["entry_groups"] and not result["shared_groups"]:
        lines.append("no shared entry points or path functions found")
    return "\n".join(lines)
