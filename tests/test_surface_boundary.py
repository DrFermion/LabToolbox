"""Physical axes, file identity and automatic channel selection."""
import numpy as np
import pytest

from labtoolbox.surfmetrics import surfmetrics as sm


def test_rectangular_pixels_use_column_pitch_for_x_and_row_pitch_for_y():
    y, x = np.indices((5, 6))
    z = 3 * x + 2 * y
    result = sm.surface_metrics(z, px=3, py=1)
    assert result["Sdr_pct"] == pytest.approx((np.sqrt(1 + 1 + 4) - 1) * 100)
    assert result["Sproj_um2"] == pytest.approx(5 * 4 * 3 / 1e6)


@pytest.mark.parametrize("grid,px,py", [(np.ones((1, 2)), 1, 2), (np.ones((3, 3)), 0, 1),
                                       (np.ones((2, 2)), 1, -2), (np.full((2, 2), np.nan), 1, 2)])
def test_invalid_grids_do_not_produce_roughness(grid, px, py):
    with pytest.raises(ValueError):
        sm.surface_metrics(grid, px, py)


def test_xyz_and_csv_use_coordinates_instead_of_file_order(tmp_path):
    data = [(1, 1, 4), (1, 0, 2), (0, 0, 1), (0, 1, 3)]
    for ext, sep in ((".xyz", " "), (".csv", ",")):
        path = tmp_path / ("scan" + ext)
        np.savetxt(path, data, delimiter=sep)
        grid, _, _ = sm.load_heightmap(path)
        np.testing.assert_array_equal(grid, [[1, 2], [3, 4]])
        np.savetxt(path, data[:-1] + data[:1], delimiter=sep)
        with pytest.raises(ValueError):
            sm.load_heightmap(path)


def test_png_is_read_as_an_image_not_a_tiff(tmp_path):
    from PIL import Image
    raw = np.arange(16, dtype=np.uint8).reshape(4, 4)
    path = tmp_path / "scan.png"
    Image.fromarray(raw).save(path)
    np.testing.assert_array_equal(sm.load_heightmap(path)[0], raw)


def test_ibw_note_and_blank_labels_preserve_channel_positions(monkeypatch, tmp_path):
    reader = pytest.importorskip("igor2.binarywave")
    z = np.arange(16, dtype=float).reshape(4, 4) * 1e-9
    wave = {"wave": {"wData": np.stack([2*z, 3*z, z], axis=2),
                     "labels": [[], [], [b"", b"HeightRetrace", b"", b"ZSensorRetrace"], []],
                     "note": b"Channel3DataType: ZSensor\rChannel1DataType: Height\rScanSize: 1e-6"}}
    monkeypatch.setattr(reader, "load", lambda _: wave)
    path = tmp_path / "fixture.ibw"
    assert sm.resolve_channel(path, "zsr") == 2
    wave["wave"]["labels"] = []
    assert sm.resolve_channel(path, "zsr") == 2
    array, px, py = sm.load_heightmap(path)
    np.testing.assert_allclose(array, z * 1e9)
    assert px == py == pytest.approx(250)
    with pytest.raises(ValueError):
        sm.load_heightmap(path, -1)


def test_auto_selects_retrace_instead_of_trace(monkeypatch, tmp_path):
    reader = pytest.importorskip("igor2.binarywave")
    z = np.arange(16).reshape(4, 4) * 1e-9
    wave = {"wave": {"wData": np.stack([3*z, z], axis=2),
                     "labels": [[], [], [b"", b"ZSensorTrace", b"ZSensorRetrace"]]}}
    monkeypatch.setattr(reader, "load", lambda _: wave)
    array, _, _ = sm.load_heightmap(tmp_path / "fixture.ibw")
    np.testing.assert_allclose(array, z * 1e9)


def test_batch_never_reuses_first_index_for_a_different_channel(tmp_path, monkeypatch):
    reader = pytest.importorskip("igor2.binarywave")
    z = np.arange(16).reshape(4, 4) * 1e-9

    def load(path):
        swap = str(path).endswith("b.ibw")
        labels = [b"HeightRetrace", b"ZSensorRetrace"]
        arrays = [10*z, z]
        return {"wave": {"wData": np.stack(arrays[::-1] if swap else arrays, axis=2),
                         "labels": [[], [], [b""] + (labels[::-1] if swap else labels)],
                         "note": b"ScanSize: 1e-6"}}

    monkeypatch.setattr(reader, "load", load)
    with pytest.raises(ValueError, match="索引"):
        sm.run(file=[str(tmp_path / "a.ibw"), str(tmp_path / "b.ibw")], output_dir=tmp_path)
    assert not list(tmp_path.glob("*.png"))


def test_output_name_collision_fails_before_writing(tmp_path):
    paths = [str(tmp_path / folder / "same.txt") for folder in ["A", "B"]]
    with pytest.raises(ValueError, match="[Dd]uplicate"):
        sm.run(file=paths, output_dir=tmp_path)


def test_missing_gwyddion_row_cannot_be_reported_as_valid(tmp_path, monkeypatch):
    p = tmp_path / "test.txt"
    np.savetxt(p, np.arange(16).reshape(4, 4))
    monkeypatch.setattr(sm, "gwy_batch_wsl", lambda *a, **k: [])
    with pytest.raises(ValueError, match="Gwyddion"):
        sm.run(file=str(p), output_dir=tmp_path, px=1, backend="gwyddion", profiles=False)

def test_scalar_wave_has_only_index_zero_and_no_zsr_label(tmp_path, monkeypatch):
    reader = pytest.importorskip("igor2.binarywave")
    data = np.arange(16.).reshape(4, 4)
    monkeypatch.setattr(reader, "load", lambda _: {"wave": {"wData": data}})
    path = tmp_path / "scalar.ibw"
    assert sm.resolve_channel(path, 0) == 0
    np.testing.assert_array_equal(sm.load_heightmap(path, channel=0)[0], data)
    for want in (1, -1, "zsr"):
        with pytest.raises(ValueError):
            sm.load_heightmap(path, want)
    out = sm.run(file=str(path), output_dir=tmp_path, channel=0, px=10, profiles=False)
    assert len(out["results"]) == 1


@pytest.mark.parametrize("suffix", [".tif", ".png", ".txt", ".csv"])
def test_channel_selection_is_not_silently_ignored(tmp_path, suffix):
    path = tmp_path / ("map" + suffix)
    with pytest.raises(ValueError, match="IBW"):
        sm.load_heightmap(path, channel="zsr")
    with pytest.raises(ValueError, match="IBW"):
        sm.run(file=str(path), output_dir=tmp_path, channel=0, px=1)
