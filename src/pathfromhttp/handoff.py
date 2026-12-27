def render_handoff_prompt(result):
    lines = [
        "A static reachability check found the following. "
        "Fix the root cause, keep the change minimal, and add a test.",
        "",
        f"Target: {result['target']} ({result['target_location']})",
        f"Verdict: {result['verdict']}",
    ]
    if result.get("auth_level"):
        lines.append(f"Entry auth: {result['auth_level']}")
    if result.get("path"):
        lines.append("Reachable via:")
        for q, loc in zip(result["path"], result["path_locations"]):
            lines.append(f"  {q} ({loc})")
    if result.get("reason"):
        lines.append(f"Note: {result['reason']}")
    lines += [
        "",
        "Before changing code, confirm the path above is real. "
        "If the fix belongs at the entry point (auth, validation, "
        "removing the route) rather than the target, fix it there and "
        "say why. Do not weaken existing auth or tests.",
    ]
    return "\n".join(lines)
