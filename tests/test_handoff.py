from pathfromhttp.handoff import render_handoff_prompt
from pathfromhttp.reach import check_reachability


def test_handoff_prompt(tmp_path):
    (tmp_path / "main.py").write_text(
        "from flask import Flask\n"
        "app = Flask(__name__)\n"
        "@app.route('/x')\n"
        "def index(): return dangerous()\n"
        "def dangerous(): return 1\n"
    )
    prompt = render_handoff_prompt(check_reachability(tmp_path, "main.dangerous"))
    assert "main.dangerous" in prompt
    assert "REACHABLE" in prompt
    assert "main.index" in prompt
