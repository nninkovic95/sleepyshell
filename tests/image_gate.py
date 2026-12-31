#!/usr/bin/env python3
"""A file another program names is loaded only as a checked, private copy.

A FIFO, or an SVG that names one, froze the shell: Qt opens it on the thread that draws. Checks
scripts/imagegate.py, then runs tests/image_gate.qml headless in a throwaway copy of the shell, one case a run,
with the real card, toast and tray. Needs qs, dbus-run-session. Exits 0 when every step passes.

    python3 tests/image_gate.py
"""
import base64
import gzip
import json
import os
import select
import struct
import subprocess
import sys
import zlib
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _headless import PRIVATE_BUS, ROOT, Shell


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(side, before=b"", after=b"", high=0):
    """A red square; with a height given only its header says so, and there are no rows for it."""
    rows = (b"\0" + b"\xff\0\0" * side) * (0 if high else side)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", side, high or side, 8, 2, 0, 0, 0)) + before
            + chunk(b"IDAT", zlib.compress(rows)) + after + chunk(b"IEND", b""))


def words(size, kind=b"zTXt"):
    """A zipped text in a PNG: one of 1 MB takes 1 KB."""
    return chunk(kind, (b"note\0\1\0en\0note\0" if kind == b"iTXt" else b"note\0\0") + zlib.compress(b"x" * size))


def ico(data):
    return struct.pack("<HHHBBBBHHII", 0, 1, 1, 8, 8, 0, 0, 1, 32, len(data), 22) + data


def svg(inner):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'width="8" height="8">{inner}</svg>').encode()


def inline(kind, data):
    return svg(f'<image href="data:image/{kind};base64,{base64.b64encode(data).decode()}"/>')


def bomb(ref, tag="g"):
    levels = "".join(f'<{tag} id="a{i}">{ref.format(i - 1) * 10}</{tag}>' for i in range(1, 10))
    return f'<{tag} id="a0"><rect/></{tag}>{levels}{ref.format(9)}'


def two_names(more):
    """The bomb again, with a second attribute of the same local name that points nowhere."""
    return svg(bomb('<use xlink:href="#a{}"' + more + "/>")).replace(b"<svg ", b'<svg xmlns:z="urn:z" ')


def lines(attrs, around=""):
    """200 lines across the picture: with a dash of 0.05 that is some 270,000 dashes."""
    return svg(f'{around or "<g>"}<path {attrs} d="M0 0{"L48 48L0 0" * 100}"/></g>')


DASHED = 'stroke="#000" stroke-dasharray="{}"'
BLURS = '<filter id="f">' + '<feGaussianBlur stdDeviation="3"/>' * 3000 + "</filter>"


def jpeg(scans, before=b"", after=b"", side=8):
    """The markers of a progressive JPEG; the picture data of a scan holds a stuffed FF and a restart marker."""
    scan = b"\xff\xda\x00\x08\x01\x01\x00\x00\x00\x00ab\xff\x00\xda\xff\xd0cd"
    size = struct.pack(">HHBHH", 0xFFC2, 11, 8, side, side) + b"\x01\x01\x11\x00"
    return b"\xff\xd8\xff\xe0\x00\x04ab" + before + size + scan * scans + b"\xff\xd9" + after


ZIGZAG = "8 0 0 8 " * 13_000
GROUP = '<g {}><rect width="8" height="8"/><rect {}/></g>'
WIDE = 'width="900" height="900"'
MASK = '<mask id="m"><rect width="8" height="8"/></mask>'
MASKED = 'mask="url(#m)"'
# one filtered square of the picture's size, and a group that draws it 60 times as large
ONE = '<filter id="f"><feFlood/></filter>'
SQUARE = '<rect width="8" height="8" filter="url(#f)"/>'
GROWN = '<g transform="scale(60)" {}>' + SQUARE + '</g>'
XLINK = 'xmlns:a="urn:a" '


def entities(inner, use):
    """2 KB that a reader of the XML unfolds into gigabytes."""
    names = "".join(f'<!ENTITY e{i} "{f"&e{i - 1};" * 40}">' for i in range(1, 5))
    return (f"<!DOCTYPE svg [<!ENTITY e0 '{inner}'>{names}]>"
            f'<svg xmlns="http://www.w3.org/2000/svg">{use}</svg>').encode()


failures = []


def check(ok, what):
    print(("PASS  " if ok else "FAIL  ") + what)
    if not ok:
        failures.append(what)


