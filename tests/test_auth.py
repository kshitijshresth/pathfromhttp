from pathfromhttp.reach import check_reachability


def test_auth_levels(tmp_path):
    (tmp_path / "main.py").write_text(
        "from flask import Flask\n"
        "from flask_login import login_required\n"
        "app = Flask(__name__)\n"
        "@app.route('/open')\n"
        "def open_view(): return helper()\n"
        "@app.route('/closed')\n"
        "@login_required\n"
        "def closed_view(): return helper()\n"
        "def helper(): return 1\n"
    )
    assert check_reachability(tmp_path, "main.open_view")["auth_level"] == "no auth signal"
    assert check_reachability(tmp_path, "main.closed_view")["auth_level"] == "authenticated"
