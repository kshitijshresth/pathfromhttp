import json

from pathfromhttp.guard import guard


def test_guard_alerts_on_reachable(tmp_path):
    (tmp_path / "main.py").write_text(
        "from flask import Flask\n"
        "app = Flask(__name__)\n"
        "@app.route('/x')\n"
        "def index(): return dangerous()\n"
        "def dangerous(): return 1\n"
        "def dead(): return 2\n"
    )
    watchlist = tmp_path / "watch.json"
    watchlist.write_text(json.dumps([
        {"target": "main.dangerous", "note": "past finding", "max_auth": "authenticated"},
        {"target": "main.dead"},
    ]))
    result = guard(tmp_path, watchlist)
    assert result["results"][0]["alerts"]
    assert not result["results"][1]["alerts"]
