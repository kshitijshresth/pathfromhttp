from pathfromhttp.owner import owner


def test_owner_no_git(tmp_path):
    (tmp_path / "main.py").write_text(
        "from flask import Flask\n"
        "app = Flask(__name__)\n"
        "@app.route('/x')\n"
        "def index(): return 1\n"
    )
    result = owner(tmp_path, "main.index")
    assert result["verdict"] == "REACHABLE"
    assert result["top_authors"] == []
