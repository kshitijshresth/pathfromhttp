import json

from pathfromhttp.groups import group_targets


def test_group_shared_entry(tmp_path):
    (tmp_path / "main.py").write_text(
        "from flask import Flask\n"
        "app = Flask(__name__)\n"
        "@app.route('/x')\n"
        "def index(): return a() + b()\n"
        "def a(): return 1\n"
        "def b(): return 2\n"
    )
    targets = tmp_path / "targets.json"
    targets.write_text(json.dumps(["main.a", "main.b"]))
    result = group_targets(tmp_path, targets)
    assert result["entry_groups"][0]["entry"] == "main.index"
    assert len(result["entry_groups"][0]["targets"]) == 2
