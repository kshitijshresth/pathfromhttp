import ast

from pathfromhttp.entrypoints import iter_py_files, module_name, parse_source
from pathfromhttp.reach import analyze, verdict_for


def _import_aliases(tree):
    aliases = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                aliases[a.asname or a.name.split(".")[0]] = a.name
        elif isinstance(node, ast.ImportFrom) and node.module:
            for a in node.names:
                aliases[a.asname or a.name] = f"{node.module}.{a.name}"
    return aliases


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return None


def find_call_sites(root, symbol):
    sites = []
    for path in iter_py_files(root):
        try:
            tree = parse_source(path)
        except (SyntaxError, UnicodeDecodeError):
            continue
        aliases = _import_aliases(tree)
        mod = module_name(root, path)

        def visit(node, prefix):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, ast.ClassDef):
                    visit(child, f"{prefix}{child.name}.")
                elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    visit(child, f"{prefix}{child.name}.")
                else:
                    if isinstance(child, ast.Call):
                        dotted = _dotted(child.func)
                        if dotted:
                            head, _, rest = dotted.partition(".")
                            resolved = aliases.get(head, head)
                            full = f"{resolved}.{rest}" if rest else resolved
                            if full == symbol or full.startswith(symbol + "."):
                                sites.append({
                                    "function": f"{mod}.{prefix}".rstrip("."),
                                    "location": f"{path.relative_to(root)}:{child.lineno}",
                                    "call": dotted,
                                })
                    visit(child, prefix)

        visit(tree, "")
    return sites


def deps(root, symbol):
    analysis = analyze(root)
    results = []
    for site in find_call_sites(root, symbol):
        fn = site["function"]
        if fn in analysis["graph"].functions:
            v = verdict_for(analysis, fn)
            results.append({**site, "verdict": v["verdict"],
                            "auth_level": v["auth_level"], "path": v["path"]})
        else:
            results.append({**site, "verdict": "UNKNOWN", "auth_level": None,
                            "path": None})
    return {"symbol": symbol, "sites": results}


def render_deps_text(result):
    lines = [f"{result['symbol']}: {len(result['sites'])} call site(s)"]
    for s in result["sites"]:
        auth = f", entry auth: {s['auth_level']}" if s["auth_level"] else ""
        lines.append(f"  {s['location']} in {s['function']}: {s['verdict']}{auth}")
        if s["path"]:
            lines.append("    path: " + " -> ".join(s["path"]))
    return "\n".join(lines)
