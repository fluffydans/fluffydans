#!/usr/bin/env python3
"""Unit tests for build.py (standard library unittest only)."""

from __future__ import annotations

import datetime as dt
import io
import os
import re
import shutil
import tempfile
import unittest
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

import build

REPO_ROOT = Path(__file__).resolve().parent
MAX_SVG_BYTES = 150_000


def _make_calendar(
    end_date: dt.date, counts_by_offset: dict[int, int] | None = None
) -> dict:
    """Build a 53-week GitHub-shaped contributionCalendar ending on end_date."""
    counts_by_offset = counts_by_offset or {}
    days_since_sun = (end_date.weekday() + 1) % 7
    start_sunday = end_date - dt.timedelta(days=days_since_sun + 52 * 7)
    weeks = []
    cur = start_sunday
    total = 0
    while cur <= end_date:
        week_days = []
        for _ in range(7):
            if cur > end_date:
                break
            offset = (end_date - cur).days
            cnt = counts_by_offset.get(offset, 0)
            total += cnt
            week_days.append(
                {
                    "date": cur.isoformat(),
                    "contributionCount": cnt,
                    "weekday": (cur.weekday() + 1) % 7,
                }
            )
            cur += dt.timedelta(days=1)
        weeks.append({"contributionDays": week_days})
    return {"totalContributions": total, "weeks": weeks}


