"""The architecture diagram: the config, the checks on the table and the page.

    python -m unittest discover -s tools -p "test_*.py"

The method is in guides/architecture-diagram.md (references/ in the skill).
The tests use the small example in tools/examples/architecture/: a weather
station network with a stack, a loop, a band, two flows, one placement facet
and two colour facets. They need no pandoc and no browser.
"""
from __future__ import annotations

import copy
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
EXAMPLE = TOOLS / "examples" / "architecture"
sys.path.insert(0, str(TOOLS))

import architecture_map as am  # noqa: E402


def example_config() -> dict:
    return am.read_config(EXAMPLE / "architecture.json")


class Example(unittest.TestCase):
    """A copy of the example in a temporary folder, to change one thing."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        shutil.copytree(EXAMPLE, self.root, dirs_exist_ok=True)
        self.cfg = am.read_config(self.root / "architecture.json")
        self.text = (self.root / "architecture.tsv").read_text(encoding="utf-8")

    def rows(self, text: str | None = None, cfg: dict | None = None) -> list[dict]:
        path = self.root / "architecture.tsv"
        path.write_text(self.text if text is None else text, encoding="utf-8")
        return am.load(path, cfg or self.cfg)

    def errors(self, text: str | None = None, cfg: dict | None = None) -> list[str]:
        cfg = cfg or self.cfg
        path = self.root / "architecture.tsv"
        path.write_text(self.text if text is None else text, encoding="utf-8")
        return am.check(am.load(path, cfg), cfg, self.root / "content")


class Config(unittest.TestCase):
    def test_example_config_has_no_errors(self) -> None:
        self.assertEqual(am.config_errors(example_config()), [])

    def test_columns_are_the_fixed_ones_then_one_per_facet(self) -> None:
        self.assertEqual(am.columns(example_config()),
                         ["id", "parent", "label", "line", "examples", "link",
                          "runs", "rate", "owner"])

    def test_defaults_fill_limits_and_logical(self) -> None:
        cfg = json.loads((EXAMPLE / "architecture.json").read_text(encoding="utf-8"))
        del cfg["limits"]
        del cfg["logical"]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.json"
            p.write_text(json.dumps(cfg), encoding="utf-8")
            got = am.read_config(p)
        self.assertEqual(got["limits"], {"label_words": 4, "line_words": 25, "examples": 4})
        self.assertEqual(got["logical"]["label"], "Logical")
        self.assertEqual(am.config_errors(got), [])

    def test_each_config_rule_fails(self) -> None:
        def changed(fn) -> dict:
            cfg = copy.deepcopy(example_config())
            fn(cfg)
            return cfg

        def set_(path, value):
            def fn(cfg):
                obj = cfg
                for k in path[:-1]:
                    obj = obj[k]
                obj[path[-1]] = value
            return fn

        cases = {
            "role must be one of": set_(["groups", 0, "role"], "tower"),
            "no group with role stack or loop": lambda c: c.update(
                groups=[g for g in c["groups"] if g["role"] not in ("stack", "loop", "flows")]),
            "between must name two": set_(["groups", 3, "between"], ["station", "concerns"]),
            "the first on the left": set_(["groups", 3, "between"], ["service", "station"]),
            "duplicate group id": set_(["groups", 1, "id"], "station"),
            "kind must be one of": set_(["facets", 0, "kind"], "shape"),
            "column clashes": set_(["facets", 0, "column"], "label"),
            "duplicate facet id": set_(["facets", 1, "id"], "deployment"),
            "duplicate value": set_(["facets", 0, "values", 1, "code"], "cloud"),
            "no values": set_(["facets", 0, "values"], []),
            "colour must be": set_(["facets", 1, "values", 0, "colour"], "red"),
            "no colour": lambda c: c["facets"][1]["values"][0].pop("colour"),
            "no tag": lambda c: c["facets"][2]["values"][0].pop("tag"),
            "parent must be": set_(["facets", 1, "parent"], "last"),
            "mixed must be one of": set_(["facets", 2, "parent"], "same-or-mixed"),
            "depths": set_(["depths"], ["A", "B", "C", "D"]),
            "unknown group in names": set_(["names", "tables"], {"nowhere": "Layer"}),
            "id must be": set_(["facets", 0, "id"], "Deploy Ment"),
        }
        for expected, fn in cases.items():
            with self.subTest(expected):
                errors = am.config_errors(changed(fn))
                self.assertTrue(any(expected in e for e in errors), errors)

    def test_flows_may_join_columns_that_are_not_neighbours(self) -> None:
        cfg = copy.deepcopy(example_config())
        cfg["groups"].insert(1, {"id": "middle", "role": "stack"})
        self.assertEqual(am.config_errors(cfg), [])


class TableCheck(Example):
    def test_example_table_passes(self) -> None:
        rows = self.rows()
        self.assertEqual(am.check(rows, self.cfg, self.root / "content"), [])
        adc = next(r for r in rows if r["id"] == "fw-sampling-adc")
        self.assertEqual(adc["depth"], 3)
        self.assertEqual(adc["group"], "station")
        self.assertEqual(adc["where"], "Architecture › Firmware")

    def test_header_must_match_the_config(self) -> None:
        with self.assertRaises(SystemExit):
            self.rows(self.text.replace("\towner\n", "\tsupplier\n", 1))

    def test_each_rule_fails(self) -> None:
        t = self.text
        link = "20-reports/architecture.md#"
        cases = {
            # values
            "runs 'moon' is not one of": t.replace(
                "Shows the latest readings on a small screen.\t\t" + link + "applications\tstation",
                "Shows the latest readings on a small screen.\t\t" + link + "applications\tmoon"),
            "rate must be one of": t.replace("#ingest\tcloud\tnone\t", "#ingest\tcloud\tsoon\t"),
            "owner must be one of": t.replace("\tslow\tvendor\n", "\tslow\tus\n", 1),
            "no runs": t.replace("each hour.\t\t" + link + "forecast\tcloud\t",
                                 "each hour.\t\t" + link + "forecast\t\t"),
            # placement rules
            "exactly one place": t.replace("number.\t\t" + link + "firmware\tstation",
                                           "number.\t\t" + link + "firmware\tstation,cloud"),
            "but its parent": t.replace("Holds the readings until the archive stores them.\tMQTT\t"
                                        + link + "ingest\tcloud",
                                        "Holds the readings until the archive stores them.\tMQTT\t"
                                        + link + "ingest\tstation"),
            "but none of its children does": t.replace(
                "the weather.\t\t" + link + "sensors\tsensor", "the weather.\t\t" + link
                + "sensors\tsensor,cloud"),
            "applies everywhere, so it has no runs": t.replace(
                "radio link?\tsigned firmware\t" + link + "security\t",
                "radio link?\tsigned firmware\t" + link + "security\tcloud"),
            # colour rule: the parent's rate is the first of its children's
            "but its first child value is": t.replace(
                "talks to the service.\t\t" + link + "firmware\tstation\tfast",
                "talks to the service.\t\t" + link + "firmware\tstation\tslow"),
            # words and structure
            "label has more than 4 words": t.replace("\tADC driver\t", "\tThe analogue to digital driver\t"),
            "line has more than 25 words": t.replace("Wakes the sampler once a second.",
                                                     " ".join(["word"] * 26)),
            "more than 4 examples": t.replace("\tSMS\t", "\tA; B; C; D; E\t"),
            "citation or glossary markup": t.replace("Wakes the sampler", "Wakes [@x] the sampler"),
            "a row with no parent must be one of": t + "extra\t\tExtra\t\t\t\t\t\t\n",
            "deeper than Components": t + ("deep\tfw-sampling-adc\tDeep\tToo deep.\t\t" + link
                                           + "firmware\tstation\tfast\tteam\n"),
            "unknown parent": t.replace("\tfw-sampling\tTimer", "\tfw-sampler\tTimer"),
            "duplicate id": t + ("apps\tstation\tApps\tAgain.\t\t" + link
                                 + "applications\tstation\tslow\tteam\n"),
            "no link": t.replace("A service collects", "A service collects").replace(
                "\t" + link + "forecast\tcloud\tslow\tteam\n", "\t\tcloud\tslow\tteam\n", 1),
            # links and names
            "has no heading": t.replace("#ingest\t", "#nowhere\t", 1),
            "no page": t.replace("20-reports/architecture.md#security", "20-reports/nope.md#security"),
            "its parts must be": t.replace("\tRain gauge\t", "\tRain meter\t"),
            "the rows under it must be": t.replace("\tForecast\tRuns", "\tPrediction\tRuns"),
            "has no row": "\n".join(line for line in t.splitlines()
                                    if not line.startswith("flow")) + "\n",
        }
        for expected, text in cases.items():
            with self.subTest(expected):
                self.assertNotEqual(text, t, "the case changed nothing")
                errors = self.errors(text)
                self.assertTrue(any(expected in e for e in errors), errors)

    def test_no_parent_rule_without_the_setting(self) -> None:
        cfg = copy.deepcopy(self.cfg)
        cfg["facets"][1].pop("parent")
        link = "20-reports/architecture.md#"
        text = self.text.replace("talks to the service.\t\t" + link + "firmware\tstation\tfast",
                                 "talks to the service.\t\t" + link + "firmware\tstation\tslow")
        self.assertEqual(self.errors(text, cfg), [])

    def test_a_linked_name_in_the_report_is_read_as_its_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "report.md"
            report.write_text("| Block | Parts |\n|---|---|\n"
                              "| [Loop](../a/loop.md) | [Step](b.md), Turn |\n", encoding="utf-8")
            self.assertEqual(am.report_names(report), {"Block": {"Loop": ["Step", "Turn"]}})

    def test_report_names_read_from_its_tables(self) -> None:
        report = self.root / "r.md"
        report.write_text(
            "| Layer | Parts | Basis |\n|---|---|---|\n"
            "| Applications | missions, [skills](x.md), user interface | Source A |\n\n"
            "| Block | Parts | Basis |\n|---|---|---|\n"
            "| Training | pre-training, fine-tuning | Source B |\n\n"
            "| Package | Modules |\n|---|---|\n| Core | time, frames |\n", encoding="utf-8")
        self.assertEqual(am.report_names(report),
                         {"Layer": {"Applications": ["missions", "skills", "user interface"]},
                          "Block": {"Training": ["pre-training", "fine-tuning"]}})
        self.assertEqual(am.report_names(report, "Modules"),
                         {"Package": {"Core": ["time", "frames"]}})

    def test_no_name_check_without_names(self) -> None:
        cfg = copy.deepcopy(self.cfg)
        cfg.pop("names")
        self.assertEqual(self.errors(self.text.replace("\tRain gauge\t", "\tRain meter\t"), cfg), [])


class Derived(Example):
    """A parent's blank cell takes the value its children give it: the union
    of their places, or the first of their values when the colour facet says
    "parent": "first-of-children". A filled cell is checked as before."""

    LINK = "20-reports/architecture.md#"

    def blank(self, text: str, row_id: str, col: str) -> str:
        cols = am.columns(self.cfg)
        out = []
        for line in text.splitlines():
            cells = line.split("\t")
            if cells[0] == row_id:
                cells[cols.index(col)] = ""
            out.append("\t".join(cells))
        return "\n".join(out) + "\n"

    def test_blank_parent_places_are_the_union_of_its_childrens(self) -> None:
        text = self.blank(self.blank(self.text, "firmware", "runs"), "fw-sampling", "runs")
        self.assertNotEqual(text, self.text)
        self.assertEqual(self.errors(text), [])
        rows = {r["id"]: r for r in self.rows(text)}
        self.assertEqual(rows["fw-sampling"]["runs"], "station")
        self.assertEqual(rows["firmware"]["runs"], "station")

    def test_union_keeps_the_value_order(self) -> None:
        # Give the sensors layer a cloud part: its blank places become
        # "cloud,sensor" in the config's order, not the table's.
        text = self.blank(self.text, "sensors", "runs").replace(
            "a shaded box.\t\t" + self.LINK + "sensors\tsensor",
            "a shaded box.\t\t" + self.LINK + "sensors\tcloud")
        rows = {r["id"]: r for r in self.rows(text)}
        self.assertEqual(rows["sensors"]["runs"], "cloud,sensor")

    def test_blank_parent_colour_is_the_first_of_its_childrens(self) -> None:
        text = self.blank(self.blank(self.text, "firmware", "rate"), "fw-sampling", "rate")
        self.assertEqual(self.errors(text), [])
        rows = {r["id"]: r for r in self.rows(text)}
        self.assertEqual(rows["fw-sampling"]["rate"], "fast")
        self.assertEqual(rows["firmware"]["rate"], "fast")

    def mixed_cfg(self) -> dict:
        cfg = copy.deepcopy(self.cfg)
        cfg["facets"][2].update({"parent": "same-or-mixed", "mixed": "all"})
        return cfg

    def test_blank_parent_colour_is_mixed_when_its_children_differ(self) -> None:
        cfg = self.mixed_cfg()
        text = self.text
        for row_id in ("apps", "ingest", "firmware"):
            text = self.blank(text, row_id, "owner")
        self.assertEqual(self.errors(text, cfg), [])
        rows = {r["id"]: r for r in self.rows(text, cfg)}
        self.assertEqual(rows["apps"]["owner"], "all")       # team and vendor
        self.assertEqual(rows["firmware"]["owner"], "all")   # team, team and vendor
        self.assertEqual(rows["ingest"]["owner"], "vendor")  # vendor and vendor

    def test_a_filled_parent_must_match_the_mixed_rule(self) -> None:
        errors = self.errors(self.text, self.mixed_cfg())
        self.assertTrue(any("apps" in e and "its children give all" in e for e in errors), errors)
        self.assertTrue(any("ingest" in e and "its children give vendor" in e for e in errors), errors)

    def test_no_colour_derived_without_the_setting(self) -> None:
        text = self.blank(self.text, "firmware", "owner")
        self.assertTrue(any("owner must be one of" in e for e in self.errors(text)))

    def test_a_blank_leaf_is_still_an_error(self) -> None:
        text = self.blank(self.text, "fw-radio", "runs")
        self.assertTrue(any("no runs" in e for e in self.errors(text)))

    def test_bands_and_groups_stay_blank(self) -> None:
        rows = {r["id"]: r for r in self.rows()}
        self.assertEqual(rows["station"]["runs"], "")
        self.assertEqual(rows["concerns"]["runs"], "")
        self.assertEqual(rows["security"]["runs"], "")

    def test_the_page_carries_derived_values(self) -> None:
        text = self.blank(self.text, "firmware", "runs")
        page = am.page(self.rows(text), self.cfg, "2026-12-06", pngs=[], root=self.root)
        self.assertRegex(page, r'data-id="firmware"[^>]*data-f-deployment="station"')


class Page(Example):
    def page(self, **kw) -> str:
        rows = self.rows()
        self.assertEqual(am.check(rows, self.cfg, self.root / "content"), [])
        return am.page(rows, self.cfg, "2026-01-01", **kw)

    def test_front_matter_and_intro_from_the_config(self) -> None:
        text = self.page(pngs=[])
        self.assertTrue(text.startswith("---\ntitle: Architecture diagram\n"))
        self.assertIn("updated: 2026-01-01", text)
        self.assertIn("order: 2", text)
        self.assertIn("The views show the same boxes three ways.", text)

    def test_outline_carries_the_facet_values(self) -> None:
        text = self.page(pngs=[])
        self.assertIn('data-f-deployment="station"', text)
        self.assertIn('data-f-timing="fast"', text)
        self.assertIn('data-f-owner="vendor"', text)
        self.assertIn('data-examples="SMS"', text)
        self.assertEqual(text.count("<script>"), 1)

    def test_groups_come_in_config_order(self) -> None:
        text = self.page(pngs=[])
        order = [text.index(f'data-id="{g}"') for g in ("station", "service", "concerns", "flows")]
        self.assertEqual(order, sorted(order))

    def test_buttons_for_each_depth_and_view(self) -> None:
        text = self.page(pngs=[])
        self.assertEqual(re.findall(r'class="ad-tab" data-depth="(\d)"', text), ["1", "2", "3"])
        self.assertEqual(re.findall(r'data-facet="([a-z-]+)"', text),
                         ["logical", "deployment", "timing", "owner"])
        self.assertIn(">Components</button>", text)
        self.assertIn(">Owner</button>", text)

    def test_config_travels_to_the_script(self) -> None:
        text = self.page(pngs=[])
        m = re.search(r'data-config="([^"]*)"', text)
        self.assertIsNotNone(m)
        import html
        cfg = json.loads(html.unescape(m.group(1)))
        self.assertEqual(cfg["depths"], ["Layers", "Parts", "Components"])
        self.assertEqual([f["id"] for f in cfg["facets"]], ["deployment", "timing", "owner"])
        self.assertEqual(cfg["facets"][1]["values"][0]["tag"], "Fast")
        self.assertNotIn("names", cfg)

    def test_colour_rules_per_value(self) -> None:
        css = am.colour_css(self.cfg)
        self.assertIn(".ad-svg .k-timing-0 > .ad-rect", css)
        self.assertIn("color-mix(in srgb, var(--c3) 40%, var(--surface))", css)
        self.assertIn(".ad-sw.k-owner-0", css)
        self.assertIn("var(--c1-tint)", css)
        self.assertIn("stroke: var(--n-line)", css)
        self.assertIn("stroke-dasharray: 4 3", css)
        self.assertNotRegex(css, r"#[0-9a-fA-F]{3,6}\b|rgba?\(")
        self.assertIn(css, self.page(pngs=[]))

    def test_png_link_only_with_pngs(self) -> None:
        rows = [{"file": "img/maps/architecture-layers-logical.png", "map": "architecture",
                 "title": "t", "caption": "c.", "width": "10", "height": "10", "bytes": "100",
                 "source": "h"}]
        self.assertIn('data-png="img/maps/architecture-"', self.page(pngs=rows))
        self.assertIn("## Download", self.page(pngs=rows))
        self.assertNotIn("data-png=", self.page(pngs=[]))

    def test_depth_slugs(self) -> None:
        self.assertEqual(am.depth_slugs(self.cfg), ["layers", "parts", "components"])

    def test_main_writes_the_page_next_to_the_config(self) -> None:
        import subprocess
        proc = subprocess.run([sys.executable, str(TOOLS / "architecture_map.py"),
                               "--config", str(self.root / "architecture.json"),
                               "--updated", "2026-01-02"],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        page = (self.root / "content" / "architecture.md").read_text(encoding="utf-8")
        self.assertIn("updated: 2026-01-02", page)
        check = subprocess.run([sys.executable, str(TOOLS / "architecture_map.py"),
                                "--config", str(self.root / "architecture.json"), "--check"],
                               capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(check.returncode, 0, check.stderr)
        self.assertIn("no errors", check.stdout)


REPO_DOC = """---
title: "Time: scales and objects"
---

