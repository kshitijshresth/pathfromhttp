import ast
from pathlib import Path
from collections import Counter

from pathfromhttp.entrypoints import (
    find_entry_points, iter_py_files, parse_source,
)

ROUTE_ATTRS = {"get", "post", "put", "patch", "delete", "route",
               "api_route", "websocket", "add_url_rule", "add_api_route"}
URL_FUNCS = {"path", "re_path", "url"}


def _decorator_tail(dec):
    node = dec.func if isinstance(dec, ast.Call) else dec
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


def registration_sites(root):
    root = Path(root)
    counts = Counter()
    for path in iter_py_files(root):
        try:
            tree = parse_source(path)
        except (SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for dec in node.decorator_list:
                    tail = _decorator_tail(dec)
                    last = tail.rsplit(".", 1)[-1]
                    if last in ROUTE_ATTRS:
                        counts["route_decorator"] += 1
                    elif last in ("api_view", "action"):
                        counts["drf_decorator"] += 1
                    elif "register" in last:
                        counts[f"register_decorator:{last}"] += 1
                if node.name.startswith("resolve_") or node.name in (
                        "mutate", "perform_mutation"):
                    counts["graphql_resolver"] += 1
                if node.name.startswith("validate_"):
                    counts["validate_method"] += 1
            elif isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Name) and func.id in URL_FUNCS:
                    counts["django_url"] += 1
                elif isinstance(func, ast.Attribute) and func.attr == "register":
                    recv = func.value
                    if isinstance(recv, ast.Name) and "router" in recv.id:
                        counts["router_register"] += 1
                elif isinstance(func, ast.Attribute) and func.attr in (
                        "add_url_rule", "add_api_route"):
                    counts["route_registration_call"] += 1
    return counts


def recall(root):
    root = Path(root)
    sites = registration_sites(root)
    entries = find_entry_points(root)
    total_sites = sum(sites.values())
    return {
        "registration_sites": dict(sites),
        "total_sites": total_sites,
        "entry_points": len(entries),
        "ratio": round(len(entries) / total_sites, 2) if total_sites else None,
    }


def render_recall_text(result):
    lines = [f"registration sites: {result['total_sites']}"]
    for kind, n in sorted(result["registration_sites"].items(),
                          key=lambda kv: -kv[1]):
        lines.append(f"  {kind}: {n}")
    lines.append(f"entry points detected: {result['entry_points']}")
    lines.append(f"ratio (detected/sites): {result['ratio']}")
    lines.append("note: one site can yield several entry points (viewsets, "
                 "class views) and some sites are external; ratio is a "
                 "coverage signal, not exact recall.")
    return "\n".join(lines)
