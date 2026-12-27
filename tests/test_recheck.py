import json

from pathfromhttp.recheck import recheck


def test_recheck_alerts(tmp_path):
    (tmp_path / "main.py").write_text(
        "from flask import Flask\n"
        "app = Flask(__name__)\n"
        "@app.route('/x')\n"
        "def index(): return dangerous()\n"
        "def dangerous(): return 1\n"
    )
    accepted = tmp_path / "accepted.json"
    accepted.write_text(json.dumps([
        {"target": "main.dangerous", "expected_verdict": "NOT_REACHABLE",
         "note": "accepted 2026-01, no route called it"},
    ]))
    result = recheck(tmp_path, accepted)
    assert result["alerts"] == 1
