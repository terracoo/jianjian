import json
import sys

import pytest

from jianjian.cli import main
from jianjian.report import write_report_md as _write_report_md
from jianjian.util import model_cached


def test_edit_refuses_to_run_without_a_preset(tmp_path, capsys):
    with pytest.raises(SystemExit):
        main(["edit", str(tmp_path / "video.mp4"), "--out", str(tmp_path / "out")])
    assert not (tmp_path / "out").exists()


def test_presets_command_lists_every_preset(capsys):
    assert main(["presets"]) == 0
    out = capsys.readouterr().out
    for name in ("shorts", "youtube", "conversation", "podcast", "interview"):
        assert name in out


def test_report_says_no_cuts_for_no_cut(tmp_path):
    p = tmp_path / "report.md"
    _write_report_md(str(p), {"input": "v.mp4", "media": {"duration": 120.0},
                              "cuts": {"preset": "no cuts", "settings": {"max_pause": 0.9, "keep_pause": 0.45},
                                       "num_cuts": 0, "edited_duration": 120.0}})
    text = p.read_text()
    assert "Pause preset: no cuts" in text and "max_pause" not in text and "custom" not in text


def _snapshot(monkeypatch, folder):
    import types

    def lookup(repo, name):
        return str(folder / name) if (folder / name).exists() else None
    monkeypatch.setitem(sys.modules, "huggingface_hub", types.SimpleNamespace(try_to_load_from_cache=lookup))


def test_model_cached_needs_the_weights(tmp_path, monkeypatch):
    _snapshot(monkeypatch, tmp_path)
    (tmp_path / "config.json").write_text("{}")
    assert not model_cached("org/model")
    (tmp_path / "model.safetensors").write_text("")
    assert model_cached("org/model")


def test_model_cached_needs_every_weight_file(tmp_path, monkeypatch):
    _snapshot(monkeypatch, tmp_path)
    (tmp_path / "config.json").write_text("{}")
    (tmp_path / "model.safetensors.index.json").write_text(
        json.dumps({"weight_map": {"a": "model-1.safetensors", "b": "model-2.safetensors"}}))
    (tmp_path / "model-1.safetensors").write_text("")
    assert not model_cached("org/model")
    (tmp_path / "model-2.safetensors").write_text("")
    assert model_cached("org/model")


@pytest.mark.parametrize("cached, code", [(True, 0), (False, 1)])
def test_doctor_fails_when_a_model_is_missing(cached, code, monkeypatch, capsys):
    for mod in ("mlx_whisper", "silero_vad", "onnxruntime", "av", "opencc", "mlx_lm"):
        monkeypatch.setitem(sys.modules, mod, object())
    monkeypatch.setattr("jianjian.cli.find_ffmpeg", lambda: None)
    monkeypatch.setattr("jianjian.cli.model_cached", lambda repo: cached)
    assert main(["doctor"]) == code
    assert ("setup.sh" in capsys.readouterr().out) == (not cached)
