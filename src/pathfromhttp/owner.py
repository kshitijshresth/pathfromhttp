import subprocess
from collections import Counter
from pathlib import Path

from pathfromhttp.reach import analyze, resolve_target, verdict_for


def _git(root, *args):
    try:
        out = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True, text=True, timeout=30,
        )
        return out.stdout if out.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _codeowners(root, rel_path):
    for candidate in ("CODEOWNERS", ".github/CODEOWNERS", "docs/CODEOWNERS"):
        f = Path(root) / candidate
        if not f.exists():
            continue
        owners = []
        for line in f.read_text(errors="ignore").splitlines():
            parts = line.split()
            if len(parts) >= 2 and not line.startswith("#"):
                pattern = parts[0].lstrip("/")
                if rel_path.startswith(pattern.rstrip("*")) or pattern in ("*", "/*"):
                    owners = parts[1:]
        if owners:
            return owners
    return []


def owner(root, target):
    root = Path(root)
    analysis = analyze(root)
    target = resolve_target(analysis["graph"], target)
    v = verdict_for(analysis, target)
    location = v["target_location"]
    rel_path = location.rsplit(":", 1)[0]
    log = _git(root, "log", "--format=%an <%ae>", "--", rel_path)
    authors = Counter(a for a in log.splitlines() if a)
    entry = v["path"][0] if v["path"] else None
    entry_location = v["path_locations"][0] if v["path"] else None
    entry_authors = Counter()
    if entry_location:
        entry_path = entry_location.rsplit(":", 1)[0]
        entry_log = _git(root, "log", "--format=%an <%ae>", "--", entry_path)
        entry_authors = Counter(a for a in entry_log.splitlines() if a)
    return {
        "target": target,
        "location": location,
        "verdict": v["verdict"],
        "auth_level": v["auth_level"],
        "codeowners": _codeowners(root, rel_path),
        "top_authors": authors.most_common(3),
        "entry": entry,
        "entry_top_authors": entry_authors.most_common(3),
    }


def render_owner_text(result):
    lines = [
        f"{result['target']} ({result['location']}): {result['verdict']}"
        + (f", entry auth: {result['auth_level']}" if result["auth_level"] else "")
    ]
    if result["codeowners"]:
        lines.append(f"  CODEOWNERS: {', '.join(result['codeowners'])}")
    for name, n in result["top_authors"]:
        lines.append(f"  author: {name} ({n} commit(s) to this file)")
    if result["entry"]:
        lines.append(f"  enters through: {result['entry']}")
        for name, n in result["entry_top_authors"]:
            lines.append(f"  entry author: {name} ({n} commit(s))")
    if not result["top_authors"] and not result["codeowners"]:
        lines.append("  no git history or CODEOWNERS found")
    return "\n".join(lines)
