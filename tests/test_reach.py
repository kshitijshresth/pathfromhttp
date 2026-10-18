import json
from pathlib import Path

import pytest

from pathfromhttp.cli import main
from pathfromhttp.reach import TargetError, check_reachability, collect_entry_points

FIXTURES = Path(__file__).parent / "fixtures"
DIRS = sorted(p for p in FIXTURES.iterdir() if p.is_dir())


@pytest.mark.parametrize("fixture", DIRS, ids=lambda p: p.name)
def test_fixture_verdict_and_path(fixture):
    exp = json.loads((fixture / "expected.json").read_text())
    res = check_reachability(fixture, exp["target"])
    assert res["verdict"] == exp["verdict"]
    assert res["path"] == exp["path"]


def write(tmp_path, files):
    for rel, text in files.items():
        f = tmp_path / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    return tmp_path


HDR = "from flask import Flask\napp = Flask(__name__)\n"


def test_unresolved_call_outside_searched_region_does_not_cause_unknown(tmp_path):
    write(tmp_path, {"app.py": HDR + (
        "def vuln():\n    return 1\n"
        "def unused(cb):\n    return cb()\n"
        "@app.route('/x')\ndef index():\n    return 'ok'\n"
    )})
    assert check_reachability(tmp_path, "app.vuln")["verdict"] == "NOT_REACHABLE"


def test_reachable_wins_even_with_unresolved_elsewhere(tmp_path):
    write(tmp_path, {"app.py": HDR + (
        "def vuln():\n    return 1\n"
        "@app.route('/x')\ndef index(cb):\n    cb()\n    return vuln()\n"
    )})
    res = check_reachability(tmp_path, "app.vuln")
    assert res["verdict"] == "REACHABLE"
    assert res["path"] == ["app.index", "app.vuln"]


def test_no_entry_points_is_unknown_not_not_reachable(tmp_path):
    write(tmp_path, {"lib.py": "def vuln():\n    return 1\ndef f():\n    return 2\n"})
    res = check_reachability(tmp_path, "lib.vuln")
    assert res["verdict"] == "UNKNOWN"
    assert "no HTTP entry points" in res["reason"]


def test_target_is_itself_an_entry_point(tmp_path):
    write(tmp_path, {"app.py": HDR + "@app.route('/x')\ndef index():\n    return 1\n"})
    res = check_reachability(tmp_path, "app.index")
    assert res["verdict"] == "REACHABLE"
    assert res["path"] == ["app.index"]


def test_suffix_target_match_and_ambiguity(tmp_path):
    write(tmp_path, {
        "app.py": HDR + "@app.route('/x')\ndef index():\n    return 1\n",
        "a.py": "def vuln():\n    return 1\n",
        "b.py": "def vuln():\n    return 1\n",
        "c.py": "def only_one():\n    return 1\n",
    })
    assert check_reachability(tmp_path, "only_one")["target"] == "c.only_one"
    with pytest.raises(TargetError):
        check_reachability(tmp_path, "vuln")
    with pytest.raises(TargetError):
        check_reachability(tmp_path, "nope")


def test_ambiguous_calls_reported_on_not_reachable(tmp_path):
    write(tmp_path, {"app.py": HDR + (
        "class S:\n    def get(self):\n        return 1\n"
        "def vuln():\n    return 1\n"
        "@app.route('/x')\ndef index(d):\n    return d.get('k')\n"
    )})
    res = check_reachability(tmp_path, "app.vuln")
    assert res["verdict"] == "NOT_REACHABLE"
    assert len(res["ambiguous"]) == 1


def test_cli_exit_codes_and_output(tmp_path, capsys):
    write(tmp_path, {"app.py": HDR + (
        "def vuln():\n    return 1\n"
        "def other():\n    return 1\n"
        "@app.route('/x')\ndef index():\n    return vuln()\n"
    )})
    assert main(["check", str(tmp_path), "--target", "app.vuln"]) == 1
    out = capsys.readouterr().out
    assert "Verdict: REACHABLE" in out and "app.index" in out and "-> app.vuln" in out
    assert main(["check", str(tmp_path), "--target", "app.other"]) == 0
    assert "Verdict: NOT_REACHABLE" in capsys.readouterr().out
    assert main(["check", str(tmp_path), "--target", "missing"]) == 3
    assert main(["check", str(tmp_path / "nope"), "--target", "x"]) == 3


