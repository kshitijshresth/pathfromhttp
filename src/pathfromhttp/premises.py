import re
from collections import defaultdict

from pathfromhttp.reach import analyze

CALLBACK_NAMES = {
    "func", "fn", "callback", "callable", "handler", "constructor",
    "on_progress", "before_transcribe", "extractor", "dest", "create",
    "write", "aggregate", "publisher", "method", "strategy_class",
    "parser_class", "CompilerClass", "ScraperClass", "create_model",
}


def _classify(call):
    head = call.split("(")[0].strip()
    if head.startswith(("self.", "cls.")) and head.count(".") == 1:
        return "instance-attribute", head
    if "." not in head and "[" not in head:
        return "callback-parameter", head
    if head.endswith(".op") or head.startswith(("logger.", "logging.")):
        return "external-looking", head
    if "[" in head:
        return "dynamic-dispatch", re.sub(r"\[.*\]", "[...]", head)
    return "unknown-receiver", head


_QUESTIONS = {
    "instance-attribute": (
        "Is {head} ever assigned a project function or class, "
        "rather than an external/library callable?"
    ),
    "callback-parameter": (
        "Can {head} ever be a project function passed in by a caller, "
        "rather than only external or builtin callables?"
    ),
    "external-looking": (
        "Is {head} purely an external/library call that never "
        "dispatches into project code?"
    ),
    "dynamic-dispatch": (
        "Can {head} ever resolve to project code beyond the "
        "statically visible target?"
    ),
    "unknown-receiver": (
        "Can {head} ever dispatch into project code, rather than "
        "only external/library code?"
    ),
}


def premises(root, answers=None):
    answers = answers or {}
    analysis = analyze(root)
    graph = analysis["graph"]
    unknown_functions = sorted(set(graph.functions) - analysis["visited_loose"])
    groups = defaultdict(list)
    answered_sites = 0
    for site in analysis["unresolved"]:
        kind, head = _classify(site["call"])
        if answers.get(head) in ("external", True):
            answered_sites += 1
            continue
        groups[(kind, head)].append(site)

    questions = []
    for (kind, head), sites in groups.items():
        questions.append({
            "kind": kind,
            "call": head,
            "question": _QUESTIONS[kind].format(head=head),
            "sites": len(sites),
            "locations": [s["location"] for s in sites[:5]],
            "blocked_functions": len(unknown_functions),
        })
    skipped_answered = answers.get("unparsed-files") in ("external", True)
    if analysis["skipped_files"] and not skipped_answered:
        questions.append({
            "kind": "unparsed-files",
            "call": None,
            "question": (
                "These files could not be parsed with this Python version. "
                "Re-run with a newer Python, or confirm they contain no "
                "entry points or call targets."
            ),
            "sites": len(analysis["skipped_files"]),
            "locations": analysis["skipped_files"][:5],
            "blocked_functions": len(unknown_functions),
        })
    questions.sort(key=lambda q: (-q["sites"], q["kind"], q["call"] or ""))

    return {
        "functions": len(graph.functions),
        "entry_points": len(analysis["entries"]),
        "reachable": len(analysis["visited"]),
        "likely_reachable": len(analysis["visited_loose"]) - len(analysis["visited"]),
        "unknown": len(unknown_functions),
        "unresolved_sites": len(analysis["unresolved"]),
        "ambiguous_sites": len(analysis["ambiguous"]),
        "skipped_files": len(analysis["skipped_files"]),
        "questions": questions,
        "answered_sites": answered_sites,
        "remaining_blockers": sum(len(v) for v in groups.values())
        + (0 if skipped_answered else len(analysis["skipped_files"])),
        "not_reachable_now": len(unknown_functions)
        if not groups and (skipped_answered or not analysis["skipped_files"])
        else 0,
    }


def render_premises_text(result):
    lines = [
        f"{result['functions']} function(s), {result['entry_points']} entry point(s): "
        f"{result['reachable']} reachable, {result['likely_reachable']} likely, "
        f"{result['unknown']} unknown.",
        f"{result['unresolved_sites']} unresolved call site(s) and "
        f"{result['skipped_files']} unparsed file(s) block every NOT_REACHABLE verdict.",
        "",
        "Answer these in order. Each answer removes one blocker group; "
        "when none remain, unknown functions become NOT_REACHABLE.",
        "",
    ]
    if result.get("answered_sites"):
        lines.insert(2, f"Answers removed {result['answered_sites']} blocker site(s); "
                        f"{result['remaining_blockers']} remain.")
    if result.get("not_reachable_now"):
        lines.insert(2, f"All blockers answered: {result['not_reachable_now']} "
                        f"unknown function(s) are now NOT_REACHABLE.")
    for i, q in enumerate(result["questions"], 1):
        lines.append(f"{i}. [{q['kind']}] {q['sites']} site(s)")
        lines.append(f"   {q['question']}")
        for loc in q["locations"]:
            lines.append(f"   {loc}")
    return "\n".join(lines)
