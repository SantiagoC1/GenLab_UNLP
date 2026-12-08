"""Minimal PDF writer for the documents the platform generates (coupons, extraction order...).

One A4 page per document, Helvetica text, filled shapes, the GenLab mark and an optional QR drawn
as vector squares. It has no dependencies on purpose: adding a PDF library needs the team's
approval. The documents are laid out with `app.documentos.brand`, which builds on this module.
"""

import unicodedata
from dataclasses import dataclass, field

from app.documentos import logo

PAGE_WIDTH, PAGE_HEIGHT = 595, 842


def _escape(text: str) -> bytes:
    encoded = text.encode("cp1252", errors="replace")
    return encoded.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _qr_operations(modules: list[list[bool]], x: float, y_top: float, side: float) -> bytes:
    size = len(modules)
    cell = side / (size + 8)  # 4 modules of quiet zone on each side
    ops = [b"1 g %.2f %.2f %.2f %.2f re f 0 g" % (x, y_top - side, side, side)]
    for row, cells in enumerate(modules):
        for col, dark in enumerate(cells):
            if dark:
                ops.append(
                    b"%.2f %.2f %.2f %.2f re f"
                    % (
                        x + (col + 4) * cell,
                        y_top - (row + 5) * cell,
                        cell,
                        cell,
                    )
                )
    return b"\n".join(ops)


def _serialize(objects: list[bytes], info: int | None = None) -> bytes:
    """The file: header, numbered objects, cross-reference table and trailer."""
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref,
    )
    return bytes(out)


MAX_UPLOAD_BYTES = 5 * 1024 * 1024


def is_pdf(content: bytes) -> bool:
    """A real PDF starts with the %PDF- signature, whatever the file name says."""
    return content.startswith(b"%PDF-")


# --- Designed documents -----------------------------------------------------------------------
# `build_pdf` above lays out plain lines. A `Canvas` places text, filled shapes, the GenLab mark
# and a QR at exact positions, in two fonts (regular and bold). Coordinates are in points and `top`
# is measured from the top edge of the page, so a layout reads from the top down.

Color = tuple[float, float, float]


