# -*- coding: utf-8 -*-
"""Tests for the naming assistant (offline: no network, no real images)."""
import os
import tempfile
import unittest

import pandas as pd

from labtoolbox.naming import (AIError, load_ai_config, make_parse_fn, parse_path,
                               plan_folder, plan_summary, plan_to_livedead,
                               read_plan_csv, save_ai_config, write_plan_csv)
from labtoolbox.naming import llm, schema
from labtoolbox.livedead_cellcounter.cellcounter import LiveDeadCellCounter


class RuleParsingTest(unittest.TestCase):
    def test_layered_650nm_style(self):
        r = parse_path("E.coli/repeat 1/3h/1-g2.tif")
        self.assertEqual((r["species"], r["repeat"], r["time_h"]), ("E. coli", 1, 3.0))
        self.assertEqual((r["condition"], r["channel"], r["field_no"]), ("Area 1", "g", 2))
        self.assertGreaterEqual(r["confidence"], 0.9)

    def test_control_and_named_conditions(self):
        r = parse_path("repeat2/5h/c-r3.tif")
        self.assertEqual((r["condition"], r["channel"], r["field_no"]), ("Control", "r", 3))
        self.assertEqual((r["repeat"], r["time_h"]), (2, 5.0))
        r = parse_path("2026.7.8/1h/l-g1.tif")
        self.assertEqual(r["condition"], "LIPSS")
        self.assertEqual(r["time_h"], 1.0)

    def test_dry_route_and_decimal_time(self):
        r = parse_path("3.5dry-g1.tif")
        self.assertEqual((r["time_h"], r["dry"], r["channel"], r["field_no"]),
                         (3.5, True, "g", 1))
        r = parse_path("5hdry-r4.tif")
        self.assertEqual((r["time_h"], r["dry"], r["channel"], r["field_no"]),
                         (5.0, True, "r", 4))
        r = parse_path("3.5-wet_r5.tif")
        self.assertEqual((r["time_h"], r["dry"], r["channel"], r["field_no"]),
                         (3.5, False, "r", 5))

    def test_bare_number_becomes_time_without_time_folders(self):
        r = parse_path("5-r2.tif")
        self.assertEqual((r["time_h"], r["condition"], r["channel"], r["field_no"]),
                         (5.0, None, "r", 2))
        # but with a time folder present the number is the legacy area code
        r = parse_path("repeat 1/1h/1-r2.tif")
        self.assertEqual((r["time_h"], r["condition"]), (1.0, "Area 1"))

    def test_green_red_words_and_typo_names(self):
        r = parse_path("1_green3.tif")
        self.assertEqual((r["channel"], r["field_no"]), ("g", 3))
        r = parse_path("repeat1/1h/1-red4.tif")
        self.assertEqual((r["channel"], r["field_no"]), ("r", 4))

    def test_unknown_names_are_flagged_not_guessed(self):
        for name in ("random_name.tif", "DSC_0042.tif"):
            r = parse_path(name)
            self.assertIsNone(r["channel"])
            self.assertLess(r["confidence"], 0.3)
        r = parse_path("E.coli/repeat 1/24h/1-1.tif")  # single-channel series
        self.assertIsNone(r["channel"])
        self.assertLess(r["confidence"], 0.5)
        r = parse_path("E.coli/repeat 2/24h-dyeaftercleaning/1-g1.tif")
        self.assertLess(r["confidence"], 0.8)
        self.assertIn("dyeaftercleaning", r["note"])


