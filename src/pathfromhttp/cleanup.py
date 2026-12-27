import ast
import re
from collections import Counter
from pathlib import Path

from pathfromhttp.entrypoints import iter_py_files, parse_source

# package name -> import names, for common mismatches
IMPORT_NAMES = {
    "pyyaml": ["yaml"], "pillow": ["PIL"], "beautifulsoup4": ["bs4"],
    "scikit-learn": ["sklearn"], "python-dateutil": ["dateutil"],
    "django-rest-framework": ["rest_framework"],
    "djangorestframework": ["rest_framework"],
    "psycopg2-binary": ["psycopg2"], "psycopg": ["psycopg"],
    "python-multipart": ["multipart"], "email-validator": ["email_validator"],
    "uvicorn": ["uvicorn"], "gunicorn": ["gunicorn"],
    "django-cors-headers": ["corsheaders"],
    "django-filter": ["django_filters"],
    "django-allauth": ["allauth"], "django-guardian": ["guardian"],
    "django-taggit": ["taggit"], "django-treebeard": ["treebeard"],
    "django-modelcluster": ["modelcluster"],
    "wagtail": ["wagtail"], "celery": ["celery"],
    "redis": ["redis"], "requests": ["requests"], "httpx": ["httpx"],
    "sqlalchemy": ["sqlalchemy"], "alembic": ["alembic"],
    "pydantic": ["pydantic"], "fastapi": ["fastapi"], "flask": ["flask"],
    "django": ["django"], "pytest": ["pytest"],
    "fpdf2": ["fpdf"], "pyjwt": ["jwt"], "python-docx": ["docx"],
    "python-slugify": ["slugify"], "python-dotenv": ["dotenv"],
    "python-ldap": ["ldap"], "pyhumps": ["humps"],
    "ingredient-parser-nlp": ["ingredient_parser"],
    "paho-mqtt": ["paho"], "odfpy": ["odf"],
    "django-auditlog": ["auditlog"], "django-cachalot": ["cachalot"],
    "django-extensions": ["django_extensions"],
    "django-multiselectfield": ["multiselectfield"],
    "django-soft-delete": ["softdelete"],
    "azure-ai-documentintelligence": ["azure"],
    "concurrent-log-handler": ["concurrent_log_handler"],
}

# rough job categories for duplicate detection
CATEGORIES = {
    "http client": ["requests", "httpx", "aiohttp", "urllib3"],
    "date parsing": ["python-dateutil", "arrow", "pendulum", "dateparser"],
    "image": ["pillow", "opencv-python", "imageio"],
    "yaml": ["pyyaml", "ruamel.yaml"],
    "task queue": ["celery", "rq", "dramatiq", "huey"],
    "orm": ["sqlalchemy", "peewee", "tortoise-orm"],
    "validation": ["pydantic", "marshmallow", "attrs"],
}


def _declared_packages(root):
    root = Path(root)
    packages = {}
    for name in ("requirements.txt", "requirements/base.txt"):
        f = root / name
        if f.exists():
            for line in f.read_text(errors="ignore").splitlines():
                line = line.strip()
                if line and not line.startswith(("#", "-")):
                    pkg = re.split(r"[<>=!~\[\s;]", line)[0].lower()
                    packages[pkg] = name
    pyproject = root / "pyproject.toml"
    if pyproject.exists():
        try:
            import tomllib
            data = tomllib.loads(pyproject.read_text(errors="ignore"))
        except Exception:
            data = {}
        deps = list(data.get("project", {}).get("dependencies", []))
        for group in data.get("project", {}).get("optional-dependencies", {}).values():
            deps += list(group)
        poetry = data.get("tool", {}).get("poetry", {}).get("dependencies", {})
        deps += [k for k in poetry if k.lower() != "python"]
        for dep in deps:
            pkg = re.split(r"[<>=!~\[\s;]", str(dep))[0].strip().lower()
            if pkg and pkg != "python":
                packages.setdefault(pkg, "pyproject.toml")
    return packages


def _import_counts(root):
    counts = Counter()
    for path in iter_py_files(root):
        try:
            tree = parse_source(path)
        except (SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    counts[a.name.split(".")[0]] += 1
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                counts[node.module.split(".")[0]] += 1
    return counts


def cleanup(root):
    root = Path(root)
    declared = _declared_packages(root)
    imports = _import_counts(root)
    used, unused = [], []
    for pkg, source in sorted(declared.items()):
        names = IMPORT_NAMES.get(pkg, [pkg.replace("-", "_")])
        count = sum(imports.get(n, 0) for n in names)
        entry = {"package": pkg, "source": source, "imports": count}
        (used if count else unused).append(entry)
    duplicates = []
    declared_set = set(declared)
    for category, pkgs in CATEGORIES.items():
        present = [p for p in pkgs if p in declared_set]
        if len(present) > 1:
            duplicates.append({"category": category, "packages": present})
    return {"used": used, "unused": unused, "duplicates": duplicates}


def render_cleanup_text(result):
    lines = [f"{len(result['used'])} package(s) imported, "
             f"{len(result['unused'])} declared but never imported"]
    for u in result["unused"]:
        lines.append(f"  unused: {u['package']} (declared in {u['source']})")
    for d in result["duplicates"]:
        lines.append(f"  duplicate {d['category']}: {', '.join(d['packages'])}")
    lines.append("note: a package can be used without an import "
                 "(plugins, CLI tools, Django apps in settings); "
                 "check before removing.")
    return "\n".join(lines)
