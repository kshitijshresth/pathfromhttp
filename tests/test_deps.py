from pathfromhttp.deps import deps


def test_deps_finds_reachable_call(tmp_path):
    (tmp_path / "main.py").write_text(
        "import pickle\n"
        "from flask import Flask\n"
        "app = Flask(__name__)\n"
        "@app.route('/x')\n"
        "def index(data): return pickle.loads(data)\n"
        "def dead(data): return pickle.loads(data)\n"
    )
    result = deps(tmp_path, "pickle.loads")
    verdicts = {s["function"]: s["verdict"] for s in result["sites"]}
    assert verdicts["main.index"] == "REACHABLE"
    assert verdicts["main.dead"] != "REACHABLE"
