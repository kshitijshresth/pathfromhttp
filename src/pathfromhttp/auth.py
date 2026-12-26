import ast

from pathfromhttp.entrypoints import iter_py_files, module_name, parse_source

LEVELS = {"no auth signal": 0, "authenticated": 1, "admin": 2}

AUTH_WORDS = ("login_required", "auth_required", "permission_required",
              "requires_auth", "authenticated", "login_required_middleware")
ADMIN_WORDS = ("admin", "staff", "superuser")


def _names(node):
    out = []
    for n in ast.walk(node):
        if isinstance(n, ast.Name):
            out.append(n.id)
        elif isinstance(n, ast.Attribute):
            out.append(n.attr)
    return out


def _level_from_names(names):
    lowered = [n.lower() for n in names]
    if any(any(w in n for w in ADMIN_WORDS) and ("auth" in n or "permission" in n
           or "required" in n or "user" in n) for n in lowered):
        return "admin"
    if any(any(w in n for w in AUTH_WORDS) for n in lowered):
        return "authenticated"
    if any("current_user" in n or "get_user" in n for n in lowered):
        return "authenticated"
    return None


def _class_level(node):
    names = []
    for d in node.decorator_list:
        names += _names(d)
    for stmt in node.body:
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)) and stmt.value is not None:
            names += _names(stmt.value)
    level = _level_from_names(names)
    if level:
        return level
    for base in node.bases:
        base_names = _names(base)
        for name in base_names:
            lowered = name.lower()
            if "public" in lowered:
                continue
            if "admin" in lowered:
                return "admin"
            if "user" in lowered or "auth" in lowered:
                return "authenticated"
    return None


def _func_level(node):
    names = []
    for d in node.decorator_list:
        names += _names(d)
    for arg in node.args.args + node.args.kwonlyargs:
        if arg.annotation is not None:
            names += _names(arg.annotation)
    for default in node.args.defaults + node.args.kw_defaults:
        if default is not None:
            names += _names(default)
    return _level_from_names(names)


def entry_auth_levels(root, entries):
    wanted = set(entries)
    levels = {e: "no auth signal" for e in entries}

    def record(qual, level):
        if qual in wanted and level:
            if LEVELS[level] > LEVELS[levels[qual]]:
                levels[qual] = level

    for path in iter_py_files(root):
        try:
            tree = parse_source(path)
        except (SyntaxError, UnicodeDecodeError):
            continue
        mod = module_name(root, path)

        def visit(node, prefix, inherited):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, ast.ClassDef):
                    level = _class_level(child) or inherited
                    visit(child, f"{prefix}{child.name}.", level)
                elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    qual = f"{mod}.{prefix}{child.name}"
                    record(qual, _func_level(child) or inherited)
                    visit(child, f"{prefix}{child.name}.", inherited)

        visit(tree, "", None)

        # django url wrappers: path("x/", login_required(view))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and _names(node.func):
                wrapper = _names(node.func)[-1]
                level = _level_from_names([wrapper])
                if level and node.args:
                    for name in _names(node.args[0]):
                        for e in wanted:
                            if e.rsplit(".", 1)[-1] == name:
                                record(e, level)
    return levels