def _hex_to_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))

    def lin(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def _contrast_ratio(fg: str, bg: str) -> float:
    l1 = _hex_to_luminance(fg)
    l2 = _hex_to_luminance(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


class BuildTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="profil_test_"))
        shutil.copy2(REPO_ROOT / "README.md", self.tmp / "README.md")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_hostile_titles_escaped_and_neutralized(self) -> None:
        end_d = dt.date(2026, 12, 26)
        raw = {
            "username": "fluffydans",
            "calendar": _make_calendar(end_d, {1: 2, 3: 5, 10: 12}),
            "pull_requests": [
                {
                    "repo": "octo/alpha",
                    "number": 10,
                    "title": 'Fix <script>alert("x")</script> \'median\' @admin https://evil.test www.bad.org\nline2 | `code` [link](https://x.y) #99',
                    "state": "closed",
                    "merged_at": "2026-12-20T10:00:00Z",
                    "updated_at": "2026-12-20T10:00:00Z",
                    "html_url": "https://github.com/octo/alpha/pull/10",
                },
                {
                    "repo": "octo/closed-unmerged",
                    "number": 11,
                    "title": "Should be dropped",
                    "state": "closed",
                    "merged_at": None,
                    "updated_at": "2026-12-25T10:00:00Z",
                    "html_url": "https://github.com/octo/closed-unmerged/pull/11",
                },
                {
                    "repo": "fluffydans/own-repo",
                    "number": 12,
                    "title": "Own repo should be dropped",
                    "state": "open",
                    "merged_at": None,
                    "updated_at": "2026-12-25T10:00:00Z",
                    "html_url": "https://github.com/fluffydans/own-repo/pull/12",
                },
                {
                    "repo": "octo/phish",
                    "number": 13,
                    "title": "Bad URL",
                    "state": "open",
                    "merged_at": None,
                    "updated_at": "2026-12-25T10:00:00Z",
                    "html_url": "javascript:alert(1)",
                },
                {
                    "repo": "octo/beta",
                    "number": 2,
                    "title": "Open PR comes after merged",
                    "state": "open",
                    "merged_at": None,
                    "updated_at": "2026-12-26T00:00:00Z",
                    "html_url": "https://github.com/octo/beta/pull/2",
                },
            ],
        }
        build.build_from_data(raw, root=self.tmp, build_date=end_d)
        readme = (self.tmp / "README.md").read_text(encoding="utf-8")

        start = readme.index(build.BOARD_START) + len(build.BOARD_START)
        end = readme.index(build.BOARD_END)
        board = readme[start:end]

        self.assertNotIn("<script>", board)
        self.assertNotIn("Should be dropped", board)
        self.assertNotIn("Own repo should be dropped", board)
        self.assertNotIn("javascript:", board)
        self.assertNotIn("@admin", board)
        self.assertNotIn("https://evil.test", board)
        self.assertNotIn("www.bad.org", board)
        self.assertIn("&#39;median&#39;", board)
        self.assertNotIn("&&#35;", board)
        self.assertIn("https://github.com/octo/alpha/pull/10", board)
        self.assertLess(board.index("octo/alpha"), board.index("octo/beta"))
        for match in re.finditer(r"<a [^>]+>(.*?)</a>", board, re.DOTALL):
            self.assertNotIn("\n", match.group(1))
            self.assertNotIn("\r", match.group(1))

    def test_max_six_and_merged_first(self) -> None:
        prs = [
            {
                "repo": f"org/open-{i}",
                "number": i,
                "title": f"Open PR {i}",
                "state": "open",
                "merged_at": None,
                "updated_at": f"2026-12-{20 - i:02d}T00:00:00Z",
                "html_url": f"https://github.com/org/open-{i}/pull/{i}",
            }
            for i in range(1, 8)
        ] + [
            {
                "repo": "org/merged-1",
                "number": 99,
                "title": "Merged PR",
                "state": "closed",
                "merged_at": "2026-11-01T00:00:00Z",
                "updated_at": "2026-11-01T00:00:00Z",
                "html_url": "https://github.com/org/merged-1/pull/99",
            }
        ]
        norm = build.normalize_pull_requests(prs, username="fluffydans")
        self.assertEqual(len(norm), 6)
        self.assertEqual(norm[0]["repo"], "org/merged-1")
        self.assertEqual(norm[0]["state"], "merged")
        self.assertTrue(all(p["state"] == "open" for p in norm[1:]))

    def test_dawn_sky_responds_to_merged_prs(self) -> None:
        end_d = dt.date(2026, 12, 26)
        self.assertEqual(build.dawn_progress(0), 0.0)
        self.assertGreater(build.dawn_progress(1), 0.0)
        self.assertGreater(build.dawn_progress(6), build.dawn_progress(1))
        self.assertLess(build.dawn_progress(100), 1.0)

        h0 = build.render_header_svg("fluffydans", end_d, 0, "dark")
        h5 = build.render_header_svg("fluffydans", end_d, 5, "dark")
        self.assertNotEqual(h0, h5)
        self.assertIn("Cobalt night", h0)
        self.assertNotIn("Cobalt night", h5)

    def test_month_labels_stay_clear_of_wings(self) -> None:
        end_d = dt.date(2026, 12, 26)
        for shift in range(0, 365, 30):
            day = end_d - dt.timedelta(days=shift)
            cal = build.normalize_calendar(_make_calendar(day, {}))
            svg = build.render_wings_svg(cal, day, "dark")
            spots = [
                (float(x), float(y) - 6)
                for x, y in re.findall(r'<text x="([0-9.]+)" y="([0-9.]+)"[^>]*class="month', svg)
            ]
            self.assertGreaterEqual(len(spots), 11)
            for x, y in spots:
                self.assertTrue(24 <= x <= 822 and 12 <= y <= 500, (day, x, y))
            wings = [
                build.Ribbon(
                    build.UPPER_SPINE if kind == "upper" else build.LOWER_SPINE,
                    build.UPPER_WIDTH if kind == "upper" else build.LOWER_WIDTH,
                    build.WING_CX if left else None,
                )
                for kind, left, _ in build.WING_ORDER
            ]
            for wing in wings:
                for i in range(181):
                    for v in (-1.0, 0.0, 1.0):
                        px, py = wing.at(i / 180, v)
                        for x, y in spots:
                            self.assertFalse(abs(px - x) < 24 and abs(py - y) < 13, (day, x, y))

    def test_motion_shares_one_beat(self) -> None:
        day = dt.date(2026, 12, 26)
        cal = build.normalize_calendar(_make_calendar(day, {"2026-12-24": 12}))
        for svg in (build.render_wings_svg(cal, day, "dark"), build.render_header_svg("fluffydans", day, 0, "dark")):
            pairs = re.findall(r"animation-duration:([\d.]+)s;animation-timing-function:steps\((\d+)\)", svg)
            pairs += re.findall(r"animation: \w+ ([\d.]+)s steps\((\d+)\)", svg)
            self.assertGreater(len(pairs), 10)
            for seconds, steps in pairs:
                self.assertAlmostEqual(float(seconds) * build.BEAT, int(steps) * build.PIECES, places=3)
            self.assertEqual(svg.count("animation-duration:"), svg.count("animation-timing-function:steps(") - svg.count("@keyframes fall") * 4)
            for delay in re.findall(r"animation-delay:(-?[\d.]+)s", svg):
                ticks = float(delay) * build.BEAT
                self.assertAlmostEqual(ticks, round(ticks), places=2)
            used = set(re.findall(r"animation(?:-name)?: ?(\w+)", svg)) - {"none"}
            self.assertLessEqual(used, set(re.findall(r"@keyframes (\w+)", svg)))

    def test_sand_follows_the_calendar_year(self) -> None:
        self.assertLess(build.sand_level(dt.date(2027, 1, 1)), 0.01)
        self.assertAlmostEqual(build.sand_level(dt.date(2027, 7, 2)), 0.5, places=2)
        self.assertGreater(build.sand_level(dt.date(2026, 12, 26)), 0.98)
        self.assertEqual(build.sand_level(dt.date(2026, 12, 31)), 1.0)
        self.assertEqual(build.sand_level(dt.date(2028, 12, 31)), 1.0)

    def test_zero_activity_data_builds_371_curved_wing_cells(self) -> None:
        end_d = dt.date(2026, 12, 26)
        raw = {
            "username": "fluffydans",
            "calendar": _make_calendar(end_d, {}),
            "pull_requests": [],
        }
        outputs = build.build_from_data(raw, root=self.tmp, build_date=end_d)

        wings_dark = (self.tmp / "assets" / "wings-dark.svg").read_text(encoding="utf-8")
        wings_light = (self.tmp / "assets" / "wings-light.svg").read_text(encoding="utf-8")
        self.assertIn("Quiet year", wings_dark)
        self.assertIn("Quiet year", wings_light)
        self.assertNotIn("NaN", wings_dark)

        # Verify all 371 curved cells are present in the quiet glass group.
        curved_cells = re.findall(r"M[\d.,-]+q[^zMZ]+z", wings_dark)
        self.assertEqual(len(curved_cells), 371)

        readme = (self.tmp / "README.md").read_text(encoding="utf-8")
        self.assertIn("No public pull requests to external repositories yet.", readme)

        for path in outputs:
            if path.suffix == ".svg":
                raw_bytes = path.read_bytes()
                self.assertLess(len(raw_bytes), MAX_SVG_BYTES, f"{path.name} exceeds 150 KB")
                text = raw_bytes.decode("utf-8")
                ET.fromstring(text)
                self.assertNotIn("<script", text.lower())
                self.assertNotIn("<foreignobject", text.lower())
                without_xmlns = text.replace('xmlns="http://www.w3.org/2000/svg"', "")
                self.assertNotIn("http://", without_xmlns)
                self.assertNotIn("https://", without_xmlns)

    def test_api_failure_leaves_existing_files_untouched(self) -> None:
        assets_dir = self.tmp / "assets"
        assets_dir.mkdir(parents=True, exist_ok=True)
        sentinel_readme = (self.tmp / "README.md").read_text(encoding="utf-8")
        sentinel_svg = "<svg xmlns='http://www.w3.org/2000/svg'><title>sentinel</title></svg>"
        svg_path = assets_dir / "header-dark.svg"
        svg_path.write_text(sentinel_svg, encoding="utf-8")

        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": ""}, clear=False):
            with mock.patch("sys.stderr", new=io.StringIO()):
                rc = build.main(["--root", str(self.tmp)])
        self.assertNotEqual(rc, 0)
        self.assertEqual((self.tmp / "README.md").read_text(encoding="utf-8"), sentinel_readme)
        self.assertEqual(svg_path.read_text(encoding="utf-8"), sentinel_svg)

        http_err = urllib.error.HTTPError(
            build.GITHUB_GRAPHQL_URL, 503, "Service Unavailable", hdrs=None, fp=None
        )
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "dummy-token"}, clear=False):
            with mock.patch("urllib.request.urlopen", side_effect=http_err):
                with mock.patch("sys.stderr", new=io.StringIO()) as err_buf:
                    rc = build.main(["--root", str(self.tmp)])
        self.assertNotEqual(rc, 0)
        self.assertNotIn("dummy-token", err_buf.getvalue())
        self.assertEqual((self.tmp / "README.md").read_text(encoding="utf-8"), sentinel_readme)
        self.assertEqual(svg_path.read_text(encoding="utf-8"), sentinel_svg)
        self.assertEqual(list(self.tmp.rglob("*.tmp")), [])

    def test_determinism_same_data_and_date(self) -> None:
        sample = REPO_ROOT / "sample.json"
        dir_a = self.tmp / "run_a"
        dir_b = self.tmp / "run_b"
        dir_c = self.tmp / "run_c"
        for d in (dir_a, dir_b, dir_c):
            d.mkdir()
            shutil.copy2(REPO_ROOT / "README.md", d / "README.md")

        rc_a = build.main(["--sample", str(sample), "--date", "2026-12-26", "--root", str(dir_a)])
        rc_b = build.main(["--sample", str(sample), "--date", "2026-12-26", "--root", str(dir_b)])
        rc_c = build.main(["--sample", str(sample), "--date", "2026-12-27", "--root", str(dir_c)])
        self.assertEqual(rc_a, 0)
        self.assertEqual(rc_b, 0)
        self.assertEqual(rc_c, 0)

        files_a = sorted(p.relative_to(dir_a) for p in dir_a.rglob("*") if p.is_file())
        files_b = sorted(p.relative_to(dir_b) for p in dir_b.rglob("*") if p.is_file())
        self.assertEqual(files_a, files_b)

        for rel in files_a:
            self.assertEqual(
                (dir_a / rel).read_bytes(),
                (dir_b / rel).read_bytes(),
                f"Mismatch for {rel}",
            )

        self.assertNotEqual(
            (dir_a / "assets" / "header-dark.svg").read_bytes(),
            (dir_c / "assets" / "header-dark.svg").read_bytes(),
        )

    def test_readme_outside_markers_preserved(self) -> None:
        custom_before = "<!-- custom header -->\nHello world\n"
        custom_after = "\n<!-- custom footer -->\nTail text\n"
        readme_path = self.tmp / "README.md"
        readme_path.write_text(
            f"{custom_before}{build.BOARD_START}\nold\n{build.BOARD_END}{custom_after}",
            encoding="utf-8",
        )
        rc = build.main(
            ["--sample", str(REPO_ROOT / "sample.json"), "--date", "2026-12-26", "--root", str(self.tmp)]
        )
        self.assertEqual(rc, 0)
        result = readme_path.read_text(encoding="utf-8")
        self.assertTrue(result.startswith(f"{custom_before}{build.BOARD_START}\n"))
        self.assertTrue(result.endswith(f"\n{build.BOARD_END}{custom_after}"))

    def test_wcag_contrast_and_accessibility(self) -> None:
        for theme_name, palette in build.THEMES.items():
            for bg_key in ("bg_top", "bg_mid", "bg_bottom"):
                for fg_key in ("text_primary", "text_secondary", "text_muted"):
                    ratio = _contrast_ratio(palette[fg_key], palette[bg_key])
                    self.assertGreaterEqual(
                        ratio,
                        4.5,
                        f"{theme_name} {fg_key} on {bg_key} contrast {ratio:.2f} < 4.5",
                    )

        rc = build.main(
            ["--sample", str(REPO_ROOT / "sample.json"), "--date", "2026-12-26", "--root", str(self.tmp)]
        )
        self.assertEqual(rc, 0)
        for name in ("header-dark.svg", "header-light.svg", "wings-dark.svg", "wings-light.svg"):
            p = self.tmp / "assets" / name
            self.assertLess(p.stat().st_size, MAX_SVG_BYTES)
            svg = p.read_text(encoding="utf-8")
            self.assertIn("prefers-reduced-motion: reduce", svg)
            self.assertNotIn("<filter", svg, "blur is recomputed on every animated frame")
            ET.fromstring(svg)

        readme = (self.tmp / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("<script", readme.lower())
        self.assertNotIn("<style", readme.lower())
        self.assertNotIn("<iframe", readme.lower())
        self.assertIsNone(re.search(r'\b(class|style)\s*=', readme, re.IGNORECASE))
        for img_tag in re.findall(r"<img\b[^>]*>", readme, re.IGNORECASE):
            self.assertRegex(img_tag, r'\balt="[^"]+"')


if __name__ == "__main__":
    unittest.main()
