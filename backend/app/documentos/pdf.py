"""Minimal PDF writer for the documents the platform generates (coupons, extraction order...).

One A4 page per call, Helvetica text and an optional QR drawn as vector squares. It has no
dependencies on purpose: adding a PDF library needs the team's approval.
"""

import textwrap
from dataclasses import dataclass, field

from app.documentos import logo

PAGE_WIDTH, PAGE_HEIGHT = 595, 842
MARGIN = 56
WRAP_COLUMNS = {10: 95, 12: 80, 20: 48}


@dataclass(frozen=True)
class Line:
    text: str
    size: int = 12
    gap: int = 0  # extra points of space before the line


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


def build_pdf(lines: list[Line], qr: list[list[bool]] | None = None) -> bytes:
    """Builds a one-page PDF with the lines from the top and the QR (if any) below them."""
    content: list[bytes] = []
    y = PAGE_HEIGHT - MARGIN
    for line in lines:
        y -= line.gap
        columns = WRAP_COLUMNS.get(line.size, 80)
        for part in textwrap.wrap(line.text, columns) or [""]:
            y -= line.size + 4
            content.append(
                b"BT /F1 %d Tf %d %.2f Td (%s) Tj ET" % (line.size, MARGIN, y, _escape(part))
            )
    if qr is not None:
        content.append(_qr_operations(qr, MARGIN, y - 24, 150))
    stream = b"\n".join(content)

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>" % (PAGE_WIDTH, PAGE_HEIGHT),
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    return _serialize(objects)


def _serialize(objects: list[bytes]) -> bytes:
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


def text_width(text: str, size: float, bold: bool = False) -> float:
    """Approximate width of the text in Helvetica, enough to size a label around it."""
    total = 0.0
    for char in text:
        if char in "il.,:;'| ":
            total += 0.28
        elif char in "ftjrI1()-":
            total += 0.36
        elif char in "mwMW%":
            total += 0.85
        elif char.isupper() or char.isdigit():
            total += 0.64
        else:
            total += 0.54
    return total * size * (1.06 if bold else 1.0)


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


def build_document(canvas: Canvas) -> bytes:
    """A one-page PDF with the drawing of the canvas, in Helvetica and Helvetica-Bold."""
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
    return _serialize(objects)