def test_cli_json_output(tmp_path, capsys):
    write(tmp_path, {"app.py": HDR + (
        "def vuln():\n    return 1\n@app.route('/x')\ndef index():\n    return vuln()\n"
    )})
    assert main(["check", str(tmp_path), "--target", "app.vuln", "--json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert data["verdict"] == "REACHABLE"
    assert data["path"] == ["app.index", "app.vuln"]
    assert data["path_locations"] == ["app.py:6", "app.py:3"]


def test_cli_unknown_exit_code(tmp_path, capsys):
    write(tmp_path, {"app.py": HDR + (
        "def vuln():\n    return 1\n@app.route('/x')\ndef index(cb):\n    return cb()\n"
    )})
    assert main(["check", str(tmp_path), "--target", "app.vuln"]) == 2
    out = capsys.readouterr().out
    assert "Verdict: UNKNOWN" in out and "Unresolved calls" in out

def test_likely_reachable_via_name_match(tmp_path, capsys):
    write(tmp_path, {"app.py": HDR + (
        "class S:\n"
        "    def process(self): return 1\n"
        "@app.route('/x')\n"
        "def index(obj): return obj.process()\n"
    )})
    res = check_reachability(tmp_path, "app.S.process")
    assert res["verdict"] == "LIKELY_REACHABLE"
    assert res["path"] == ["app.index", "app.S.process"]
    assert res["approx_hops"] == [["app.index", "app.S.process"]]
    assert main(["check", str(tmp_path), "--target", "app.S.process"]) == 1
    out = capsys.readouterr().out
    assert "~>" in out
    assert "LIKELY_REACHABLE" in out

def test_precise_path_preferred_over_name_match(tmp_path):
    write(tmp_path, {"app.py": HDR + (
        "class S:\n"
        "    def process(self): return 1\n"
        "def direct():\n"
        "    s = S()\n"
        "    return s.process()\n"
        "@app.route('/x')\n"
        "def index(obj):\n"
        "    obj.process()\n"
        "    return direct()\n"
    )})
    res = check_reachability(tmp_path, "app.S.process")
    assert res["verdict"] == "REACHABLE"
    assert res["path"] == ["app.index", "app.direct", "app.S.process"]

def test_non_likely_results_have_empty_approx_hops(tmp_path):
    write(tmp_path, {"app.py": HDR + (
        "def vuln(): return 1\n"
        "@app.route('/x')\n"
        "def index(): return vuln()\n"
    )})
    res = check_reachability(tmp_path, "app.vuln")
    assert res["verdict"] == "REACHABLE"
    assert res["approx_hops"] == []

def test_render_marks_destination_of_approx_hop(tmp_path):
    from pathfromhttp.reach import render_text
    write(tmp_path, {"app.py": HDR + (
        "class S:\n"
        "    def process(self): return 1\n"
        "def direct(obj): return obj.process()\n"
        "@app.route('/x')\n"
        "def index(obj): return direct(obj)\n"
    )})
    res = check_reachability(tmp_path, "app.S.process")
    assert res["verdict"] == "LIKELY_REACHABLE"
    assert res["path"] == ["app.index", "app.direct", "app.S.process"]
    lines = render_text(res).split("\n")
    index_line = [l for l in lines if l.startswith("  ") and "app.index" in l and "Target:" not in l][0]
    direct_line = [l for l in lines if "app.direct" in l][0]
    process_line = [l for l in lines if l.startswith("  ") and "app.S.process" in l and "Target:" not in l][0]
    assert index_line.startswith("  ") and not index_line.startswith("  ->") and not index_line.startswith("  ~>")
    assert direct_line.startswith("  -> ")
    assert process_line.startswith("  ~> ")

def test_unparseable_file_blocks_not_reachable(tmp_path):
    write(tmp_path, {"app.py": HDR + (
        "def vuln(): return 1\n"
        "@app.route('/x')\n"
        "def index(): return 'ok'\n"
    ), "bad.py": "def (:\n"})
    res = check_reachability(tmp_path, "app.vuln")
    assert res["verdict"] == "UNKNOWN"
    assert "could not be parsed" in res["reason"]
    assert res["skipped_files"] == ["bad.py"]

def test_unparseable_file_does_not_change_reachable(tmp_path):
    write(tmp_path, {"app.py": HDR + (
        "def vuln(): return 1\n"
        "@app.route('/x')\n"
        "def index(): return vuln()\n"
    ), "bad.py": "def (:\n"})
    res = check_reachability(tmp_path, "app.vuln")
    assert res["verdict"] == "REACHABLE"
    assert res["skipped_files"] == ["bad.py"]

def test_entrypoints_command_includes_dependency_entries(tmp_path, capsys):
    write(tmp_path, {"app.py": (
        "from fastapi import Depends, FastAPI\n"
        "app = FastAPI()\n"
        "def dep(): return 1\n"
        "@app.get('/x')\n"
        "def v(d=Depends(dep)): return d\n"
    )})
    assert main(["entrypoints", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert json.loads(out) == ["app.dep", "app.v"]


def test_diff_hash_collision_no_false_rename(tmp_path, capsys):
    """Test that same-content functions don't get falsely matched as renames."""
    # Before: two functions with identical bodies
    write(tmp_path, {"app.py": (
        "from flask import Flask\n"
        "app = Flask(__name__)\n"
        "def get_user(id):\n    return db.find(id)\n"
        "def get_order(id):\n    return db.find(id)\n"
        "@app.route('/user')\n"
        "def user_route(): return get_user(1)\n"
        "@app.route('/order')\n"
        "def order_route(): return get_order(2)\n"
    )})
    assert main(["reach", "analyze", str(tmp_path), "--save", "before"]) == 0

    # After: delete get_order, keep get_user unchanged
    write(tmp_path, {"app.py": (
        "from flask import Flask\n"
        "app = Flask(__name__)\n"
        "def get_user(id):\n    return db.find(id)\n"
        "@app.route('/user')\n"
        "def user_route(): return get_user(1)\n"
        "@app.route('/order')\n"
        "def order_route(): return get_user(1)\n"
    )})
    assert main(["reach", "analyze", str(tmp_path), "--save", "after"]) == 0

    assert main(["reach", "diff", str(tmp_path), "before", "after"]) == 0
    out = capsys.readouterr().out
    # Should show REMOVED for get_order, UNCHANGED for get_user
    # Should NOT show a rename between them
    assert "[REMOVED] app.get_order" in out
    assert "[UNCHANGED] app.get_user" in out
    assert "RENAMED_OR_MOVED" not in out


def test_diff_reachability_changed_label(tmp_path, capsys):
    """Test that content-stable but reachability-changing functions get REACHABILITY_CHANGED label."""
    # Before: function is reachable
    write(tmp_path, {"app.py": (
        "from flask import Flask\n"
        "app = Flask(__name__)\n"
        "def helper(): return 1\n"
        "@app.route('/x')\n"
        "def index(): return helper()\n"
    )})
    assert main(["reach", "analyze", str(tmp_path), "--save", "before"]) == 0

    # After: helper is no longer called (content unchanged)
    write(tmp_path, {"app.py": (
        "from flask import Flask\n"
        "app = Flask(__name__)\n"
        "def helper(): return 1\n"
        "@app.route('/x')\n"
        "def index(): return 42\n"
    )})
    assert main(["reach", "analyze", str(tmp_path), "--save", "after"]) == 0

    assert main(["reach", "diff", str(tmp_path), "before", "after"]) == 0
    out = capsys.readouterr().out
    # Should show REACHABILITY_CHANGED, not UNCHANGED
    assert "[REACHABILITY_CHANGED] app.helper" in out
    assert "(reachability: REACHABLE -> NOT_REACHABLE)" in out
    assert "[UNCHANGED] app.helper" not in out
