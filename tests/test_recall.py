from pathfromhttp.recall import recall


def test_recall_counts(tmp_path):
    (tmp_path / "main.py").write_text(
        "from flask import Flask\n"
        "app = Flask(__name__)\n"
        "@app.route('/x')\n"
        "def index(): return 1\n"
    )
    result = recall(tmp_path)
    assert result["registration_sites"]["route_decorator"] == 1
    assert result["entry_points"] >= 1