def script(files, env):
    helper = ROOT / "scripts" / "imagegate.py"
    if not helper.exists():
        check(False, "scripts/imagegate.py is missing")
        return
    outside = f'<image width="8" height="8" xlink:href="{files}/fifo.png"/>'
    refused = {
        "fifo.png": None, "link-to-fifo.png": None, "folder.png": None, "missing.png": None, "text.png": b"[Desktop Entry]\n",
        "empty.png": b"", "big.png": None, "ref.svg": svg(outside), "ref.svgz": gzip.compress(svg(outside)),
        "plain-href.svg": svg(f'<image href="{files}/fifo.png"/>'), "relative.svg": svg('<image href="x.png"/>'),
        "use.svg": svg('<use xlink:href="other.svg#a"/>'),
        "file-entity.svg": b'<!DOCTYPE svg [<!ENTITY a SYSTEM "file:///etc/passwd">]><svg>&a;</svg>',
        "hidden.svg": f"<!DOCTYPE svg [<!ENTITY a '<image href=\"{files}/fifo.png\"/>'>]><svg>&a;</svg>".encode(),
        "nested.svg": svg('<image href="data:image/svg+xml;base64,PHN2Zy8+"/>'), "page.svg": b"<html><svg/></html>",
        # Qt would draw these for minutes: 10^9 squares in 2 KB, by <use>, by nested patterns and by markers
        "bomb.svg": svg(bomb('<use xlink:href="#a{}"/>')), "bomb.svgz": gzip.compress(svg(bomb('<use xlink:href="#a{}"/>'))),
        "patterns.svg": svg(bomb('<rect fill="url(#a{})"/>', "pattern")),
        "markers.svg": svg(bomb('<path style="marker-mid: url( \'#a{}\' )" d="M0 0L1 1L2 2L3 3"/>', "marker")),
        "filters.svg": svg('<filter id="f"/>' + '<rect filter="url(#f)"/>' * 3000),
        # the steps of one filter, and the dashes of one line: Qt draws every one
        "blurs.svg": svg(BLURS + '<rect filter="url(#f)"/>'), "blurs-style.svg": svg(BLURS + '<rect style="filter:url(#f)"/>'),
        # far fewer are too much for a large buffer, and so are a few hundred masks of that size
        # a marker is drawn at each point, and "none" beside it changes nothing
        "markers.svg": svg('<filter id="f"><feGaussianBlur/></filter><marker id="k"><rect filter="url(#f)"/></marker>'
                           '<path style="marker-end:none;marker-mid:url(#k)" d="M' + "0 0 1 1 " * 2000 + '"/>'),
        "blurs-large.svg": svg('<filter id="f">' + '<feGaussianBlur stdDeviation="3"/>' * 500 + '</filter><rect width="30" height="30" filter="url(#f)"/>'),
        "masks-large.svg": svg(f'<mask id="m"><rect width="75" height="75"/></mask>' + '<rect width="75" height="75" mask="url(#m)"/>' * 400),
        "blurs-sheet.svg": svg("<style>rect{filter:url(#f)}</style>" + BLURS + "<rect/>"),
        "dashes.svg": lines(DASHED.format("0.05")), "dashes-style.svg": lines('style="stroke:red;stroke-dasharray : 0.05px, 3px"'),
        "dashes-sheet.svg": lines("", "<style>path{stroke:red;stroke-dasharray:0.05}</style><g>"),
        "dashes-around.svg": lines("", f'<g {DASHED.format("0.05")}>'),
        # a comment inside url() hid the reference, and a long pattern hid its many dashes
        "comment-sheet.svg": svg('<style>rect{fill:url(/**/#p)}</style><pattern id="p"/><rect/>'),
        "comment-style.svg": svg('<pattern id="p"/><rect style="fill:url( /*x*/ &quot;#p&quot;)"/>'),
        "comment-before.svg": svg('<pattern id="p"/><rect fill="url/**/(#p)"/>'),
        "dashes-long.svg": lines(DASHED.format("0.001 " * 199 + "49.801")),
        # numbers too large to measure ended the helper, and the pictures after it were never answered
        "huge.svg": svg('<path stroke="red" stroke-dasharray="2" d="M0 0L1.5e308 1.5e308"/>'),
        # Qt keeps 32 entries of a pattern, and reads no endless number and no other digits
        "dashes-past-32.svg": lines(DASHED.format("0.01 " * 32 + "1000000")),
        "dashes-endless.svg": lines(DASHED.format("0.01 1e999")),
        "dashes-digits.svg": lines(DASHED.format("0.01 \u0661\u0660\u0660\u0660")),
        "quoted-id.svg": svg('<pattern id="a\'0"/><rect fill="url(#a\'0)"/>'),
        # a marker is drawn with the dashes of the line that carries it
        "dashes-marker.svg": svg('<marker id="m"><path d="M0 0' + "h80v80h-80v-80" * 1000 + '"/></marker>'
                                 '<path stroke-dasharray="0.02" d="M0 0H1" marker-start="url(#m)"/>'),
        "dashes-comment.svg": lines('style="stroke-dasharray:/*;*/0.05"'),
        "dashes-used.svg": svg('<defs><path id="p" d="M0 0' + "L48 48L0 0" * 100 + f'"/></defs><use {DASHED.format("0.05")} href="#p"/>'),
        "dashes-mirrored.svg": svg(f'<path {DASHED.format("0.05")} d="M0 0Q48 48 0 0{"T0 0" * 200}"/>'),
        "dashes-flags.svg": svg(f'<path {DASHED.format("0.05")} d="M0 0{"a9 9 0 019 9a9 9 0 01-9-9" * 100}"/>'),
        "dashes-letters.svg": svg(f'<text {DASHED.format("0.05")}>some words</text>'),
        "dashes-unit.svg": svg(f'<line {DASHED.format("0.05")} x2="100%"/>'),
        "circle.svg": svg('<g id="a"><use href="#a"/></g>'),
        "sheet.svg": svg('<style>rect{mask:url(#m)}</style><mask id="m"/><rect/>'),
        "escape.svg": svg('<g id="m"/><rect style="mask:u\\72l(#m)"/>'),
        # Qt looks at the bytes, not at the name: each of these is an SVG to it
        "comment.avif": b"<!--ftypavif-->" + svg(outside), "comment.avifs": b"<!--ftypavis-->" + svg(outside),
        "second-href.svg": two_names(' z:href="#none"'), "second-id.svg": svg(bomb('<use xlink:href="#a{}"/>')).replace(b'">', b'" z:id="none">').replace(b"<svg ", b'<svg xmlns:z="urn:z" '),
        "spaces.svgz": gzip.compress(svg(f'<rect fill="url({" " * 4_000_000}"/>')),
        "entity-elements.svgz": gzip.compress(entities("<g/>" * 100, "&e4;")),
        "entity-text.svgz": gzip.compress(entities("x" * 4000, "<text>&e4;</text>")),
        "entity-space.svgz": gzip.compress(entities(" " * 4000, "<g>&e4;</g>")),
        "entity-attribute.svgz": gzip.compress(entities("x" * 4000, '<rect class="&e4;"/>')),
        "encoding.svg": b'<?xml version="1.0" encoding="utf-7"?>' + svg("<rect/>"),
        # Qt opens the style sheet that a line above the drawing names
        "sheet-line.svg": f'<?xml-stylesheet type="text/css" href="{files}/fifo.png"?>'.encode() + svg("<rect/>"),
        "sheet-inside.svg": svg(f'<?xml-stylesheet type="text/css" href="{files}/fifo.png"?><rect/>'),
        # Qt looks at the bytes of a picture inside the file as well, not at the type it is given
        "inline-svg.svg": inline("png", svg(outside)), "inline-svgz.svg": inline("jpeg", gzip.compress(svg(outside))),
        "inline-comment.svg": inline("png", b"<!--\x89PNG-->" + svg(outside)),
        "inline-twice.svg": inline("png", png(8)).replace(b'"/></svg>', b"base64," + base64.b64encode(svg(outside)) + b'"/></svg>'),
        "inline-plain.svg": svg('<image href="data:image/png;,AAAA"/>'),
        # Qt draws the whole picture again for each scan; before one there may be more than one FF, or bytes of nothing
        "scans.jpg": jpeg(1500), "scans-filled.jpg": jpeg(1500).replace(b"\xff\xda", b"xy\xff\xff\xff\xda"),
        "scans.svg": inline("jpeg", jpeg(1500)),
        # a line right across the picture for each point, an oversized letter, and a large picture drawn often
        "zigzag.svg": svg(f'<path d="M0 0L{ZIGZAG}"/>'), "zigzag-points.svg": svg(f'<polyline points="{ZIGZAG}"/>'),
        "zigzag-used.svg": svg('<path id="p" d="M0 0' + "L48 0L0 48" * 50 + '"/>' + '<use href="#p"/>' * 300),
        "letters.svg": svg("<text>@</text>" * 13_000),
        # Qt draws the line around each letter one by one, in one text as well as in many
        "letters-long.svg": svg(f'<text stroke="red">{"words " * 1000}</text>'),
        "letters-parts.svg": svg(f'<text stroke="red">{"<tspan>words</tspan> " * 1000}</text>'),
        "letters-behind.svg": svg(f'<text stroke="red"><tspan/>{"words " * 1000}</text>'),
        "inline-used.svg": inline("png", png(4000, high=4000)).replace(b"<image", b'<image id="i"').replace(b"</svg>", b'<use href="#i"/>' * 5000 + b"</svg>"),
        # Qt draws each of these masked things in a buffer as large as the thing is, not as the picture
        "layer.svg": svg(MASK + GROUP.format(MASKED, WIDE)), "layer-style.svg": svg(MASK + GROUP.format('style="mask:url(#m)"', WIDE)),
        "layer-sheet.svg": svg(MASK + "<style>g{mask:url(#m)}</style>" + GROUP.format("", WIDE)),
        "layer-scaled.svg": svg(MASK + '<g transform="scale(9) rotate(5) scale(9)">' + GROUP.format(MASKED, "") + "</g>"),
        "layer-styled.svg": svg(MASK + '<g style="transform:scale(99)">' + GROUP.format(MASKED, "") + "</g>"),
        "layer-used.svg": svg(MASK + '<defs><g id="a" transform="scale(9)"><rect width="8" height="8"/></g></defs><use href="#a" transform="scale(9)" mask="url(#m)"/>'),
        "layer-apart.svg": svg(MASK + '<g mask="url(#m)"><rect width="8" height="8"/><use href="#a" x="900" y="900"/></g><defs><rect id="a" width="8" height="8"/></defs>'),
        "layer-path.svg": svg(MASK + '<g mask="url(#m)"><path d="M0 0c1 1 2 2 900 900"/><rect/></g>'),
        "layer-line.svg": svg(MASK + '<g mask="url(#m)"><path stroke="red" stroke-width="900" d="M0 0L8 8"/><rect/></g>'),
        "layer-letters.svg": svg(MASK + '<g mask="url(#m)" font-size="900"><text>a</text><rect/></g>'),
        "layer-comment.svg": svg(MASK + GROUP.format('style="mask/**/:url(#m)"', WIDE)),
        "layer-huge.svg": svg(MASK + '<g mask="url(#m)" transform="scale(1e200)"><g transform="scale(1e200)"><rect width="8" height="8"/></g></g>'),
        # sizes that Qt does not read made a large buffer look small: in a style, in another namespace, in a viewBox it rejects
        "fake-size.svg": svg(MASK + f'<rect {WIDE} mask="url(#m)"/>').replace(b'width="8"', b'style="viewBox:0 0 4000 4000" width="8"'),
        "fake-transform.svg": svg(ONE + GROWN.format(XLINK + 'a:transform="scale(0.0166666)"')),
        "fake-transform-style.svg": svg(ONE + GROWN.format('style="transform:scale(0.0166666)"')),
        "fake-units.svg": svg(f'<filter id="f" {XLINK}a:filterUnits="userSpaceOnUse" width="60" height="60"><feFlood/></filter>' + SQUARE),
        "fake-place.svg": svg(ONE + '<defs><rect id="r" width="8" height="8"/></defs><g filter="url(#f)"><rect width="8" height="8"/>'
                              f'<use href="#r" x="900" y="900" {XLINK}a:x="-900" a:y="-900"/></g>'),
        "bad-viewbox.svg": svg(ONE + f'<rect {WIDE} filter="url(#f)"/>').replace(b'width="8"', b'viewBox="x 0 0 100000 100000" width="8"'),
        "no-size.svg": svg('<filter id="f" width="100" height="100"><feFlood/></filter>' + SQUARE).replace(b'width="8" height="8">', b">"),
        "pattern-turned.svg": svg('<pattern id="p" width="1" height="1" patternTransform="scale(100)"><rect width="0.01" height="0.01"/></pattern>'
                                  '<rect width="8" height="8" fill="url(#p)"/>'),
        "attribute-default.svg": b'<!DOCTYPE svg [<!ATTLIST svg viewBox CDATA "0 0 4000 4000">]>' + svg(MASK + f'<rect {WIDE} mask="url(#m)"/>'),
        "mask-inside.svg": svg(ONE + f'<mask id="m"><rect {WIDE} filter="url(#f)"/></mask><rect width="8" height="8" mask="url(#m)"/>'),
        "mask-inside-used.svg": svg(ONE + f'<mask id="m"><use href="#r"/></mask><defs><rect id="r" {WIDE} filter="url(#f)"/></defs>'
                                    '<rect width="8" height="8" mask="url(#m)"/>'),
        "nested-buffers.svg": svg(ONE + '<g filter="url(#f)">' * 30 + '<rect width="8" height="8"/>' + "</g>" * 30),
        "nested-buffers-used.svg": svg(ONE + '<rect id="a0" width="8" height="8"/>'
                                       + "".join(f'<g id="a{i + 1}" filter="url(#f)"><use href="#a{i}"/></g>' for i in range(30))),
        "region-inherited.svg": svg('<filter id="g" width="40" height="40"/><filter id="f" xlink:href="#g"><feFlood/></filter>' + SQUARE),
        # a transform that Qt does not apply made a large buffer look small
        "moved-pattern.svg": svg('<pattern id="p" patternUnits="userSpaceOnUse" width="900" height="900" transform="scale(0.0001)">'
                                 '<rect width="8" height="8"/></pattern><rect width="8" height="8" fill="url(#p)"/>'),
        "moved-link.svg": svg(ONE + f'<a transform="scale(0.0001)"><rect {WIDE} filter="url(#f)"/></a>'),
        "moved-tspan.svg": svg(ONE + '<text filter="url(#f)"><tspan transform="scale(0.0001)" font-size="900">ab</tspan></text>'),
        "moved-mask.svg": svg(f'<mask id="m" transform="scale(2)"><rect width="8" height="8"/></mask><rect width="8" height="8" mask="url(#m)"/>'),
        "moved-rect.svg": svg(ONE + f'<rect {WIDE} patternTransform="scale(0.0001)" filter="url(#f)"/>'),
        # arcs: the long way round is the fourth value, and radii too small for their ends are enlarged
        "arc-long.svg": svg(ONE + '<path d="M0 5 A1500 1500 0 1 0 8 5" filter="url(#f)"/>'),
        "arc-enlarged.svg": svg(ONE + '<path d="M0 5 A0.01 1000 0 0 0 8 5" filter="url(#f)"/>'),
        "letters-behind-child.svg": svg(ONE + '<text font-size="1800" filter="url(#f)"><tspan font-size="0"></tspan>WW</text>'),
        "used-line.svg": svg(ONE + '<defs><rect id="t" width="8" height="8"/></defs><use href="#t" stroke="red" stroke-width="2500" filter="url(#f)"/>'),
        "used-letters.svg": svg(ONE + '<defs><text id="t">WW</text></defs><g filter="url(#f)"><use href="#t" font-size="1800"/></g>'),
        "scaled-pattern.svg": svg(ONE + '<pattern id="p" width="1" height="1" viewBox="0 0 1 1"><rect width="8" height="8" filter="url(#f)"/></pattern>'
                                  '<rect width="8" height="8" fill="url(#p)"/>'),
        "pattern-filled.svg": svg('<pattern id="p" patternUnits="userSpaceOnUse" width="112" height="112">' + '<rect width="112" height="112"/>' * 10000
                                  + '</pattern><rect width="8" height="8" fill="url(#p)"/>'),
        # read by Qt another way: junk in a transform, a number it cuts off, a style name in other letters, content units
        "junk-transform.svg": svg(ONE + f'<g transform="scale(0.001 x)"><rect {WIDE} filter="url(#f)"/></g>'),
        "long-number.svg": svg(ONE + f'<g filter="url(#f)"><path d="M0 0H{"0" * 251}6400e-3"/><path d="M0 0V{"0" * 251}6400e-3"/></g>'),
        "other-case.svg": svg(ONE + '<path d="M0 0H1V1" stroke="red" style="stroke-width:5000;STROKE-WIDTH:1" filter="url(#f)"/>'),
        "mask-content-units.svg": svg(ONE + '<mask id="m" maskContentUnits="objectBoundingBox"><rect width="8" height="8" filter="url(#f)"/></mask>'
                                      '<rect width="8" height="8" mask="url(#m)"/>'),
        "pattern-content-units.svg": svg(ONE + '<pattern id="p" width="1" height="1" patternContentUnits="objectBoundingBox">'
                                         '<rect width="8" height="8" filter="url(#f)"/></pattern><rect width="8" height="8" fill="url(#p)"/>'),
        "dashes-unscaled.svg": svg('<g transform="scale(1000000)"><path vector-effect="non-scaling-stroke" stroke="red" stroke-dasharray="0.02" '
                                   'd="M0 0L.00008 .00008"/></g>'),
        "nested-large.svg": svg(ONE + '<g filter="url(#f)">' * 6 + '<rect width="90" height="90"/>' + "</g>" * 6),
        "gradient-filled.svg": svg('<radialGradient id="r"/><pattern id="p" patternUnits="userSpaceOnUse" width="90" height="90"><g fill="url(#r)">'
                                   + '<rect width="90" height="90"/>' * 6000 + '</g></pattern><rect width="8" height="8" fill="url(#p)"/>'),
        "mask-wide.svg": svg(f'<mask id="m"><rect {WIDE}/></mask><rect {WIDE} mask="url(#m)"/>'),
        "pattern-wide.svg": svg(f'<pattern id="m" patternUnits="userSpaceOnUse" {WIDE}/><rect width="8" height="8" fill="url(#m)"/>'),
        "filter-wide.svg": svg('<filter id="m" width="2000%" height="20"><feOffset/></filter><rect width="8" height="8" filter="url(#m)"/>'),
        # Qt keeps every text of a PNG and every picture inside an SVG, unzipped
        "texts.png": png(8, words(1 << 20) * 12), "texts-behind.png": png(8, after=words(1 << 20) * 12),
        "texts-international.png": png(8, words(1 << 20, b"iTXt") * 12), "text-plain.png": png(8, chunk(b"tEXt", b"note\0" + b"x" * (9 << 20))),
        "texts.ico": ico(png(8, words(1 << 20) * 12)), "texts.svg": inline("png", png(8, words(1 << 20) * 12)),
        "inline-many.svg": inline("png", png(4000, high=3000)).replace(b"<image", b"<g/><image").replace(b"</svg>", b"")
                           + inline("png", png(4000, high=3000)).split(b">", 1)[1].replace(b"</svg>", b"") * 2 + b"</svg>",
        "inline-large.svg": inline("png", png(8000, high=8000)), "inline-large-jpeg.svg": inline("jpeg", jpeg(1, side=8000)),
        "font.svg": svg('<font id="f"><font-face font-family="X"/></font>'),
    }
    passing = {
        "good #.png": png(8), "shape.svg": svg('<defs><rect id="r" width="8" height="8"/></defs><use href="#r"/>'),
        "packed.svgz": gzip.compress(svg("<rect width='8' height='8'/>")),
        "inline.svg": inline("png", png(8)).replace(b"</svg>", b'<a href="https://example.org"/></svg>'),
        "inline-lines.svg": inline("png", png(8)).replace(b"base64,", b"base64,\n  "),
        "inline-jpeg.svg": inline("jpeg", b"\xff\xd8\xff\xe0rest"),
        "drawn.svg": b'<!DOCTYPE svg [<!ENTITY st "fill:#000">]><svg><rect style="&st;"/></svg>',
        "sheet-gradient.svg": svg('<style>.a{fill:url(#g)}</style><linearGradient id="g"/><rect class="a"/>'),
        "used-often.svg": svg('<g id="r"><rect/></g>' + '<use href="#r"/>' * 500 + '<rect filter="url(#f)"/><filter id="f"/>'),
        "two-spaces.svg": svg('<g xml:space="preserve" space="x"><rect fill="url( \'#g\' )"/></g><linearGradient id="g"/>'),
        # a shadow as drawing programs write it, a chart with a dashed grid and a dashed curve, and an unbroken line
        "shadow.svg": svg('<filter id="f"><feFlood/><feColorMatrix/><feOffset/><feGaussianBlur/><feComposite/><feBlend/><feBlend/></filter>'
                          + '<g filter="url(#f)"><rect/></g>' * 3),
        "chart.svg": svg("".join(f'<line x1="60" x2="460" y1="{y}" y2="{y}" {DASHED.format("4 2")}/>' for y in range(20, 300, 20))
                         + f'<path {DASHED.format("3,1.5")} d="M60 300' + "".join(f"L{x} {200 + x % 7}" for x in range(60, 460, 4))
                         + 'c1 1 2 2 3 3a5 5 0 0 1 5 5zM5 5h9v9H5V5"/><text>words</text>'),
        # a diagram with twice the letters of the largest among the 135,000 of the common themes and documents
        "diagram.svg": svg('<text>some words</text>' * 230 + f"<title>{'words ' * 1000}</title>"),
        "sheet-comment.svg": svg('<style>/* a grid */.a{fill:url(#g)/* url(x) */}</style><linearGradient id="g"/><rect class="a"/>'),
        "sheet-dashes.svg": svg('<style>.a{stroke-dasharray:4 2;stroke:red}</style><rect class="a" width="40" height="40"/>'),
        # an icon with as many points as the largest ones of the usual themes, a drawing larger than the picture that needs
        # no buffer, groups with an opacity in and a bit out of the picture, a line with a filter far wider than it is
        "detailed.svg": svg('<g transform="translate(-300 -700)">' + '<path d="M304 704' + "c1 .5-.5 1 .2.1" * 100 + 'z"/>' * 27 + "</g>"),
        "beyond.svg": svg(f"<rect {WIDE}/>"), "layer-moved.svg": svg('<g transform="translate(-300,-700)"><g opacity=".5"><path d="M304 704l5 5-9 3z"/>'
                          '<circle cx="306" cy="706" r="9"/><text x="301" y="702" font-size="2">ab</text></g></g>'),
        "layer-full.svg": svg('<rect width="100%" height="100%"/><g style="marker:none;opacity:0.35"><rect width="8" height="8"/><rect/></g>'),
        # an opacity costs Qt nothing more at any size, so icons may stick out as far as they like
        "layer-wide.svg": svg(GROUP.format('opacity=".5"', WIDE)), "layer-wide-sheet.svg": svg("<style>g{opacity:.5}</style>" + GROUP.format("", WIDE)),
        # compact arc flags, and a shape that shares its name with what url() draws
        "arcs-compact.svg": svg(MASK + '<path mask="url(#m)" d="M4 1a3 3 0 110 6a3 3 0 01-.01-6z"/>'),
        "same-id.svg": svg('<filter id="f"/><linearGradient id="a"/><path id="a" d="M0 0h900"/><g filter="url(#f)"><rect fill="url(#a)"/></g>'),
        # as symbolic icons hold: a mask far larger than the picture, on something the size of the picture
        "mask-large.svg": svg(f'<mask id="m"><rect {WIDE}/></mask><rect width="8" height="8" mask="url(#m)"/>'),
        # shapes far outside that get no buffer, beside one that does
        "stray.svg": svg(f'<path d="M9000 9000h9v9z"/><g transform="translate(-300 -300)"><path d="M0 0h9v9z"/></g>' + ONE + SQUARE),
        # as icons hold: a filter with a very wide region on a thin line, not on the large shape beside it
        "region-thin.svg": svg('<filter id="w" x="-10" width="21" y="-1" height="3"><feFlood/></filter>' + ONE
                               + '<rect width="8" height=".1" filter="url(#w)"/><rect width="24" height="24" filter="url(#f)"/>'),
        # as drawing programs write them: units, a text-transform and a miter limit in a sheet, a pattern with a viewBox
        "units.svg": svg(ONE + '<g filter="url(#f)"><path stroke="red" stroke-width="1pt" d="M0 0h8v8z"/><text font-size="3pt">a</text></g>'),
        "sheet-plain.svg": svg(ONE + "<style>.a{text-transform:none;stroke-miterlimit:10}</style>" + SQUARE),
        "sized-mm.svg": svg(ONE + '<rect width="8" height="8" filter="url(#f)"/>').replace(b'width="8" height="8">', b'width="8mm" height="8mm">', 1),
        "pattern-viewbox.svg": svg('<pattern id="p" width="1" height="1" viewBox="0 0 2 2"><rect width="2" height="2"/></pattern>'
                                   '<rect width="8" height="8" fill="url(#p)"/>'),
        # a short arc with a large radius stays near its ends, and a transform on a link changes nothing
        "arc-flat.svg": svg(ONE + '<path d="M0 0 A900 900 0 0 1 8 8" filter="url(#f)"/>'),
        "link-moved.svg": svg(ONE + '<a transform="scale(900)">' + SQUARE + "</a>"),
        "mask.svg": svg('<mask id="m"><rect width="8" height="8" fill="#fff"/></mask><g mask="url(#m)"><path d="M0 0h8v8a3 3 0 0 1-3 3z"/></g>'),
        "pattern.svg": svg('<pattern id="m" patternUnits="userSpaceOnUse" width="2" height="2"><rect/></pattern><rect width="8" height="8" fill="url(#m)"/>'),
        "filter-line.svg": svg('<filter id="m" x="-.1" width="1.2" y="-12" height="25"><feGaussianBlur/></filter><rect width="8" height=".2" filter="url(#m)"/>'),
        "unbroken.svg": lines('style="stroke-dasharray:none;stroke:red"'),
        # an icon's own masks and blurs, many of them, in buffers no larger than the picture
        "masks-icon.svg": svg('<mask id="m"><rect width="8" height="8" fill="#fff"/></mask>' + '<rect width="8" height="8" mask="url(#m)"/>' * 400),
        "marker-none.svg": svg('<filter id="f"><feGaussianBlur/></filter><path style="filter:url(#f);marker:none" d="M' + "0 0 1 1 " * 200 + '"/>'),
        "paint-order.svg": svg('<filter id="f"><feGaussianBlur/></filter><path style="paint-order:stroke fill markers;filter:url(#f)" d="M' + "0 0 1 1 " * 200 + '"/>'),
        "blurs-icon.svg": svg('<filter id="f">' + '<feGaussianBlur stdDeviation="3"/>' * 100 + '</filter><rect width="8" height="8" filter="url(#f)"/>'),
        "still.avif": b"\0\0\0\x20ftypavif rest",
        "photo.jpg": b"\xff\xd8\xff\xe0rest", "progressive.jpg": jpeg(20),
        # what programs write into a screenshot, an icon file with a PNG, and a drawing around a 4K screenshot
        "described.png": png(8, chunk(b"tEXt", b"Software\0grim") + words(300_000) + words(300_000, b"iTXt") + chunk(b"iTXt", b"XML:com.adobe.xmp\0\0\0\0\0<x/>")),
        "app.ico": ico(png(8, words(3000))), "inline-screen.svg": inline("png", png(3840, high=2160)),
        "inline-photo.svg": inline("jpeg", jpeg(10, side=5000)),
        # the same bytes in what a camera writes before the picture, and in the film a phone puts behind it
        "camera.jpg": jpeg(1, b"\xff\xe1\x03\x22" + b"\xff\xda\0\x02" * 200, b"\xff\xda\0\x02" * 200), "moving.gif": b"GIF89a rest",
    }
    for name, data in (refused | passing).items():
        if data is not None:
            (files / name).write_bytes(data)
    (files / "link-to-fifo.png").symlink_to(files / "fifo.png")
    (files / "folder.png").mkdir()
    with open(files / "big.png", "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.truncate(65 * 1024 * 1024)

    read_end, write_end = os.pipe()
    gate = subprocess.Popen(["python3", "-I", str(helper)], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            text=True, pass_fds=(read_end,))

    def ask(url):
        gate.stdin.write(json.dumps(url) + "\n")
        gate.stdin.flush()
        # a helper that is still busy keeps every later image waiting
        if not select.select([gate.stdout], [], [], 8)[0]:
            gate.kill()
            raise SystemExit(f"FAIL  no answer within 8 s: {url}")
        return json.loads(gate.stdout.readline())[1]

    url = lambda path: "file://" + str(path).replace("%", "%25").replace("#", "%23")
    for name in refused:
        check(ask(url(files / name)) == "", f"refused: {name}")
    for bad in (f"/proc/self/fd/{read_end}", "/proc/self/fd/0", "/proc/self/status", "/dev/zero", "/dev/stdin",
                str(files / "good #.png") + "%00.png"):
        check(ask("file://" + bad) == "", f"refused: {bad.replace(str(files), '...')}")
    check(ask("https://example.org/a.png") == "", "refused: a web address")
    copies = {name: ask(url(files / name)) for name in passing}
    for name, copy in copies.items():
        check(copy != "" and Path(copy).read_bytes() == passing[name], f"passes: {name}")
    copy = Path(copies["good #.png"])
    check(copy.parent.stat().st_mode & 0o077 == 0 and copy.parent.parent == Path(env["XDG_RUNTIME_DIR"]),
          "the copies are in a private folder of the runtime folder")
    # swapped after the check: what was answered still holds the picture
    (files / "good #.png").unlink()
    os.mkfifo(files / "good #.png")
    check(copy.is_file() and copy.read_bytes() == passing["good #.png"], "the copy outlives a swap for a FIFO")
    check(ask(url(files / "good #.png")) == "", "asked again, the swapped file is refused")
    (files / "good #.png").unlink()
    (files / "good #.png").write_bytes(passing["good #.png"])
    gate.stdin.close()
    gate.wait(timeout=30)
    os.close(read_end)
    os.close(write_end)


def harness(shell, files, extra):
    (files / "ref.svg").write_bytes(svg(f'<image width="8" height="8" xlink:href="{files}/fifo.png"/>'))
    (files / "good #.png").write_bytes(png(8))
    (files / "drawing.png").write_bytes(svg('<rect width="8" height="8"/>'))
    cases = ("card-fifo", "toast-fifo", "card-svg", "card-traversal", "card-preview", "card-good", "card-drawing-good", "toast-good", "tray-fifo",
             "tray-file", "tray-good", "many")
    for case in cases:
        # the timeout only fails the test: the harness reports on a signal
        out = shell.run(env=extra | {"GATETEST_CASE": case}, wrap=PRIVATE_BUS, timeout=20)
        shown = [line.split("GATETEST ", 1)[1] for line in out.splitlines() if "GATETEST " in line]
        if not shown:
            check(False, f"{case}: the shell froze or said nothing\n{out}")
            continue
        check(not shown[0].endswith("BLOCKED"), f"{case}: no file is decoded on the thread that draws")
        shown = shown[0].removesuffix("BLOCKED")
        check(not shown.endswith("UNBOUNDED"), f"{case}: the size a file is decoded at has a limit")
        shown = json.loads(shown.removesuffix("UNBOUNDED"))
        if case.endswith("good"):
            # the card shows the icon and the preview
            wanted = 2 if case == "card-good" else 1
            ok = len(shown) == wanted and all("/sleepyshell-images/" in s for s in shown)
            check(ok, f"{case}: shows the copy {shown}")
        else:
            check(shown == [], f"{case}: shows no file {shown}")


def main():
    with Shell("image_gate.qml", "sleepybar") as shell:
        files = shell.dir / "files"
        files.mkdir()
        os.mkfifo(files / "fifo.png")
        extra = {"GATETEST_DIR": str(files)}
        script(files, shell.env(extra))
        for name in ("ref.svg", "good #.png"):
            (files / name).unlink(missing_ok=True)
        harness(shell, files, extra)
        print(f"image_gate: {len(failures)} failures")
        return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