## Time scales

## Time scales

### The `Timescale` object

## Données & *dates*
"""


class RepoLinks(Example):
    """A corpus about a code repository links boxes to the repository's own
    docs and code, through a checkout named in the config."""

    def setUp(self) -> None:
        super().setUp()
        lib = self.root / "lib"
        (lib / "docs").mkdir(parents=True)
        (lib / "docs" / "time.md").write_text(REPO_DOC, encoding="utf-8")
        (lib / "src").mkdir()
        (lib / "src" / "time.ts").write_text("export const x = 1;\n", encoding="utf-8")
        self.cfg["repos"] = {"lib": {"path": "lib",
                                     "url": "https://example.org/lib/blob/abc123/"}}

    def linked(self, link: str, row: str = "fw-sampling-timer", text: str | None = None) -> str:
        lines = (self.text if text is None else text).splitlines(keepends=True)
        for i, line in enumerate(lines):
            cells = line.split("\t")
            if cells[0] == row:
                cells[5] = link
                lines[i] = "\t".join(cells)
        return "".join(lines)

    def test_doc_and_code_links_pass(self) -> None:
        text = self.linked("lib:docs/time.md#time-scales-1")
        text = self.linked("lib:src/time.ts#L1-L3", "fw-sampling-adc", text)
        rows = self.rows(text)
        self.assertEqual(am.check(rows, self.cfg, self.root / "content"), [])
        timer = next(r for r in rows if r["id"] == "fw-sampling-timer")
        self.assertEqual(timer["where"], "Time › Time scales")
        adc = next(r for r in rows if r["id"] == "fw-sampling-adc")
        self.assertEqual(adc["where"], "src/time.ts")
        page = am.page(rows, self.cfg, "2026-01-01", pngs=[])
        self.assertIn('href="https://example.org/lib/blob/abc123/docs/time.md#time-scales-1"', page)
        self.assertIn('href="https://example.org/lib/blob/abc123/src/time.ts#L1-L3"', page)

    def test_github_heading_ids(self) -> None:
        _, heads = am.repo_headings(self.root / "lib" / "docs" / "time.md")
        self.assertEqual(sorted(heads), ["données--dates", "the-timescale-object",
                                         "time-scales", "time-scales-1"])

    def test_each_repo_rule_fails(self) -> None:
        cases = {
            "unknown repo": self.linked("nolib:docs/time.md#time-scales"),
            "no file": self.linked("lib:docs/gone.md"),
            "has no heading": self.linked("lib:docs/time.md#calendars"),
            "a line anchor": self.linked("lib:src/time.ts#exports"),
        }
        for expected, text in cases.items():
            with self.subTest(expected):
                errors = self.errors(text)
                self.assertTrue(any(expected in e for e in errors), errors)

    def test_repo_config_needs_path_and_url(self) -> None:
        cfg = copy.deepcopy(self.cfg)
        cfg["repos"] = {"lib": {"path": "lib"}, "Bad Name": {"path": "x", "url": "https://x/"}}
        errors = am.config_errors(cfg)
        self.assertTrue(any("repo 'lib'" in e and "url" in e for e in errors), errors)
        self.assertTrue(any("repo 'Bad Name'" in e for e in errors), errors)

    def test_missing_checkout_is_an_error(self) -> None:
        shutil.rmtree(self.root / "lib")
        errors = self.errors(self.linked("lib:docs/time.md#time-scales"))
        self.assertTrue(any("no checkout" in e for e in errors), errors)


class CorpusTable(unittest.TestCase):
    """The corpus's own diagram, when it has one, passes the check."""

    def test_corpus_table(self) -> None:
        path = TOOLS.parent / "architecture.json"
        if not path.is_file():
            self.skipTest("this corpus has no architecture.json")
        cfg = am.read_config(path)
        self.assertEqual(am.config_errors(cfg), [])
        rows = am.load(path.parent / cfg["table"], cfg)
        self.assertEqual(am.check(rows, cfg, path.parent / "content"), [])


if __name__ == "__main__":
    unittest.main()