class SchemaCoercionTest(unittest.TestCase):
    def test_llm_record_is_validated(self):
        rec = schema.coerce_llm_record({
            "species": "ecoli", "repeat": "2", "time_h": "3.5", "condition": "ctrl",
            "channel": "GREEN", "field_no": 4.0, "dry": "dry", "confidence": 1.7,
            "note": "x"})
        self.assertEqual(rec["species"], "E. coli")
        self.assertEqual((rec["repeat"], rec["time_h"], rec["field_no"]), (2, 3.5, 4))
        self.assertEqual((rec["condition"], rec["channel"], rec["dry"]),
                         ("Control", "g", True))
        self.assertEqual(rec["confidence"], 1.0)

    def test_bad_llm_values_become_none(self):
        rec = schema.coerce_llm_record({"channel": "blue", "time_h": "abc",
                                        "repeat": -3, "field_no": "x",
                                        "species": "", "condition": None})
        for k in ("channel", "time_h", "repeat", "field_no", "species", "condition"):
            self.assertIsNone(rec[k], k)

    def test_condition_to_area_code(self):
        self.assertEqual(schema.condition_to_area_code("Control"), "c")
        self.assertEqual(schema.condition_to_area_code("LIPSS"), "1")
        self.assertEqual(schema.condition_to_area_code("Nanopillar"), "2")
        self.assertEqual(schema.condition_to_area_code("Area 3"), "3")
        self.assertEqual(schema.condition_to_area_code(None), "c")
        self.assertEqual(schema.condition_to_area_code("Residue", used={"1", "2"}), "3")


class _FakeEngine:
    def __init__(self):
        self.calls = []

    def count_live_dead(self, img):
        self.calls.append(os.path.basename(img))
        return {"green": 10, "red": 5}


