"""render.py and check_render.report() against a small synthetic PR (tests/fixtures)."""
import ast
import copy
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
SCRIPTS = PLUGIN / "skills" / "visualize-pr" / "scripts"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
sys.path.insert(0, str(SCRIPTS))
import check_render  # noqa: E402
import render  # noqa: E402

PR = json.loads((FIXTURES / "pr.json").read_text(encoding="utf-8"))
SPEC = json.loads((FIXTURES / "visual.json").read_text(encoding="utf-8"))
ATTACK = '</script><img src=x onerror="alert(1)">'


def spec(**changes):
    out = copy.deepcopy(SPEC)
    out.update(changes)
    return out


def node(graph, node_id):
    return next(n for n in graph["nodes"] if n["id"] == node_id)


class Render(unittest.TestCase):
    def check(self, s, pr=PR):
        return render.validate(s, pr)

    def assertError(self, s, pattern, pr=PR):
        errors, _ = self.check(s, pr)
        self.assertTrue(any(re.search(pattern, e) for e in errors), f"no error matching {pattern!r} in {errors}")

    def assertWarning(self, s, pattern):
        errors, warnings = self.check(s)
        self.assertEqual(errors, [])
        self.assertTrue(any(re.search(pattern, w) for w in warnings), f"no warning matching {pattern!r} in {warnings}")

    def test_full_fixture_renders_sections_in_order_without_external_scripts(self):
        self.assertEqual(self.check(SPEC), ([], []))
        page = render.render(SPEC, PR)
        self.assertNotRegex(page, r"<script[^>]*\bsrc=")
        ids = re.findall(r'<section class="band[^"]*" id="([^"]+)"', page)
        self.assertEqual(ids, ["story", "data-model", "persistence", "interactions", "permissions", "specific", "code",
                               "tests", "limits"])
        menu = re.search(r'<nav class="toc"[^>]*>(.*?)</nav>', page).group(1)
        self.assertEqual(re.findall(r'href="#([^"]+)"', menu), ids)

    def test_absent_sections_are_left_out(self):
        s = spec(tests=[])
        del s["persistence"], s["extra"], s["permissions"], s["limits"]
        page = render.render(s, PR)
        for sid in ("persistence", "specific", "permissions", "tests", "limits"):
            self.assertNotIn(f'id="{sid}"', page)
            self.assertNotIn(f'href="#{sid}"', page)

    def test_excerpts_only_from_changed_files_that_are_neither_secret_nor_generated(self):
        for path, pattern in (("config/secrets.yaml", r"may hold secrets; it is never excerpted"),
                              ("package-lock.json", r"is generated or a lock file; it is never excerpted"),
                              ("src/orders/other.py", r"is not changed by this PR")):
            with self.subTest(path=path):
                s = spec()
                s["excerpts"][0]["file"] = path
                self.assertError(s, rf"^excerpts: The route takes a status: {re.escape(path)} {pattern}")

    def test_test_links_never_point_at_secrets(self):
        s = spec()
        s["tests"][0]["unit"].append({"name": "test_env", "file": ".env"})
        self.assertError(s, r"^tests: Mark an order paid: \.env may hold secrets; no test link points at it")

    def test_a_test_in_a_removed_file_is_not_coverage(self):
        s = spec()
        s["tests"][0]["unit"].append({"name": "test_export", "file": "src/legacy/export.py"})
        self.assertError(s, r"^tests: Mark an order paid: src/legacy/export\.py is removed by this PR")

    def test_every_permission_pair_needs_one_cell(self):
        s = spec()
        s["permissions"]["cells"].pop()
        self.assertError(s, r"^permissions: Admin × set a status needs exactly one cell")

    def test_pasted_code_is_checked_against_the_patch(self):
        s = spec()
        s["excerpts"][0]["segments"][0]["code"] = s["excerpts"][0]["segments"][0]["code"].replace("set_status", "set_state")
        self.assertWarning(s, r"^excerpts: The route takes a status: 1 added line\(s\) differ from the patch, the first at line 21\.$")
        s = spec()
        s["excerpts"][1]["segments"][0]["start"] = 9
        self.assertWarning(s, r"^excerpts: Both writes share one transaction: 4 added line\(s\) differ from the patch, "
                              r"the first at line 9\. The patch has that line at 8: check `start`\.")
        pr = copy.deepcopy(PR)
        next(f for f in pr["files"] if f["path"] == "src/api/routes.py")["patch"] = None
        errors, warnings = render.validate(SPEC, pr)
        self.assertEqual(errors, [])
        self.assertIn("excerpts: The route takes a status: unverified: GitHub sent no patch for src/api/routes.py "
                      "to compare the excerpt with.", warnings)

    def test_no_diff_is_embedded(self):
        page = render.render(SPEC, PR)
        self.assertNotIn("SENTINEL_PATCH_LINE", page)
        self.assertNotIn("@@ -", page)

    def test_markup_in_labels_and_prose_stays_inert(self):
        s = spec(context=ATTACK)
        node(s["overview"], "routes")["label"] = ATTACK
        s["story"]["points"][0]["text"] = ATTACK
        s["files"][0]["note"] = ATTACK
        excerpt = s["excerpts"][0]
        excerpt["title"] = excerpt["why"] = ATTACK
        excerpt["segments"][0]["code"] += "\n " + ATTACK
        page = render.render(s, PR)
        self.assertNotIn("<img", page)
        self.assertNotIn("</script><img", page)
        self.assertIn("\\u003c/script>\\u003cimg", page)  # kept as data inside the figure's JSON

    def test_a_null_section_counts_as_absent(self):
        s = spec(permissions=None, data_model=None, limits=None)
        self.assertEqual(self.check(s)[0], [])
        page = render.render(s, PR)
        self.assertNotIn('id="permissions"', page)
        self.assertNotIn('id="data-model"', page)

    def test_a_value_of_the_wrong_type_is_an_error_not_a_crash(self):
        s = spec()
        node(s["overview"], "routes")["shape"] = ["box"]
        s["overview"]["edges"][0]["to"] = ["routes"]
        self.assertError(s, r"^overview: node routes: `shape` must be one of")
        self.assertError(s, r"^overview: edge client→\['routes'\]: `to` names no node")
        s = spec()
        node(s["overview"], "client")["id"] = ["client"]
        s["permissions"]["cells"][0]["actor"] = ["Customer"]
        self.assertError(s, r"^overview: node 1 needs an `id`")
        self.assertError(s, r"^permissions: cell \['Customer'\] × view an order names an unknown actor")
        wrong = (
            (lambda s: s["overview"].update(nodes=5), r"^overview: `nodes` must list"),
            (lambda s: node(s["overview"], "routes").update(files=[{}]), r"^overview: node routes: `files` must be a list of strings"),
            (lambda s: s["overview"].update(zones=5), r"^overview: `zones` must be a list"),
            (lambda s: s["overview"].update(edges=5), r"^overview: `edges` must be a list"),
            (lambda s: s["permissions"].update(cells=5), r"^permissions: `cells` must be a list"),
            (lambda s: s.update(excerpts=5), r"^`excerpts` must be a list"),
            (lambda s: s.update(limits=5), r"^`limits` must be a list"),
            (lambda s: s.update(files=5), r"^`files` must be a list"),
            (lambda s: s["story"].update(points=5), r"^story: `points` must be a list"),
            (lambda s: s["story"]["figure"].update(zones=5), r"^story\.figure: `zones` must be a list"),
            (lambda s: s["story"]["figure"]["zones"][0].update(label=["Before"]), r"^story\.figure: zone"),
        )
        for change, pattern in wrong:
            with self.subTest(pattern=pattern):
                s = spec()
                change(s)
                self.assertError(s, pattern)

    def test_map_cards_name_files_by_their_shortest_distinct_tail(self):
        self.assertEqual(render.short_names(["a/x/y.py", "b/x/y.py", "b/xy.py", "c/z.py"]),
                         ["a/x/y.py", "b/x/y.py", "xy.py", "z.py"])

    def test_zones_may_not_overlap(self):
        s = spec()
        s["story"]["figure"]["zones"][0]["to"] = [0, 1]
        self.assertError(s, r"^story.figure: zones Before and After both cover cell \[0, 1\]")

    def test_else_needs_an_alt_frame_and_a_condition(self):
        s = spec()
        steps = s["interactions"]["figures"][0]["diagram"]["steps"]
        next(st for st in steps if st["type"] == "else").pop("label")
        self.assertError(s, r"^interactions figure 1: step \d+ \(else\): `label` is required")
        steps[2]["type"] = "opt"
        self.assertError(s, r"^interactions figure 1: step \d+ \(else\): `else` belongs inside an alt frame")

    def test_blank_excerpt_lines_and_limit_lines(self):
        s = spec()
        s["excerpts"][1]["segments"][0]["code"] += "\n"
        s["excerpts"][0]["segments"][0]["code"] += "\n"
        self.assertEqual(self.check(s), ([], []))
        self.assertIn("/src/api/routes.py#L20-L22\"", render.render(s, PR), "a trailing newline adds no line")
        s["limits"][0].update(file="docs/orders.md", line="x")
        self.assertError(s, r"^limits: entry 1: `file` is a path, and `line` a line number from 1")

    def test_graph_errors_name_where(self):
        s = spec()
        s["overview"]["edges"].append({"from": "routes", "to": "ghost", "style": "call"})
        self.assertError(s, r"^overview: edge routes→ghost: `to` names no node")
        s = spec()
        node(s["overview"], "config")["at"] = [0, 1]
        self.assertError(s, r"^overview: node config: cell \[0, 1\] already holds routes")
        s = spec()
        s["overview"]["edges"][0]["via"] = [1, 1]
        self.assertError(s, r"^overview: edge client→routes: `via` cell \[1, 1\] holds model")

    def test_unbalanced_frames_fail(self):
        s = spec()
        steps = s["interactions"]["figures"][0]["diagram"]["steps"]
        steps.remove({"type": "end"})
        self.assertError(s, r"^interactions figure 1: 1 frame\(s\) are not closed")
        steps.append({"type": "end"})
        steps.append({"type": "end"})
        self.assertError(s, r"^interactions figure 1: step \d+ \(end\): `end` closes no frame")

    def test_a_link_outside_github_fails(self):
        pr = copy.deepcopy(PR)
        pr["files"][0]["blob_url"] = "https://example.com/acme/shop/blob/x/src/orders/model.py"
        self.assertError(SPEC, r"^pr.json: src/orders/model.py: `blob_url` is not a https://github.com/ link", pr)

    def test_warnings_for_unlisted_files_and_long_stories(self):
        s = spec(files=[f for f in SPEC["files"] if f["path"] != "docs/orders.md"])
        self.assertWarning(s, r"files: 1 changed files have no role or note .*docs/orders\.md")
        s = spec()
        s["story"]["points"] = [{"text": "One."}] * 5
        self.assertWarning(s, r"story: 5 points")
        s = spec()
        node(s["overview"], "config")["files"] = []
        self.assertWarning(s, r"overview: changed files on no overview box .*config/secrets\.yaml")

    def test_links_go_to_github_at_head_or_to_the_pull_request(self):
        page = render.render(SPEC, PR)
        hrefs = re.findall(r'href="([^"#][^"]*)"', page)
        self.assertTrue(all(h.startswith("https://github.com/") or h.startswith("https://fonts.") for h in hrefs), hrefs)
        anchor = hashlib.sha256(b"src/legacy/export.py").hexdigest()
        self.assertIn(f'href="https://github.com/acme/shop/pull/7/files#diff-{anchor}"', page)
        self.assertIn(f'href="https://github.com/acme/shop/blob/{PR["head_sha"]}/src/orders/repository.py"', page)
        self.assertIn(f'href="https://github.com/acme/shop/blob/{PR["head_sha"]}/src/api/routes.py#L20-L22"', page)
        existing = f'href="https://github.com/acme/shop/blob/{PR["head_sha"]}/tests/test_db.py#L40"'
        self.assertRegex(page.replace("<wbr>", ""),
                         re.escape(existing) + r'>test_status_round_trip</a> <span class="tag existing">existing</span>')

    def test_the_command_exits_1_and_names_the_problem(self):
        s = spec()
        s["overview"]["edges"].append({"from": "routes", "to": "ghost", "style": "call"})
        with tempfile.TemporaryDirectory() as work:
            (Path(work) / "pr.json").write_text(json.dumps(PR), encoding="utf-8")
            (Path(work) / "visual.json").write_text(json.dumps(s), encoding="utf-8")
            run = subprocess.run([sys.executable, str(SCRIPTS / "render.py"), work], capture_output=True, text=True)
            self.assertEqual(run.returncode, 1)
            self.assertIn("error: overview: edge routes→ghost", run.stderr)
            self.assertFalse((Path(work) / "index.html").exists())

    def test_scripts_parse_as_python_3_9(self):
        for script in sorted(SCRIPTS.glob("*.py")):
            with self.subTest(script=script.name):
                ast.parse(script.read_text(encoding="utf-8"), filename=str(script), feature_version=(3, 9))


