#!/usr/bin/env python3
"""scripts/gen_icons.py lists the md-* icons of a font as [codepoint, name], and writes nothing when it cannot.

    python3 -I tests/gen_icons.py

Builds tiny fonts (table directory, cmap and post tables only) and runs the script on them. Needs python.
"""
import json
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "gen_icons.py"


def font(cmap, post):
    """A font file: its head, the table directory, then the two tables."""
    out = struct.pack(">IHHHH", 0x00010000, 2, 32, 1, 0)
    offset = 12 + 2 * 16
    for tag, table in ((b"cmap", cmap), (b"post", post)):
        out += struct.pack(">4sIII", tag, 0, offset, len(table))
        offset += len(table)
    return out + cmap + post


def cmap(*subtables):
    """`subtables`: (platform, encoding, bytes)."""
    out = struct.pack(">HH", 0, len(subtables))
    offset = 4 + 8 * len(subtables)
    for platform, encoding, data in subtables:
        out += struct.pack(">HHI", platform, encoding, offset)
        offset += len(data)
    return out + b"".join(data for *_, data in subtables)


def format12(*groups):
    """`groups`: (first codepoint, last codepoint, first glyph)."""
    body = b"".join(struct.pack(">III", *g) for g in groups)
    return struct.pack(">HHIII", 12, 0, 16 + len(body), 0, len(groups)) + body


def format4(ends, starts, deltas, offsets, glyphs=()):
    n = len(ends)
    body = struct.pack(f">{n}HH{n}H{n}h{n}H{len(glyphs)}H", *ends, 0, *starts, *deltas, *offsets, *glyphs)
    # the three search fields are not needed to read the table
    return struct.pack(">7H", 4, 14 + len(body), 0, 2 * n, 0, 0, 0) + body


def post(*glyphs, version=0x00020000):
    """One entry per glyph: a number below 258 is a standard Macintosh name, a string is the font's own."""
    index, strings = [], b""
    own = 0
    for g in glyphs:
        if isinstance(g, str):
            index.append(258 + own)
            own += 1
            strings += bytes([len(g)]) + g.encode("latin-1")
        else:
            index.append(g)
    head = struct.pack(">IIhhIIIII", version, 0, 0, 0, 0, 0, 0, 0, 0)
    return head + struct.pack(f">H{len(index)}H", len(index), *index) + strings


# glyph 0 is .notdef, then the glyphs 1, 2, 3, ...
NAMES = (0, "md-account", "md-bell", "md-cog", "fa-star", "mdi-x", 36, "md_y", "x-md-z")


class GenIcons(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="genicons-")
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)

    def run_script(self, data, out):
        (self.tmp / "font.ttf").write_bytes(data)
        return subprocess.run([sys.executable, "-I", str(SCRIPT), str(self.tmp / "font.ttf"), str(out)], cwd=self.tmp,
                              env={"LANG": "C.UTF-8"}, capture_output=True, text=True, timeout=30)

    def icons(self, data):
        out = self.tmp / "icons.json"
        done = self.run_script(data, out)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(out.read_text()), done.stdout

    def test_format_12_is_preferred_and_sorted_by_codepoint(self):
        twelve = format12((0x41, 0x41, 7), (0xF0001, 0xF0002, 2), (0xF0100, 0xF0103, 4), (0xF0200, 0xF0201, 8),
                          (0x100000, 0x100000, 1))
        # an older table beside it, with another glyph for U+E000: not read
        four = format4((0xE000, 0xFFFF), (0xE000, 0xFFFF), (0x2001, 1), (0, 0))
        out = self.tmp / "new" / "icons.json"
        done = self.run_script(font(cmap((0, 3, four), (3, 10, twelve)), post(*NAMES)), out)
        self.assertEqual(done.returncode, 0, done.stderr)
        # U+F0001 is bell, U+F0002 cog; fa-, mdi-, "A", md_ and x-md- are no Material icons
        self.assertEqual(out.read_text(), '[[983041,"bell"],[983042,"cog"],[1048576,"account"]]\n')
        self.assertEqual(done.stdout, f"3 icons -> {out}\n")

    def test_format_4_with_delta(self):
        # 0xE000 + 8193 is glyph 1 and 0xE001 glyph 2 (modulo 65536); 0x41 - 62 is glyph 3
        four = format4((0x41, 0xE001, 0xFFFF), (0x41, 0xE000, 0xFFFF), (-62, 8193, 1), (0, 0, 0))
        icons, _ = self.icons(font(cmap((3, 1, four)), post(*NAMES)))
        self.assertEqual(icons, [[65, "cog"], [57344, "account"], [57345, "bell"]])

    def test_format_4_with_glyph_array(self):
        # segment 0 goes through the array: from its idRangeOffset the array is 2 entries, 4 bytes, on. idDelta 1 is added
        # to what it holds (2 -> 3, 1 -> 2), but 0 stays "no glyph" and does not become glyph 1
        four = format4((0xF002, 0xFFFF), (0xF000, 0xFFFF), (1, 1), (4, 0), (2, 0, 1))
        icons, _ = self.icons(font(cmap((3, 1, four)), post(*NAMES)))
        self.assertEqual(icons, [[61440, "cog"], [61442, "bell"]])

    def test_format_4_second_segment_with_glyph_array(self):
        # segment 0 by delta (glyph 3), segment 1 by the array, which is again 4 bytes after its own idRangeOffset
        four = format4((0x30, 0xF001, 0xFFFF), (0x30, 0xF000, 0xFFFF), (-45, 0, 1), (0, 4, 0), (2, 1))
        icons, _ = self.icons(font(cmap((0, 3, four)), post(*NAMES)))
        self.assertEqual(icons, [[48, "cog"], [61440, "bell"], [61441, "account"]])

    def refused(self, data, why):
        kept = self.tmp / "kept.json"
        kept.write_text("old\n")
        for out in (kept, self.tmp / "none" / "icons.json"):
            done = self.run_script(data, out)
            self.assertEqual((done.returncode, done.stdout), (1, ""))
            self.assertIn(why, done.stderr)
            self.assertNotIn("Traceback", done.stderr)
        self.assertEqual(kept.read_text(), "old\n")
        self.assertFalse((self.tmp / "none").exists())

    def test_no_unicode_cmap(self):
        # format 12, but for the Macintosh platform
        self.refused(font(cmap((1, 0, format12((0xF0001, 0xF0001, 1)))), post(*NAMES)), "no Unicode cmap subtable")

    def test_post_without_names(self):
        table = cmap((3, 10, format12((0xF0001, 0xF0001, 1))))
        self.refused(font(table, post(*NAMES, version=0x00030000)), "post table is not format 2.0")

    def test_no_material_icons(self):
        table = cmap((3, 10, format12((0x41, 0x42, 4))))
        self.refused(font(table, post(*NAMES)), "no md-* glyph names")


if __name__ == "__main__":
    unittest.main(verbosity=2)