class PlanPipelineTest(unittest.TestCase):
    def _make_tree(self, root):
        """Tiny fake dataset mirroring the wet-vs-dry control naming."""
        for fn in ("3-g1.tif", "3-r1.tif", "3.5-g1.tif", "3.5-r1.tif",
                   "3.5dry-g1.tif", "3.5dry-r1.tif", "5h-r1.tif", "5-g1.tif",
                   "5hdry-g1.tif", "5hdry-r1.tif", "7h-g1.tif", "7h-r1.tif"):
            with open(os.path.join(root, "repeat 1", fn), "wb") as fh:
                fh.write(b"")
        # analysis output folders / figures must be ignored
        os.makedirs(os.path.join(root, "imagej_counts", "qc"), exist_ok=True)
        with open(os.path.join(root, "imagej_counts", "qc", "3-g1_qc.png"), "wb") as fh:
            fh.write(b"")
        os.makedirs(os.path.join(root, "figures"), exist_ok=True)
        with open(os.path.join(root, "figures", "drycontrol_wet_vs_dry.png"), "wb") as fh:
            fh.write(b"")

    def test_plan_and_structure(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "repeat 1"))
            self._make_tree(tmp)
            df = plan_folder(tmp)
            self.assertEqual(len(df), 12)                 # figures/qc skipped
            self.assertTrue((df["status"] == "ok").all())
            s = plan_summary(df)
            self.assertEqual((s["n"], s["ok"], s["check"]), (12, 12, 0))

            packed = plan_to_livedead(df, tmp)
            times = packed["structure"]["repeat 1"]
            # wet and air-dried at the same contact time must stay separate
            self.assertEqual(sorted(times), ["3.5h", "3.5h-dry", "3h", "5h", "5h-dry", "7h"])
            self.assertEqual(packed["n_used"], 12)

            c = LiveDeadCellCounter(engine=_FakeEngine(), parse_fn=make_parse_fn(packed))
            out = c.count_all(packed["structure"], verbose=False)
            self.assertEqual(len(out), 6)                 # 6 pairs
            self.assertTrue((out["live"] == 10).all() and (out["dead"] == 5).all())
            self.assertEqual(set(out["area"]), {"c"})

    def test_layered_dataset_species_stay_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            for sp, rep, t, fn in (("E.coli", "repeat 1", "3h", "1-g1.tif"),
                                   ("E.coli", "repeat 1", "3h", "1-r1.tif"),
                                   ("S.aureus", "repeat 1", "3h", "1-g1.tif"),
                                   ("S.aureus", "repeat 1", "3h", "1-r1.tif")):
                d = os.path.join(tmp, sp, rep, t)
                os.makedirs(d, exist_ok=True)
                with open(os.path.join(d, fn), "wb") as fh:
                    fh.write(b"")
            df = plan_folder(tmp)
            packed = plan_to_livedead(df, tmp)
            self.assertEqual(sorted(packed["structure"]),
                             ["E. coli | repeat 1", "S. aureus | repeat 1"])
            c = LiveDeadCellCounter(engine=_FakeEngine(), parse_fn=make_parse_fn(packed))
            out = c.count_all(packed["structure"], verbose=False)
            self.assertEqual(len(out), 2)                 # one pair per species

    def test_csv_roundtrip_and_manual_fix(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "repeat 1", "3h"))
            for fn in ("blob_a.tif", "blob_b.tif"):
                with open(os.path.join(tmp, "repeat 1", "3h", fn), "wb") as fh:
                    fh.write(b"")
            df = plan_folder(tmp)
            self.assertEqual(int((df["status"] == "check").sum()), 2)
            csv_path = os.path.join(tmp, "plan.csv")
            write_plan_csv(df, csv_path)
            # the user fills the channel / field by hand in the CSV
            df2 = pd.read_csv(csv_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
            df2.loc[0, ["channel", "field_no"]] = ["g", "1"]
            df2.loc[1, ["channel", "field_no"]] = ["r", "1"]
            df2.to_csv(csv_path, index=False, encoding="utf-8-sig")
            fixed = read_plan_csv(csv_path)
            self.assertEqual(int((fixed["status"] == "ok").sum()), 2)
            packed = plan_to_livedead(fixed, tmp)
            self.assertEqual(packed["n_used"], 2)
            c = LiveDeadCellCounter(engine=_FakeEngine(), parse_fn=make_parse_fn(packed))
            out = c.count_all(packed["structure"], verbose=False)
            self.assertEqual(len(out), 1)


class LlmConfigTest(unittest.TestCase):
    def test_config_roundtrip_and_env_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "ai.json")
            old = {k: os.environ.pop(k, None) for k in
                   ("LABTOOLBOX_AI_BASE_URL", "LABTOOLBOX_AI_MODEL", "LABTOOLBOX_AI_API_KEY")}
            try:
                save_ai_config({"base_url": "https://api.deepseek.com/v1",
                                "model": "deepseek-chat", "api_key": "sk-test"}, p)
                cfg = load_ai_config(p)
                self.assertEqual(cfg["model"], "deepseek-chat")
                self.assertTrue(llm.is_configured(cfg))
                os.environ["LABTOOLBOX_AI_MODEL"] = "from-env"
                self.assertEqual(load_ai_config(p)["model"], "from-env")
                cfg["api_key"] = ""
                self.assertFalse(llm.is_configured(cfg))
                cfg["base_url"] = "http://localhost:11434/v1"
                self.assertTrue(llm.is_configured(cfg))   # local model needs no key
            finally:
                for k, v in old.items():
                    os.environ.pop(k, None)
                    if v is not None:
                        os.environ[k] = v

    def test_endpoint_building(self):
        self.assertEqual(llm.endpoint("https://api.deepseek.com/v1"),
                         "https://api.deepseek.com/v1/chat/completions")
        self.assertEqual(llm.endpoint("https://x.org/v1/"),
                         "https://x.org/v1/chat/completions")
        self.assertEqual(llm.endpoint("http://localhost:11434/v1/chat/completions"),
                         "http://localhost:11434/v1/chat/completions")
        self.assertEqual(llm.endpoint("https://api.openai.com"), "https://api.openai.com/v1/chat/completions")
        with self.assertRaises(AIError):
            llm.endpoint("ftp://bad")
        with self.assertRaises(AIError):
            llm.endpoint("")

    def test_parse_json_text_fences(self):
        self.assertEqual(llm.parse_json_text('```json\n[{"i": 0}]\n```'), [{"i": 0}])
        self.assertEqual(llm.parse_json_text('here: [1, 2] done'), [1, 2])
        with self.assertRaises(AIError):
            llm.parse_json_text("not json at all")


if __name__ == "__main__":
    unittest.main()
