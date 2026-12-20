"""Regression tests for SEM field identity keys.

The synthetic nanopillar tree nests images as coupon/field/file. Field names
such as ``1/999.bmp`` are reused. The identity must retain the coupon.
"""
import csv
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from labtoolbox.semtexture import texture
from scripts import sem_quality_multimethod_figs_20261123 as figures


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts" / "sem_quality_multimethod_20261123.py"
_spec = spec_from_file_location("sem_quality_multimethod_stage1", SOURCE)
_module = module_from_spec(_spec)
_spec.loader.exec_module(_module)


def test_sem_folders_can_move_without_editing_either_stage(tmp_path, monkeypatch):
    from labtoolbox.semtexture import benchmark

    monkeypatch.setenv("LABTOOLBOX_SEM_ROOT", str(tmp_path))
    monkeypatch.delenv("LABTOOLBOX_SEM_515NM_LIPSS", raising=False)
    monkeypatch.setenv("LABTOOLBOX_SEM_650NM_NP", str(tmp_path / "custom"))
    folders = benchmark.image_directories()
    assert Path(folders["515nm_LIPSS"]) == tmp_path / "515nm_LIPSS"
    assert Path(folders["650nm_NP"]) == tmp_path / "custom"


def test_nanopillar_identity_keeps_coupon_and_field():
    a = _module.dataset_identity(
        r"fixtures\Nanopillars\901N\1\999.bmp",
        "650nm_NP",
    )
    b = _module.dataset_identity(
        r"fixtures\Nanopillars\902N\1\999.bmp",
        "650nm_NP",
    )
    assert a == ("901N", "901N/1/999.bmp")
    assert b == ("902N", "902N/1/999.bmp")
    assert a != b


def test_lipss_identity_keeps_coupon_for_repeated_filenames():
    identity = _module.dataset_identity(
        r"fixtures\LIPSS\903L\999.bmp",
        "650nm_LIPSS",
    )
    assert identity == ("903L", "903L/999.bmp")


def test_515_identity_uses_image_name_without_fake_coupon():
    identity = _module.dataset_identity(
        r"fixtures\LIPSS_regions\904-1_e.bmp",
        "515nm_LIPSS",
    )
    assert identity == ("", "904-1_e.bmp")


def _images(root):
    _, x = np.indices((256, 256))
    for name, period in (("901N", 12), ("902N", 16)):
        folder = root / name / "1"
        folder.mkdir(parents=True)
        z = 130 + 42 * np.sin(2 * np.pi * x / period)
        if name == "902N":
            z[:70, :70] = 0  # invalid: must not borrow the previous image's tile
        Image.fromarray(z.astype(np.uint8)).save(folder / "999.bmp")


def test_full_pipeline_keeps_fields_independent(tmp_path, monkeypatch):
    root, out = tmp_path / "raw", tmp_path / "out"
    _images(root)
    label = "650nm_NP"
    monkeypatch.setattr(_module, "GROUPS", [(label, str(root / "*/*/*.bmp"), (240, 800), False)])
    assert _module.main(["--out", str(out)]) == 0
    tiles, rows, _ = figures.load(out)
    assert {r["field"] for r in rows} == {"901N/1/999.bmp", "902N/1/999.bmp"}
    for row in rows:
        block = figures.tiles_of(tiles, label, row["field"])
        assert {t["coupon"] for t in block} == {row["coupon"]}
        assert int(row["n_tiles"]) == len(block) > 0
        assert float(row["psd_area_prom"]) == pytest.approx(np.nanmean([t["prom2d"] for t in block]))
        assert float(row["S1_green"]) == pytest.approx(np.mean([t["class_S1"] == 2 for t in block]))
        assert int(row["tile_px"]) == 64
    assert int(rows[1]["n_tiles"]) < int(rows[0]["n_tiles"])
    assert len(list(out.rglob("*.png"))) == 2


def test_legacy_ambiguous_file_is_not_guessed(tmp_path, monkeypatch):
    _images(tmp_path)
    monkeypatch.setitem(figures.GROUP_DIRS, "650nm_NP", str(tmp_path))
    assert figures.find_image_file("650nm_NP", "1/999.bmp") is None
    assert Path(figures.find_image_file("650nm_NP", "902N/1/999.bmp")) == tmp_path / "902N/1/999.bmp"


