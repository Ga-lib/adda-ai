import os

import pytest

import start


@pytest.fixture
def folder(tmp_path, monkeypatch):
    example = (start.ROOT / ".env.example").read_text(encoding="utf-8")
    (tmp_path / ".env.example").write_text(example, encoding="utf-8")
    monkeypatch.setattr(start, "ROOT", tmp_path)
    monkeypatch.setattr(start, "ENV", tmp_path / ".env")
    monkeypatch.setattr(os, "environ", {})
    return tmp_path


def answer(monkeypatch, *answers):
    left = list(answers)
    monkeypatch.setattr("builtins.input", lambda question: left.pop(0))
    return left


def test_the_answers_are_kept_and_used(folder, monkeypatch):
    left = answer(monkeypatch, "", "my-key", "short", "long enough")
    start.first_settings()
    start.read_settings()
    assert left == []
    assert os.environ["ADDA_LLM_KEY"] == "my-key"
    assert os.environ["ADDA_ACCESS_CODE"] == "long enough"
    assert os.environ["ADDA_LLM_URL"].startswith("https://")
    start.first_settings()  # asks nothing the second time


def test_enter_gives_an_access_code(folder, monkeypatch, capsys):
    answer(monkeypatch, "my-key", "")
    start.first_settings()
    start.read_settings()
    code = os.environ["ADDA_ACCESS_CODE"]
    assert len(code) >= start.SHORTEST_CODE
    printed = capsys.readouterr().out
    assert code in printed and "my-key" not in printed


def test_settings_from_outside_win(folder, monkeypatch):
    os.environ["ADDA_LLM_KEY"] = "outside"
    start.first_settings()
    assert not start.ENV.exists()
    start.ENV.write_text("# note=1\nADDA_LLM_KEY=inside\nADDA_LLM_MODEL='m'\n")
    start.read_settings()
    assert os.environ["ADDA_LLM_KEY"] == "outside"
    assert os.environ["ADDA_LLM_MODEL"] == "m"
    assert "note" not in os.environ


def test_the_web_app_is_rebuilt_only_after_a_change(tmp_path, monkeypatch):
    monkeypatch.setattr(start, "WEB", tmp_path)
    for name in ("src", "dist", "node_modules"):
        (tmp_path / name).mkdir()
    page = tmp_path / "src" / "page.ts"
    page.write_text("one")
    mark = tmp_path / "node_modules" / ".adda-built"
    mark.write_text(start.fingerprint(*start.source_files()))
    monkeypatch.setattr(start.shutil, "which", lambda name: None)
    start.build_web_app()  # nothing to do, so Node is not looked for
    page.write_text("two")
    with pytest.raises(SystemExit, match="Node.js"):
        start.build_web_app()
