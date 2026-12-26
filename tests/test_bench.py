import json

from pathfromhttp.bench import run_bench


def test_bench_scores(tmp_path):
    app = tmp_path / "app"
    app.mkdir()
    (app / "main.py").write_text(
        "from flask import Flask\n"
        "app = Flask(__name__)\n"
        "@app.route('/x')\n"
        "def index(): return 1\n"
        "def dead(): return 2\n"
    )
    manifest = tmp_path / "golden.json"
    manifest.write_text(json.dumps({"repos": [{
        "name": "app",
        "path": "app",
        "targets": [
            {"target": "main.index", "expected": "REACHABLE"},
            {"target": "main.dead", "expected": "REACHABLE"},
        ],
    }]}))
    result = run_bench(manifest)
    assert result["totals"]["correct"] == 1
    assert result["totals"]["wrong"] == 1
