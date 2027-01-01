import ast
import warnings
from pathlib import Path

SKIP_DIRS = {
    ".git", "__pycache__", ".venv", "venv", "node_modules",
    "site-packages", ".pytest_cache", "build", "dist",
}
ROUTE_ATTRS = {"get", "post", "put", "delete", "patch", "head", "options", "trace", "websocket", "api_route"}
HOOK_ATTRS = {
    "before_request", "after_request", "teardown_request",
    "teardown_appcontext", "before_first_request", "before_app_request",
    "after_app_request", "teardown_app_request", "before_app_first_request",
    "errorhandler", "app_errorhandler", "context_processor",
    "app_context_processor", "url_value_preprocessor", "url_defaults",
    "template_filter", "template_global", "template_test",
    "middleware", "exception_handler",
    "verify_password", "verify_token", "get_password", "hash_password",
    "get_user_roles", "error_handler",
}
CLASS_METHOD_ATTRS = {"get", "post", "put", "delete", "patch", "head", "options"}
FACTORIES = {"Flask", "Blueprint", "FastAPI", "APIRouter"}
ROUTER_FACTORIES = {"DefaultRouter", "SimpleRouter"}
URL_FUNCS = {"path", "re_path", "url"}
VIEW_METHODS = CLASS_METHOD_ATTRS | {
    "list", "create", "retrieve", "update", "partial_update", "destroy",
}


def module_name(root, path):
    parts = list(path.relative_to(root).with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def iter_py_files(root):
    for p in sorted(root.rglob("*.py")):
        dirs = p.relative_to(root).parts[:-1]
        if any(d in SKIP_DIRS or d.endswith(".egg-info") or d.startswith(".") for d in dirs):
            continue
        if any(d in ("tests", "test") for d in dirs):
            continue
        name = p.name
        if name == "conftest.py" or name.startswith("test_") or name.endswith("_test.py"):
            continue
        yield p


def parse_source(path):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return ast.parse(path.read_text(encoding="utf-8"))


def _factory_name(call):
    f = call.func
    if isinstance(f, ast.Name):
        return f.id
    if isinstance(f, ast.Attribute):
        return f.attr
    return None


def _known_receivers(tree):
    names = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Call)
            and _factory_name(node.value) in FACTORIES
        ):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    names.add(t.id)
    return names


def _decorator_parts(dec):
    node = dec.func if isinstance(dec, ast.Call) else dec
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        return node.value.id, node.attr
    return None, None


def _is_path_literal(node):
    if isinstance(node, ast.Constant):
        val = node.value
        if isinstance(val, str):
            return val == "" or val.startswith("/")
    return False


def _is_entry_decorator(dec, receivers):
    recv, attr = _decorator_parts(dec)
    if attr is None:
        return False
    if attr == "route":
        return True
    if attr in ROUTE_ATTRS:
        if recv in receivers:
            return True
        if isinstance(dec, ast.Call):
            if dec.args and _is_path_literal(dec.args[0]):
                return True
            for kw in dec.keywords:
                if kw.arg == "path" and _is_path_literal(kw.value):
                    return True
        return False
    return recv in receivers and attr in HOOK_ATTRS


def _is_hook_decorator(dec):
    recv, attr = _decorator_parts(dec)
    if attr is None:
        return False
    return attr in HOOK_ATTRS


def _is_route_decorator(dec):
    recv, attr = _decorator_parts(dec)
    if attr is None:
        return False
    return attr == "route"


def _view_func_name(call):
    for kw in call.keywords:
        if kw.arg == "view_func":
            if isinstance(kw.value, ast.Name):
                return kw.value.id
            if isinstance(kw.value, ast.Call):
                cls = _get_as_view_class(kw.value)
                if cls:
                    return f"__as_view__:{cls}"
    if len(call.args) >= 3 and isinstance(call.args[2], ast.Name):
        return call.args[2].id
    return None


def _is_as_view_call(call):
    if not isinstance(call.func, ast.Attribute):
        return False
    if call.func.attr != "as_view":
        return False
    return True


def _get_as_view_class(call):
    if not _is_as_view_call(call):
        return None
    if isinstance(call.func.value, ast.Name):
        return call.func.value.id
    return None