def rgb(hex_color: str) -> Color:
    """ "#5B34D6" as the three 0..1 values a PDF color takes."""
    value = hex_color.lstrip("#")
    red, green, blue = (int(value[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return red, green, blue


def _fill(color: Color) -> bytes:
    return b"%.3f %.3f %.3f rg" % color


def _stroke(color: Color) -> bytes:
    return b"%.3f %.3f %.3f RG" % color


# Advance widths (1/1000 em) of the standard Helvetica and Helvetica-Bold, for the characters
# 32..126. The accented letters take the width of their base letter. Anything else not listed in
# `_EXTRA_WIDTHS` falls back to the width of a lowercase "n".
_HELVETICA = (
    "278 278 355 556 556 889 667 191 333 333 389 584 278 333 278 278 "
    "556 556 556 556 556 556 556 556 556 556 278 278 584 584 584 556 "
    "1015 667 667 722 722 667 611 778 722 278 500 667 556 833 722 778 "
    "667 778 722 667 611 722 667 944 667 667 611 278 278 278 469 556 "
    "333 556 556 500 556 556 278 556 556 222 222 500 222 833 556 556 "
    "556 556 333 500 278 556 500 722 500 500 500 334 260 334 584"
)
_HELVETICA_BOLD = (
    "278 333 474 556 556 889 722 238 333 333 389 584 278 333 278 278 "
    "556 556 556 556 556 556 556 556 556 556 333 333 584 584 584 611 "
    "975 722 722 722 722 667 611 778 722 278 556 722 611 833 722 778 "
    "667 778 722 667 611 722 667 944 667 667 611 333 278 333 584 556 "
    "333 556 611 556 611 556 333 611 611 278 278 556 278 889 611 611 "
    "611 611 389 556 333 611 556 778 556 556 500 389 280 389 584"
)
_WIDTHS = (
    [int(value) for value in _HELVETICA.split()],
    [int(value) for value in _HELVETICA_BOLD.split()],
)
_EXTRA_WIDTHS = {
    "¿": (611, 611),
    "¡": (333, 333),
    "°": (400, 400),
    "º": (365, 365),
    "ª": (370, 370),
    "·": (278, 278),
    "•": (350, 350),
    "…": (1000, 1000),
    "«": (556, 556),
    "»": (556, 556),
    "–": (556, 556),
}


def _char_width(char: str, bold: bool) -> int:
    index = 1 if bold else 0
    if char in _EXTRA_WIDTHS:
        return _EXTRA_WIDTHS[char][index]
    if 32 <= ord(char) <= 126:
        return _WIDTHS[index][ord(char) - 32]
    base = unicodedata.normalize("NFD", char)[0]
    if 32 <= ord(base) <= 126:
        return _WIDTHS[index][ord(base) - 32]
    return _WIDTHS[index][ord("n") - 32]


def text_width(text: str, size: float, bold: bool = False) -> float:
    """Width in points of the text in Helvetica (or Helvetica-Bold), with the real font metrics."""
    return sum(_char_width(char, bold) for char in text) * size / 1000


def wrap_text(text: str, size: float, max_width: float, bold: bool = False) -> list[str]:
    """Splits the text into lines that fit `max_width` points. A word wider than the line is cut."""
    lines: list[str] = []
    for paragraph in text.split("\n"):
        current = ""
        for word in paragraph.split():
            candidate = f"{current} {word}" if current else word
            if text_width(candidate, size, bold) <= max_width:
                current = candidate
                continue
            if current:
                lines.append(current)
                current = ""
            while text_width(word, size, bold) > max_width:
                cut = len(word)
                while cut > 1 and text_width(word[:cut], size, bold) > max_width:
                    cut -= 1
                lines.append(word[:cut])
                word = word[cut:]
            current = word
        lines.append(current)
    return lines


def _path(data: str) -> bytes:
    """An SVG path with only absolute M, C and Z, as PDF path operators."""
    out: list[bytes] = []
    for command in data.replace("M", "|M").replace("C", "|C").replace("Z", "|Z").split("|"):
        if not command:
            continue
        letter, numbers = command[0], command[1:].split()
        if letter == "Z":
            out.append(b"h")
            continue
        operator, step = (b"m", 2) if letter == "M" else (b"c", 6)
        for index in range(0, len(numbers), step):
            out.append(" ".join(numbers[index : index + step]).encode() + b" " + operator)
    return b" ".join(out)


def _circle(cx: float, cy: float, r: float) -> bytes:
    k = 0.5523 * r
    points = [
        (cx + r, cy, cx + r, cy + k, cx + k, cy + r, cx, cy + r),
        (cx - k, cy + r, cx - r, cy + k, cx - r, cy, None, None),
        (cx - r, cy - k, cx - k, cy - r, cx, cy - r, None, None),
        (cx + k, cy - r, cx + r, cy - k, cx + r, cy, None, None),
    ]
    first = points[0]
    out = [b"%.2f %.2f m %.2f %.2f %.2f %.2f %.2f %.2f c" % first]
    out += [b"%.2f %.2f %.2f %.2f %.2f %.2f c" % p[:6] for p in points[1:]]
    return b" ".join(out) + b" h"


@dataclass
class Canvas:
    """One A4 page of drawing operations."""

    operations: list[bytes] = field(default_factory=list)

    @staticmethod
    def _y(top: float) -> float:
        return PAGE_HEIGHT - top

    def rect(
        self,
        x: float,
        top: float,
        width: float,
        height: float,
        *,
        fill: Color | None = None,
        stroke: Color | None = None,
        line_width: float = 1,
    ) -> None:
        """A rectangle with its top-left corner at (x, top)."""
        paint = b"B" if fill and stroke else b"f" if fill else b"S"
        ops = [b"q"]
        if fill:
            ops.append(_fill(fill))
        if stroke:
            ops += [_stroke(stroke), b"%.2f w" % line_width]
        rectangle = b"%.2f %.2f %.2f %.2f re" % (x, self._y(top + height), width, height)
        self.operations.append(b" ".join([*ops, rectangle, paint, b"Q"]))

    def line(self, x1: float, x2: float, top: float, color: Color, width: float = 0.75) -> None:
        y = self._y(top)
        self.operations.append(
            b"q %s %.2f w %.2f %.2f m %.2f %.2f l S Q" % (_stroke(color), width, x1, y, x2, y)
        )

    def text(
        self,
        x: float,
        baseline: float,
        text: str,
        size: float,
        *,
        bold: bool = False,
        color: Color = (0, 0, 0),
    ) -> None:
        """Text with its baseline `baseline` points below the top of the page."""
        self.operations.append(
            b"BT %s /%s %.2f Tf %.2f %.2f Td (%s) Tj ET"
            % (_fill(color), b"F2" if bold else b"F1", size, x, self._y(baseline), _escape(text))
        )

    def circle(self, cx: float, top: float, radius: float, color: Color) -> None:
        """A filled circle centered at (cx, top)."""
        self.operations.append(
            b" ".join([b"q", _fill(color), _circle(cx, self._y(top), radius), b"f Q"])
        )

    def mark(self, x: float, top: float, width: float, color: Color, dot: Color) -> None:
        """The GenLab mark, `width` points wide, with its top-left corner at (x, top)."""
        scale = width / logo.WIDTH
        ops = [
            b"q",
            b"%.5f 0 0 %.5f %.2f %.2f cm" % (scale, -scale, x, self._y(top)),
            _fill(color),
            *(_path("".join(subpath)) for subpath in logo.SUBPATHS),
            b"f",
            _fill(dot),
            _circle(*logo.DOT),
            b"f Q",
        ]
        self.operations.append(b" ".join(ops))

    def qr(self, modules: list[list[bool]], x: float, top: float, side: float) -> None:
        """The QR with `side` points on each side (its quiet zone included)."""
        self.operations.append(_qr_operations(modules, x, self._y(top), side))


def build_document(canvas: Canvas, title: str | None = None) -> bytes:
    """A one-page PDF with the drawing of the canvas, in Helvetica and Helvetica-Bold.

    The title, if given, is the document title that PDF viewers show in their tab."""
    stream = b"\n".join(canvas.operations)
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] "
        b"/Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> /Contents 4 0 R >>"
        % (PAGE_WIDTH, PAGE_HEIGHT),
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
    ]
    if title:
        objects.append(b"<< /Title (%s) /Producer (GenLab) >>" % _escape(title))
    return _serialize(objects, info=len(objects) if title else None)
