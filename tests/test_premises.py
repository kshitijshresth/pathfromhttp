from pathfromhttp.premises import premises


def write(tmp_path, rel, text):
    f = tmp_path / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)
    return f


def test_premises_groups_unresolved(tmp_path):
    write(tmp_path, "app.py", (
        "from flask import Flask\n"
        "app = Flask(__name__)\n"
        "@app.route('/x')\n"
        "def index():\n"
        "    return run(lambda: 1)\n"
        "def run(func):\n"
        "    return func()\n"
        "def dead():\n"
        "    return 2\n"
    ))
    result = premises(tmp_path)
    assert result["unknown"] >= 1
    kinds = {(q["kind"], q["call"]) for q in result["questions"]}
    assert ("callback-parameter", "func") in kinds


def test_premises_answers_close_proof(tmp_path):
    from pathfromhttp.premises import premises
    (tmp_path / "main.py").write_text(
        "from flask import Flask\n"
        "app = Flask(__name__)\n"
        "@app.route('/x')\n"
        "def index(): return run(lambda: 1)\n"
        "def run(func): return func()\n"
        "def dead(): return 2\n"
    )
    before = premises(tmp_path)
    assert before["not_reachable_now"] == 0
    after = premises(tmp_path, answers={"func": "external"})
    assert after["answered_sites"] == 1
    assert after["not_reachable_now"] >= 1