def entry_points_in_file(tree, mod, class_index=None):
    receivers = _known_receivers(tree)
    defined_funcs = {
        n.name for n in tree.body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    defined_classes = {
        n.name: n for n in tree.body
        if isinstance(n, ast.ClassDef)
    }
    found = set()
    route_decorated_classes = set()
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            if any(_is_route_decorator(d) for d in node.decorator_list):
                route_decorated_classes.add(node.name)
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "add_resource"
            and len(node.args) >= 1
            and isinstance(node.args[0], ast.Name)
            and node.args[0].id in defined_classes
        ):
            route_decorated_classes.add(node.args[0].id)

    def visit(node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                if any(
                    "register" in (_decorator_name(d) or "")
                    and "view" in (_decorator_name(d) or "")
                    for d in child.decorator_list
                ):
                    for m in child.body:
                        if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            found.add(f"{mod}.{prefix}{child.name}.{m.name}")
                visit(child, f"{prefix}{child.name}.")
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if any(_is_entry_decorator(d, receivers) for d in child.decorator_list):
                    found.add(f"{mod}.{prefix}{child.name}")
                if any(_is_hook_decorator(d) for d in child.decorator_list):
                    found.add(f"{mod}.{prefix}{child.name}")
                if any(_decorator_name(d) in ("api_view", "action")
                       for d in child.decorator_list):
                    found.add(f"{mod}.{prefix}{child.name}")
                if prefix and child.name.startswith("validate_"):
                    found.add(f"{mod}.{prefix}{child.name}")
                if prefix and (
                    child.name.startswith("resolve_")
                    or child.name in ("mutate", "perform_mutation")
                ):
                    found.add(f"{mod}.{prefix}{child.name}")
                visit(child, f"{prefix}{child.name}.")
            else:
                visit(child, prefix)

    visit(tree, "")
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in HOOK_ATTRS
            and len(node.args) >= 1
            and isinstance(node.args[0], ast.Name)
            and node.args[0].id in defined_funcs
        ):
            found.add(f"{mod}.{node.args[0].id}")
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "register_error_handler"
            and len(node.args) >= 2
            and isinstance(node.args[1], ast.Name)
            and node.args[1].id in defined_funcs
        ):
            found.add(f"{mod}.{node.args[1].id}")
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "add_exception_handler"
            and len(node.args) >= 2
            and isinstance(node.args[1], ast.Name)
            and node.args[1].id in defined_funcs
        ):
            found.add(f"{mod}.{node.args[1].id}")
    for cls_name in route_decorated_classes:
        cls_node = defined_classes[cls_name]
        for m in cls_node.body:
            if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if m.name in CLASS_METHOD_ATTRS:
                    found.add(f"{mod}.{cls_name}.{m.name}")
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and (
            (
                isinstance(node.func, ast.Attribute)
                and node.func.attr == "add_url_rule"
            )
            or any(kw.arg == "view_func" for kw in node.keywords)
        ):
            vf = _view_func_name(node)
            if vf:
                if vf.startswith("__as_view__:"):
                    cls_name = vf.split(":", 1)[1]
                    if cls_name in defined_classes:
                        cls_node = defined_classes[cls_name]
                        for m in cls_node.body:
                            if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                                if m.name in CLASS_METHOD_ATTRS:
                                    found.add(f"{mod}.{cls_name}.{m.name}")
                elif vf in defined_funcs:
                    found.add(f"{mod}.{vf}")
    if class_index is None:
        class_index = _class_index([(tree, mod)])
    found |= _django_entries(tree, mod, class_index)
    found |= _admin_entries(tree, mod, class_index)
    return found


ADMIN_METHODS = {
    "save_model", "delete_model", "delete_queryset", "save_formset",
    "has_add_permission", "has_change_permission", "has_delete_permission",
    "has_view_permission", "has_module_permission", "get_queryset",
    "get_form", "get_readonly_fields", "get_list_display", "changelist_view",
    "change_view", "add_view", "delete_view", "history_view",
    "response_add", "response_change", "response_delete",
}


def _admin_entries(tree, mod, class_index):
    imports = _import_map(tree, mod)
    found = set()
    admin_classes = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for d in node.decorator_list:
                if _decorator_name(d) == "register":
                    admin_classes.add(f"{mod}.{node.name}")
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "register"
            and len(node.args) >= 2
        ):
            qual = _resolve_expr(node.args[1], imports, mod)
            if qual in class_index:
                admin_classes.add(qual)
    for qual in admin_classes:
        info = class_index.get(qual)
        if not info:
            continue
        for name in info["methods"]:
            if name in ADMIN_METHODS:
                found.add(f"{qual}.{name}")
    return found


