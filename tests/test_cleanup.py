from pathfromhttp.cleanup import cleanup


def test_cleanup_unused(tmp_path):
    (tmp_path / "requirements.txt").write_text("requests\npyyaml\n")
    (tmp_path / "main.py").write_text("import requests\n")
    result = cleanup(tmp_path)
    assert [u["package"] for u in result["unused"]] == ["pyyaml"]
    assert result["used"][0]["package"] == "requests"
