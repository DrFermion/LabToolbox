"""Source, installed and frozen entry-point contracts."""
from pathlib import Path
import re
import subprocess
import sys

import pytest

import labtoolbox
from labtoolbox import cli

ROOT = Path(__file__).resolve().parents[1]


def test_module_cli_and_import_agree_with_project_version():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    expected = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M)[1]
    proc = subprocess.run([sys.executable, "-m", "labtoolbox", "--version"],
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip().endswith(expected)
    assert labtoolbox.__version__ == expected


def test_xdlvo_help_uses_actual_units_and_a_physical_example(capsys, tmp_path):
    with pytest.raises(SystemExit) as exc:
        cli.main(["xdlvo", "--help"])
    assert exc.value.code == 0
    help_text = capsys.readouterr().out
    assert help_text.count("mV") >= 2
    angles = re.search(r"\{[^{}]*theta_diiodo[^{}]*\}", help_text, re.S)[0]
    assert cli.main(["xdlvo", "--angles", angles, "--output", str(tmp_path)]) == 0
    assert (tmp_path / "xdlvo_energy.png").is_file()
    assert "全程吸引" not in capsys.readouterr().out


@pytest.mark.parametrize("angles", ["[1,2]", "{}", "[1,2,3,4]", "null"])
def test_angle_errors_explain_required_order_before_writing(angles, capsys, tmp_path):
    assert cli.main(["xdlvo", "--angles", angles, "--output", str(tmp_path)]) != 0
    assert "theta_form" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


def test_channel_parser_shared_with_gui():
    gui = pytest.importorskip("labtoolbox.gui")
    assert gui.parse_channel is cli._channel_arg
    assert gui.parse_channel("  ") is None
    assert gui.parse_channel(" zsr ") == "zsr"
    assert gui.parse_channel(" 3 ") == 3
    with pytest.raises(ValueError):
        gui.parse_channel("-1")


def test_gui_numeric_errors_are_displayed_without_running_an_analysis(monkeypatch):
    gui = pytest.importorskip("labtoolbox.gui")
    app = gui.LabToolboxApp.__new__(gui.LabToolboxApp)
    app.lang = "en"
    errors = []
    monkeypatch.setattr(gui.messagebox, "showerror", lambda title, text: errors.append(text))
    app._invoke(lambda: float("bad-number"))
    assert len(errors) == 1 and "bad-number" in errors[0]


def test_all_commands_have_a_parser_and_no_stale_examples():
    parser = cli.build_parser()
    sub = next(a for a in parser._actions if a.dest == "command")
    assert set(sub.choices) == set(cli.COMMANDS)
    assert "61.5" not in (ROOT / "labtoolbox/gui.py").read_text(encoding="utf-8")


def test_wheel_declares_macro_and_runtime_excel_reader():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf8")
    assert "count_livedead.ijm" in text
    assert "xlrd" in text
    assert "igor2" in text


def test_nonpositive_pixel_scale_cannot_create_a_valid_measurement(tmp_path):
    from labtoolbox.cli import build_parser
    with pytest.raises(SystemExit):
        build_parser().parse_args(["surfmetrics", "--file", "a.ibw", "--px", "-1"])
    with pytest.raises(SystemExit):
        build_parser().parse_args(["surfmetrics", "--file", "a", "--folder", str(tmp_path)])

def test_unreadable_archive_fails_bundle_verification(tmp_path, monkeypatch):
    from scripts import verify_bundle
    monkeypatch.setattr(verify_bundle, "failures", [])
    bad = tmp_path / "broken.exe"
    bad.write_bytes(b"not a PyInstaller archive")
    verify_bundle.check_igor(bad)
    assert verify_bundle.failures


def test_wheel_macro_search_includes_its_install_prefix(tmp_path, monkeypatch):
    from labtoolbox.livedead_cellcounter import cellcounter
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    root = tmp_path / "share" / "labtoolbox" / "imagej"
    root.mkdir(parents=True)
    macro = root / "count_livedead.ijm"
    macro.touch()
    assert str(macro) in cellcounter._macro_candidates()


def test_build_includes_version_metadata_and_uses_native_icon():
    spec = (ROOT / "labtoolbox.spec").read_text(encoding="utf8")
    assert "app-version.txt" in spec
    assert "igor2.binarywave" in spec
    assert '".icns" if sys.platform == "darwin" else ".ico"' in spec

def test_argument_parsing_needs_no_scientific_runtime():
    cmd = [sys.executable, "-S", "-c",
           "from labtoolbox import cli; print(cli.build_parser().prog)"]
    run = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=15)
    assert run.returncode == 0, run.stderr
    assert run.stdout.strip() == "labtoolbox"


def test_gui_and_cli_do_not_override_automatic_sem_calibration():
    gui = pytest.importorskip("labtoolbox.gui")
    assert gui.DEFAULT_SEM_PIXEL_NM == ""
    args = cli.build_parser().parse_args(["sem-texture", "--folder", "sample"])
    assert args.pixel_nm is None


def test_engine_search_does_not_depend_on_the_builders_profile(monkeypatch, tmp_path):
    from labtoolbox.livedead_cellcounter import cellcounter as cc
    monkeypatch.setenv("LABTOOLBOX_IMAGEJ_DIR", str(tmp_path))
    assert cc.imagej_dir_candidates()[0] == str(tmp_path)
    assert not any("users" in p.lower().replace("\\", "/").split("/") for p in cc.IMAGEJ_CANDIDATES)


def test_engine_discovery_needs_a_runtime_and_macro(monkeypatch):
    from labtoolbox.livedead_cellcounter import cellcounter as cc
    monkeypatch.setattr(cc, "imagej_dir_candidates", lambda: ["extracted", "complete"])
    monkeypatch.setattr(cc, "find_imagej_jar", lambda _: "ij.jar")
    monkeypatch.setattr(cc, "find_java", lambda directory: None if directory == "extracted" else "java")
    assert cc.find_imagej()["dir"] == "complete"
    monkeypatch.setattr(cc, "find_macro", lambda _: None)
    assert cc.imagej_status()["found"] is False


def test_unknown_engine_is_not_silently_treated_as_opencv(tmp_path):
    from labtoolbox.livedead_cellcounter import run
    with pytest.raises(ValueError, match="backend"):
        run(tmp_path, output_dir=tmp_path, backend="typo")