def _decorator_name(dec):
    node = dec.func if isinstance(dec, ast.Call) else dec
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _import_map(tree, mod):
    imports = {}
    package = mod.rpartition(".")[0]
    for node in tree.body:
        if isinstance(node, ast.Import):
            for a in node.names:
                imports[a.asname or a.name.split(".")[0]] = (
                    a.name if a.asname else a.name.split(".")[0]
                )
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parts = package.split(".") if package else []
                parts = parts[: len(parts) - node.level + 1] if node.level > 1 else parts
                base = ".".join(parts + ([base] if base else []))
            for a in node.names:
                if a.name == "*":
                    continue
                imports[a.asname or a.name] = f"{base}.{a.name}" if base else a.name
    return imports


def _resolve_expr(node, imports, mod):
    if isinstance(node, ast.Name):
        if node.id in imports:
            return imports[node.id]
        return f"{mod}.{node.id}"
    if isinstance(node, ast.Attribute):
        base = _resolve_expr(node.value, imports, mod)
        return f"{base}.{node.attr}" if base else None
    if isinstance(node, ast.Subscript):
        return _resolve_expr(node.value, imports, mod)
    return None


def _class_index(parsed):
    index = {}
    for tree, mod in parsed:
        imports = _import_map(tree, mod)
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                methods = {}
                for m in node.body:
                    if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        methods[m.name] = {_decorator_name(d) for d in m.decorator_list}
                bases = []
                for b in node.bases:
                    q = _resolve_expr(b, imports, mod)
                    if q:
                        bases.append(q)
                index[f"{mod}.{node.name}"] = {"methods": methods, "bases": bases}
    return index


def _view_method_entries(qual_class, class_index, seen=None):
    seen = seen or set()
    if qual_class in seen or qual_class not in class_index:
        return set()
    seen.add(qual_class)
    info = class_index[qual_class]
    out = {
        f"{qual_class}.{name}"
        for name, decs in info["methods"].items()
        if name in VIEW_METHODS or "action" in decs
    }
    for base in info["bases"]:
        out |= _view_method_entries(base, class_index, seen)
    return out


def _django_entries(tree, mod, class_index):
    imports = _import_map(tree, mod)
    routers = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Call)
            and _factory_name(node.value) in ROUTER_FACTORIES
        ):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    routers.add(t.id)
    found = set()
    self_attr_classes = {}
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Call)
            and _factory_name(node.value) in ("get_class", "get_model", "import_string")
            and len(node.value.args) >= 2
            and all(isinstance(a, ast.Constant) and isinstance(a.value, str)
                    for a in node.value.args[:2])
        ):
            mod_part, cls_name = node.value.args[0].value, node.value.args[1].value
            suffix = f".{mod_part}.{cls_name}"
            matches = [q for q in class_index if q.endswith(suffix)]
            if len(matches) == 1:
                for t in node.targets:
                    if isinstance(t, ast.Attribute):
                        self_attr_classes[t.attr] = matches[0]

    def add_view(node):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute) and node.func.attr == "as_view":
                qual = None
                if isinstance(node.func.value, ast.Attribute):
                    qual = self_attr_classes.get(node.func.value.attr)
                if not qual:
                    qual = _resolve_expr(node.func.value, imports, mod)
                if qual:
                    found.update(_view_method_entries(qual, class_index))
            elif node.args:
                add_view(node.args[0])
            return
        qual = _resolve_expr(node, imports, mod)
        if not qual:
            return
        if qual in class_index:
            entries = _view_method_entries(qual, class_index)
            if not entries:
                entries = {
                    f"{qual}.{name}"
                    for name in class_index[qual]["methods"]
                }
            found.update(entries)
        else:
            found.add(qual)

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fname = None
        if isinstance(node.func, ast.Name):
            fname = node.func.id
        elif isinstance(node.func, ast.Attribute):
            fname = node.func.attr
        if fname in URL_FUNCS and len(node.args) >= 2:
            add_view(node.args[1])
        elif fname == "register" and isinstance(node.func, ast.Attribute):
            recv = node.func.value
            if (
                isinstance(recv, ast.Name)
                and (recv.id in routers or "router" in recv.id)
                and len(node.args) >= 2
            ):
                add_view(node.args[1])
    return found


def find_entry_points(root):
    root = Path(root)
    parsed = []
    for py in iter_py_files(root):
        try:
            tree = parse_source(py)
        except (SyntaxError, UnicodeDecodeError, ValueError):
            continue
        parsed.append((tree, module_name(root, py)))
    class_index = _class_index(parsed)
    found = set()
    for tree, mod in parsed:
        found |= entry_points_in_file(tree, mod, class_index)
    return sorted(found)