class Report(unittest.TestCase):
    def dom(self, figures, root=' data-rendered="ok"', extra=""):
        return f"<html{root}><body>{figures}{extra}</body></html>"

    def test_clean_page_is_ok(self):
        dom = self.dom('<figure id="fig-overview" data-kit data-label="Overview" data-fit="1.00" data-h="300"></figure>')
        self.assertEqual(check_render.report(dom), ([], []))

    def test_kit_errors_overlaps_and_unreachable_boxes_are_errors(self):
        dom = self.dom('<figure id="fig-a" data-kit data-label="A" data-render-error="bad spec"></figure>'
                       '<figure id="fig-b" data-kit data-label="B" data-overlaps="edge a→b crosses c | labels &quot;x&quot; and &quot;y&quot; overlap"></figure>',
                       extra='<g data-lives="{}" aria-label="Order: where its data lives"></g>')
        errors, _ = check_render.report(dom)
        self.assertEqual(errors, ["fig-a (A): could not be drawn: bad spec", "fig-b (B): edge a→b crosses c",
                                  'fig-b (B): labels "x" and "y" overlap',
                                  'the "where data lives" pop-over is not attached: its boxes would not open',
                                  "pop-over box Order: where its data lives: not reachable with the keyboard (no tabindex)"])
        ready = self.dom("", extra='<div id="kit-pop" data-ready="true"></div><g data-lives="{}" tabindex="0"></g>')
        self.assertEqual(check_render.report(ready), ([], []))
        self.assertEqual(check_render.report(self.dom("", root=""))[0],
                         ["the page never finished drawing (a script error, or the fonts never settled)"])

    def test_scrolling_and_tall_figures_are_warnings(self):
        dom = self.dom('<figure id="fig-overview" data-kit data-label="Overview" data-fit="0.52" data-h="480"></figure>'
                       '<figure id="fig-story" data-kit data-label="Story" data-fit="1.00" data-h="230"></figure>'
                       '<figure id="fig-data-model-1" data-kit data-label="Types" data-fit="1.00" data-h="900"></figure>')
        errors, warnings = check_render.report(dom)
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 3)
        self.assertRegex(warnings[0], r"^fig-overview \(Overview\): drawn at 52%")
        self.assertRegex(warnings[1], r"^fig-overview \(Overview\): 480px tall; keep it under 440px")
        self.assertRegex(warnings[2], r"^fig-story \(Story\): 230px tall; keep it under 220px")
        late = self.dom("", root=' data-rendered="ok" data-fonts="late"')
        self.assertRegex(check_render.report(late)[1][0], r"^the web fonts were still loading")


if __name__ == "__main__":
    unittest.main()
