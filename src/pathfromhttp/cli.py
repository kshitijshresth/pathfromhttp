import argparse
import json
import sys
from pathlib import Path

from pathfromhttp.callgraph import build_call_graph
from pathfromhttp.entrypoints import find_entry_points
from pathfromhttp.locate import locate
from pathfromhttp.reach import TargetError, check_reachability, collect_entry_points, render_text, analyze
from pathfromhttp.triage import triage, SarifError, render_triage_text
from pathfromhttp.premises import premises, render_premises_text
from pathfromhttp.bench import run_bench, render_bench_text
from pathfromhttp.guard import guard, render_guard_text
from pathfromhttp.deps import deps, render_deps_text
from pathfromhttp.recall import recall, render_recall_text
from pathfromhttp.cleanup import cleanup, render_cleanup_text
from pathfromhttp.handoff import render_handoff_prompt
from pathfromhttp.groups import group_targets, render_groups_text
from pathfromhttp.owner import owner, render_owner_text
from pathfromhttp.recheck import recheck, render_recheck_text

EXIT_CODES = {"NOT_REACHABLE": 0, "REACHABLE": 1, "LIKELY_REACHABLE": 1, "UNKNOWN": 2}


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="pathfromhttp",
        description="Can this code be reached from an external HTTP endpoint?",
        epilog="exit codes for check: 0 NOT_REACHABLE, 1 REACHABLE or LIKELY_REACHABLE, 2 UNKNOWN, 3 error",
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="check if a target function is reachable")
    c.add_argument("repo")
    c.add_argument("--target", required=True)
    c.add_argument("--json", action="store_true", help="print machine-readable output")
    c.add_argument("--prompt", action="store_true", help="print a fix prompt for a coding agent")
    e = sub.add_parser("entrypoints", help="list detected HTTP entry points")
    e.add_argument("repo")
    g = sub.add_parser("callgraph", help="dump the call graph as JSON")
    g.add_argument("repo")
    l = sub.add_parser("locate", help="map a file:line to the function that contains it")
    l.add_argument("repo")
    l.add_argument("location")
    l.add_argument("--json", action="store_true")
    t = sub.add_parser("triage", help="reachability verdicts for the findings in a SARIF file")
    t.add_argument("repo")
    t.add_argument("sarif")
    t.add_argument("--json", action="store_true")
    t.add_argument("--fail-on-reachable", action="store_true")
    pr = sub.add_parser("premises", help="group UNKNOWN blockers into answerable questions")
    pr.add_argument("repo")
    pr.add_argument("--answers", help="JSON file mapping call heads to 'external'")
    pr.add_argument("--json", action="store_true")
    b = sub.add_parser("bench", help="score verdicts against a golden manifest")
    b.add_argument("manifest")
    b.add_argument("--json", action="store_true")
    gd = sub.add_parser("guard", help="alert when watched functions become reachable")
    gd.add_argument("repo")
    gd.add_argument("watchlist")
    gd.add_argument("--base", help="snapshot name to compare against")
    gd.add_argument("--json", action="store_true")
    dp = sub.add_parser("deps", help="reachability of calls to an external symbol")
    dp.add_argument("repo")
    dp.add_argument("symbol")
    dp.add_argument("--json", action="store_true")
    rc = sub.add_parser("recall", help="entry-point coverage vs registration sites")
    rc.add_argument("repo")
    rc.add_argument("--json", action="store_true")
    cl = sub.add_parser("cleanup", help="declared packages never imported, and duplicates")
    cl.add_argument("repo")
    cl.add_argument("--json", action="store_true")
    gr = sub.add_parser("group", help="group targets by shared entry point")
    gr.add_argument("repo")
    gr.add_argument("targets")
    gr.add_argument("--json", action="store_true")
    ow = sub.add_parser("owner", help="who owns a reachable target")
    ow.add_argument("repo")
    ow.add_argument("--target", required=True)
    ow.add_argument("--json", action="store_true")
    rk = sub.add_parser("recheck", help="recheck accepted risks against current code")
    rk.add_argument("repo")
    rk.add_argument("accepted")
    rk.add_argument("--json", action="store_true")

    # New reach subcommands
    reach = sub.add_parser("reach", help="Git-history-aware analysis")
    reach_sub = reach.add_subparsers(dest="reach_cmd", required=True)
    ra = reach_sub.add_parser("analyze", help="analyze and save snapshot")
    ra.add_argument("repo")
    ra.add_argument("--save", required=True, help="snapshot name")
    rd = reach_sub.add_parser("diff", help="diff two snapshots")
    rd.add_argument("repo")
    rd.add_argument("snapshot_a")
    rd.add_argument("snapshot_b")
    args = p.parse_args(argv)

    if args.cmd == "bench":
        result = run_bench(args.manifest)
        print(json.dumps(result, indent=2) if args.json else render_bench_text(result))
        return 1 if result["totals"]["wrong"] or result["totals"]["missing"] else 0
    root = Path(args.repo)
    if not root.is_dir():
        print(f"error: not a directory: {args.repo}", file=sys.stderr)
        return 3
    if args.cmd == "entrypoints":
        graph = build_call_graph(root)
        entries = collect_entry_points(root, graph)
        print(json.dumps(entries, indent=2))
        return 0
    if args.cmd == "callgraph":
        print(json.dumps(build_call_graph(root).to_dict(), indent=2))
        return 0
    if args.cmd == "locate":
        if ":" not in args.location:
            print("error: expected <path>:<line>", file=sys.stderr)
            return 3
        parts = args.location.rsplit(":", 1)
        path = parts[0]
        try:
            line = int(parts[1])
        except ValueError:
            print("error: expected <path>:<line>", file=sys.stderr)
            return 3
        if line < 1:
            print("error: expected <path>:<line>", file=sys.stderr)
            return 3
        graph = build_call_graph(root)
        qname = locate(graph, root, path, line)
        if args.json:
            result = {
                "location": args.location,
                "file": path,
                "line": line,
                "function": qname,
                "span": graph.spans.get(qname) if qname else None,
            }
            print(json.dumps(result, indent=2))
        else:
            if qname:
                print(qname)
            else:
                print(f"no function contains {args.location}", file=sys.stderr)
        return 0 if qname else 1
    if args.cmd == "triage":
        try:
            result = triage(root, args.sarif)
        except SarifError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 3
        print(json.dumps(result, indent=2) if args.json else render_triage_text(result))
        if args.fail_on_reachable:
            has_reachable = any(r["verdict"] in ("REACHABLE", "LIKELY_REACHABLE") for r in result["results"])
            return 1 if has_reachable else 0
        return 0

    if args.cmd == "recheck":
        result = recheck(root, args.accepted)
        print(json.dumps(result, indent=2) if args.json else render_recheck_text(result))
        return 1 if result["alerts"] else 0
    if args.cmd == "owner":
        try:
            result = owner(root, args.target)
        except TargetError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 3
        print(json.dumps(result, indent=2) if args.json else render_owner_text(result))
        return 0
    if args.cmd == "group":
        result = group_targets(root, args.targets)
        print(json.dumps(result, indent=2) if args.json else render_groups_text(result))
        return 0
    if args.cmd == "cleanup":
        result = cleanup(root)
        print(json.dumps(result, indent=2) if args.json else render_cleanup_text(result))
        return 0
    if args.cmd == "recall":
        result = recall(root)
        print(json.dumps(result, indent=2) if args.json else render_recall_text(result))
        return 0
    if args.cmd == "deps":
        result = deps(root, args.symbol)
        print(json.dumps(result, indent=2) if args.json else render_deps_text(result))
        return 1 if any(s["verdict"] in ("REACHABLE", "LIKELY_REACHABLE") for s in result["sites"]) else 0
    if args.cmd == "guard":
        try:
            result = guard(root, args.watchlist, base=args.base)
        except FileNotFoundError as e:
            print(f"error: {e}", file=sys.stderr)
            return 3
        print(json.dumps(result, indent=2) if args.json else render_guard_text(result))
        return 1 if result["alerts"] else 0
    if args.cmd == "premises":
        answers = json.loads(Path(args.answers).read_text()) if args.answers else None
        result = premises(root, answers=answers)
        print(json.dumps(result, indent=2) if args.json else render_premises_text(result))
        return 0
    if args.cmd == "reach":
        if args.reach_cmd == "analyze":
            graph = build_call_graph(root)
            entries = collect_entry_points(root, graph)
            snapshot_dir = root / ".reach" / args.save
            snapshot_dir.mkdir(parents=True, exist_ok=True)
            snapshot_data = {
                "graph": graph.to_dict(),
                "entry_points": entries,
            }
            snapshot_file = snapshot_dir / "graph.json"
            with open(snapshot_file, "w", encoding="utf-8") as f:
                json.dump(snapshot_data, f, indent=2)
            print(f"Snapshot saved to {snapshot_file}")
            return 0
        if args.reach_cmd == "diff":
            snapshot_a_path = root / ".reach" / args.snapshot_a / "graph.json"
            snapshot_b_path = root / ".reach" / args.snapshot_b / "graph.json"
            if not snapshot_a_path.exists():
                print(f"error: snapshot not found: {snapshot_a_path}", file=sys.stderr)
                return 3
            if not snapshot_b_path.exists():
                print(f"error: snapshot not found: {snapshot_b_path}", file=sys.stderr)
                return 3
            with open(snapshot_a_path, "r", encoding="utf-8") as f:
                snapshot_a = json.load(f)
            with open(snapshot_b_path, "r", encoding="utf-8") as f:
                snapshot_b = json.load(f)

            # Build content_hash -> list of function_ids mapping for rename detection (handle collisions)
            a_content_to_ids = {}
            for k, v in snapshot_a["graph"]["identities"].items():
                a_content_to_ids.setdefault(v["content_hash"], []).append(k)
            b_content_to_ids = {}
            for k, v in snapshot_b["graph"]["identities"].items():
                b_content_to_ids.setdefault(v["content_hash"], []).append(k)

            # Reconstruct parent_precise maps from saved graphs to compute reachability
            def build_parent_map(graph_data, entries):
                parent = {e: None for e in entries}
                queue = list(entries)
                while queue:
                    fn = queue.pop(0)
                    for callee in graph_data["edges"].get(fn, []):
                        if callee not in parent:
                            parent[callee] = fn
                            queue.append(callee)
                return parent

            a_parent = build_parent_map(snapshot_a["graph"], snapshot_a["entry_points"])
            b_parent = build_parent_map(snapshot_b["graph"], snapshot_b["entry_points"])

            # Compute reachability for each function
            a_verdicts = {}
            for qname in snapshot_a["graph"]["functions"]:
                a_verdicts[qname] = "REACHABLE" if qname in a_parent else "NOT_REACHABLE"

            b_verdicts = {}
            for qname in snapshot_b["graph"]["functions"]:
                b_verdicts[qname] = "REACHABLE" if qname in b_parent else "NOT_REACHABLE"

            # Collect all function names
            all_qnames = set(snapshot_a["graph"]["functions"].keys()) | set(snapshot_b["graph"]["functions"].keys())

            results = []
            for qname in sorted(all_qnames):
                in_a = qname in snapshot_a["graph"]["functions"]
                in_b = qname in snapshot_b["graph"]["functions"]

                if not in_a:
                    results.append({"name": qname, "status": "ADDED"})
                elif not in_b:
                    results.append({"name": qname, "status": "REMOVED"})
                else:
                    a_id = snapshot_a["graph"]["identities"][qname]
                    b_id = snapshot_b["graph"]["identities"][qname]

                    if a_id["function_id"] == b_id["function_id"]:
                        if a_id["content_hash"] == b_id["content_hash"]:
                            status = "UNCHANGED"  # Will potentially change to REACHABILITY_CHANGED below
                        else:
                            status = "CONTENT_CHANGED"
                    else:
                        # Check if content matches another function (rename/move)
                        # Only treat as rename if: old ID absent from new AND new ID absent from old
                        a_func_id = a_id["function_id"]
                        b_func_id = b_id["function_id"]
                        a_content_hash = a_id["content_hash"]
                        b_content_hash = b_id["content_hash"]

                        # Check if there's a collision (multiple functions with same content_hash)
                        if a_content_hash in b_content_to_ids:
                            candidates = b_content_to_ids[a_content_hash]
                            if len(candidates) > 1:
                                status = "AMBIGUOUS_MATCH (multiple candidates with same content_hash)"
                            elif a_func_id not in snapshot_b["graph"]["identities"] and b_func_id not in snapshot_a["graph"]["identities"]:
                                status = f"RENAMED_OR_MOVED (now: {candidates[0]})"
                            else:
                                status = "REPLACED"
                        elif b_content_hash in a_content_to_ids:
                            candidates = a_content_to_ids[b_content_hash]
                            if len(candidates) > 1:
                                status = "AMBIGUOUS_MATCH (multiple candidates with same content_hash)"
                            elif b_func_id not in snapshot_a["graph"]["identities"] and a_func_id not in snapshot_b["graph"]["identities"]:
                                status = f"RENAMED_OR_MOVED (was: {candidates[0]})"
                            else:
                                status = "REPLACED"
                        else:
                            status = "REPLACED"

                    # Check reachability change
                    reachability_changed = a_verdicts.get(qname) != b_verdicts.get(qname)
                    result = {"name": qname, "status": status}
                    if reachability_changed:
                        result["reachability"] = f"{a_verdicts.get(qname, 'N/A')} -> {b_verdicts.get(qname, 'N/A')}"
                        # If content is stable but reachability changed, use REACHABILITY_CHANGED label
                        if status == "UNCHANGED":
                            result["status"] = "REACHABILITY_CHANGED"
                    results.append(result)

            # Print results
            for r in results:
                line = f"[{r['status']}] {r['name']}"
                if "reachability" in r:
                    line += f" (reachability: {r['reachability']})"
                print(line)
            return 0
    try:
        result = check_reachability(root, args.target)
    except TargetError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    print(json.dumps(result, indent=2) if args.json else render_handoff_prompt(result) if args.prompt else render_text(result))
    return EXIT_CODES[result["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
