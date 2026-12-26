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
