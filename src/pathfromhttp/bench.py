import json
import subprocess
import time
from pathlib import Path

from pathfromhttp.reach import TargetError, analyze, resolve_target, verdict_for


def _score(expected, verdict):
    if verdict == expected:
        return "correct"
    if expected == "REACHABLE" and verdict == "LIKELY_REACHABLE":
        return "correct"
    if verdict == "UNKNOWN":
        return "abstain"
    return "wrong"


def _ensure_repo(entry, base):
    path = (base / entry["path"]).resolve()
    if path.is_dir():
        return path
    url = entry.get("url")
    if not url:
        return path
    dest = base / ".repos" / entry["name"]
    if not dest.is_dir():
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "clone", "-q", "--depth", "1", url, str(dest)],
            check=True,
        )
    sub = entry.get("subdir")
    return dest / sub if sub else dest


def run_bench(manifest_path):
    manifest_path = Path(manifest_path)
    manifest = json.loads(manifest_path.read_text())
    base = manifest_path.parent
    repos = []
    totals = {"correct": 0, "abstain": 0, "wrong": 0, "missing": 0}
    for entry in manifest["repos"]:
        root = _ensure_repo(entry, base)
        start = time.perf_counter()
        analysis = analyze(root)
        elapsed = time.perf_counter() - start
        results = []
        for t in entry["targets"]:
            try:
                target = resolve_target(analysis["graph"], t["target"])
            except TargetError:
                results.append({**t, "verdict": "MISSING", "score": "missing"})
                totals["missing"] += 1
                continue
            verdict = verdict_for(analysis, target)["verdict"]
            score = _score(t["expected"], verdict)
            totals[score] += 1
            results.append({**t, "verdict": verdict, "score": score})
        repos.append({
            "name": entry["name"],
            "functions": len(analysis["graph"].functions),
            "entry_points": len(analysis["entries"]),
            "reachable": len(analysis["visited"]),
            "unknown": len(set(analysis["graph"].functions) - analysis["visited_loose"]),
            "unresolved_sites": len(analysis["unresolved"]),
            "skipped_files": len(analysis["skipped_files"]),
            "seconds": round(elapsed, 2),
            "results": results,
        })
    return {"repos": repos, "totals": totals}


def render_bench_text(result):
    lines = []
    for repo in result["repos"]:
        lines.append(
            f"{repo['name']}: {repo['functions']} functions, "
            f"{repo['entry_points']} entry points, {repo['reachable']} reachable, "
            f"{repo['unknown']} unknown, {repo['unresolved_sites']} unresolved sites, "
            f"{repo['seconds']}s"
        )
        for r in repo["results"]:
            mark = {"correct": "ok", "abstain": "abstain", "wrong": "WRONG",
                    "missing": "MISSING"}[r["score"]]
            lines.append(
                f"  [{mark}] {r['target']}: expected {r['expected']}, got {r['verdict']}"
            )
    t = result["totals"]
    lines.append(
        f"total: {t['correct']} correct, {t['abstain']} abstain, "
        f"{t['wrong']} confidently wrong, {t['missing']} missing"
    )
    return "\n".join(lines)
