#!/usr/bin/env python3
"""static checks on docs/media/ brand icons, hero capture, and make media."""

import pathlib
import re
import struct
import unittest
import xml.etree.ElementTree as ET

REPO = pathlib.Path(__file__).resolve().parents[1]
MEDIA_DIR = REPO / "docs/media"
ICON_SVG = MEDIA_DIR / "icon.svg"
ICON_MONO_SVG = MEDIA_DIR / "icon-mono.svg"
HERO_TAPE = MEDIA_DIR / "hero.tape"
MAKEFILE = REPO / "Makefile"

LOCAL_PATH = re.compile(r"(/home/|/Users/)")
SVG_NS = "{http://www.w3.org/2000/svg}"
PRIMITIVE_TAGS = {"rect", "circle", "ellipse", "line", "polyline", "polygon", "path"}
MAX_ICON_BYTES = 10 * 1024
MAX_STILL_BYTES = 500 * 1024
MAX_VIDEO_BYTES = 2 * 1024 * 1024


def svg_primitives(path: pathlib.Path) -> list[str]:
    root = ET.fromstring(path.read_text(encoding="utf-8"))
    return [
        el.tag.removeprefix(SVG_NS)
        for el in root.iter()
        if el.tag.removeprefix(SVG_NS) in PRIMITIVE_TAGS
    ]


def png_dimensions(data: bytes) -> tuple[int, int]:
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG file")
    return struct.unpack(">II", data[16:24])


class MediaAssetsTest(unittest.TestCase):
    def test_icons_exist_valid_and_geometry_parity(self):
        for path in (ICON_SVG, ICON_MONO_SVG):
            self.assertTrue(path.is_file(), f"missing {path.relative_to(REPO)}")
            raw = path.read_bytes()
            self.assertLessEqual(len(raw), MAX_ICON_BYTES, f"{path.name} exceeds 10 KB")
            text = raw.decode("utf-8")
            self.assertTrue(text.isascii(), f"{path.name} must be ASCII only")
            self.assertIn('viewBox="0 0 48 48"', text)
            self.assertNotIn("<text", text)
            self.assertNotIn("<image", text)
            self.assertNotIn("<filter", text)
            self.assertNotIn("feGaussianBlur", text)

        mono_text = ICON_MONO_SVG.read_text(encoding="utf-8")
        self.assertIn('fill="none"', mono_text)
        self.assertIn("currentColor", mono_text)
        self.assertEqual(
            svg_primitives(ICON_SVG),
            svg_primitives(ICON_MONO_SVG),
            "icon.svg and icon-mono.svg must have 1:1 primitive geometry parity",
        )

    def test_hero_asset_exists_and_meets_budget(self):
        candidates = [
            MEDIA_DIR / name for name in ("hero.png", "hero.webp", "hero.webm")
            if (MEDIA_DIR / name).is_file()
        ]
        self.assertTrue(candidates, "expected docs/media/hero.(png|webp|webm)")
        hero = candidates[0]
        data = hero.read_bytes()
        self.assertGreater(len(data), 0, f"{hero.name} must not be empty")
        if hero.suffix == ".webm":
            self.assertLessEqual(len(data), MAX_VIDEO_BYTES, f"{hero.name} exceeds 2 MB")
        else:
            self.assertLessEqual(len(data), MAX_STILL_BYTES, f"{hero.name} exceeds 500 KB")
        if hero.suffix == ".png":
            self.assertEqual(png_dimensions(data), (1280, 800))

    def test_hero_tape_and_makefile_media_target(self):
        self.assertTrue(HERO_TAPE.is_file(), "docs/media/hero.tape required for make media")
        tape = HERO_TAPE.read_text(encoding="utf-8")
        self.assertTrue(tape.isascii(), "hero.tape must be ASCII only")
        self.assertIsNone(LOCAL_PATH.search(tape), "hero.tape must not contain local paths or usernames")
        self.assertIn("#09090b", tape)
        self.assertIn("#ececee", tape)
        self.assertIn("Set Width 1280", tape)
        self.assertIn("Set Height 800", tape)

        makefile = MAKEFILE.read_text(encoding="utf-8")
        self.assertRegex(makefile, r"(?m)^media:.*\bbuild\b")
        self.assertIn("hero.tape", makefile)


if __name__ == "__main__":
    unittest.main()