def test_consistency_run_cannot_overwrite_repeated_names(tmp_path):
    root, out = tmp_path / "raw", tmp_path / "out"
    _images(root)
    result = texture.run(str(root), output_dir=str(out), verbose=False)
    assert set(result["df"]["coupon"]) == {"901N", "902N"}
    with open(result["tiles_csv"], encoding="utf-8-sig") as fh:
        assert {r["field"] for r in csv.DictReader(fh)} == {"901N/1/999.bmp", "902N/1/999.bmp"}
    assert len(list(out.rglob("*_map.png"))) == 2


def test_constant_rank_is_undefined_and_ties_share_rank():
    assert np.isnan(figures.spearman([1, 1, 1], [1, 2, 3]))
    assert figures.spearman([1, 1, 2], [1, 2, 3]) == pytest.approx(np.sqrt(3) / 2)


def test_map_covers_actual_pixels_and_excludes_remainder():
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots()
    try:
        figures.map_axes(ax, np.zeros((78, 170)), [{"y0": 0, "x0": 70, "class_S1": 2, "tile_px": 70}],
                         "class_S1", 64)
        overlay = ax.images[-1].get_array()
        assert overlay.shape == (78, 170)
        assert overlay[69, 139] == 2
        assert np.ma.is_masked(overlay[70, 139]) and np.ma.is_masked(overlay[69, 140])
    finally:
        plt.close(fig)

def test_report_counts_the_relative_keys_and_uses_actual_window_size(tmp_path, monkeypatch):
    root, out = tmp_path / "raw", tmp_path / "out"
    _images(root)
    label = "650nm_NP"
    monkeypatch.setattr(_module, "GROUPS", [(label, str(root / "*/*/*.bmp"), (240, 800), False)])
    _module.main(["--out", str(out), "--tile-um", "2.5"])
    tiles, rows, calib = figures.load(out)
    figures.write_report(out, tiles, rows, calib, {}, np.eye(6))
    md = (out / "report_en.md").read_text(encoding="utf8")
    assert "2 fields, 2" in md and "2.5" in md
    assert "6 % or 60 %" not in md
    docx = pytest.importorskip("docx")
    from scripts import build_sem_multimethod_report as report
    artifact = docx.Document(report.build(out, {}))
    text = " ".join(p.text for p in artifact.paragraphs)
    assert "2.5 µm" in text and "18.2 / 14.3" not in text
    assert "a few per cent" not in text and "twentyfold" not in text


@pytest.mark.parametrize("fault", ["identity", "coords", "class", "fraction"])
def test_reports_reject_misaligned_tables_even_if_lengths_match(tmp_path, monkeypatch, fault):
    root, out = tmp_path / "raw", tmp_path / "out"
    _images(root)
    monkeypatch.setattr(_module, "GROUPS", [("650nm_NP", str(root / "*/*/*.bmp"), (240, 800), False)])
    _module.main(["--out", str(out)])
    path = out / ("per_image.csv" if fault == "fraction" else "tiles_metrics.csv")
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if fault == "identity":
        rows[0]["coupon"] = "foreign"
    elif fault == "coords":
        rows[0].update({k: rows[1][k] for k in ["y0", "x0"]})
    elif fault == "class":
        rows[0]["class_S2"] = "-1"
    else:
        rows[0]["S5_green"] = ""
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError):
        figures.load(out)
    pytest.importorskip("docx")
    from scripts import build_sem_multimethod_report as report
    with pytest.raises(ValueError):
        report.load(out)


@pytest.mark.parametrize("relative", [False, True])
def test_data_folder_does_not_reingest_its_own_qc_output(tmp_path, monkeypatch, relative):
    _images(tmp_path)
    if relative:
        monkeypatch.chdir(tmp_path)
        tmp_path = Path(".")
    out = tmp_path / "analysis"
    result = texture.run(str(tmp_path), output_dir=str(out), verbose=False)
    assert result["n_images"] == 2
    again = texture.run(str(tmp_path), output_dir=str(out), verbose=False, figures=False)
    assert again["n_images"] == 2
    assert "901N/1/999.bmp" in Path(result["markdown"]).read_text(encoding="utf-8")
