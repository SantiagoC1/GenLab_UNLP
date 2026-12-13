"""The GenLab look of every PDF the platform generates.

One module for the identity and the building blocks, so all the documents share the same header
with the mark and the name, the same palette, the same typography and the same footer. A document
is a `Document` that is filled from the top down with blocks (title, cards of key/value data,
tables, bullet lists, notices, signature lines) and closed with `build()`.

Colors are the ones of the light theme of the frontend (`frontend/src/index.css`). Every piece of
information is also told by its text and its shape, never by color alone, so a page reads the
same printed in black and white. The page is one A4 sheet: if the content does not fit,
`build()` raises instead of drawing outside of it.

Typography: Helvetica and Helvetica-Bold (WinAnsi), which cover every accent and the "ñ" of
Spanish. Widths are measured with the real font metrics (`pdf.text_width`), so text is wrapped
to fit its box and never crosses the margins.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.documentos.pdf import (
    Canvas,
    Color,
    build_document,
    rgb,
    text_width,
    wrap_text,
)

INK = rgb("#14122B")
MUTED = rgb("#565B73")
BRAND = rgb("#5B34D6")
BRAND_SOFT = rgb("#ECE8FB")
SIGNAL = rgb("#B4531A")
PANEL = rgb("#EEF0F8")
HAIR = rgb("#D5D9E8")
LINE = rgb("#767B96")  # the lines to write on, darker than a hairline so they print
OK = rgb("#09694A")
OK_SOFT = rgb("#E7F3EE")
WARN = rgb("#8A5D0E")
WARN_SOFT = rgb("#F6F0E4")
ERROR = rgb("#B72C2A")
ERROR_SOFT = rgb("#FBECEB")
INFO = rgb("#0A6674")
INFO_SOFT = rgb("#E7F2F3")

LEFT, RIGHT = 56, 539
WIDTH = RIGHT - LEFT
HEADER_LINE = 106
CONTENT_TOP = 134
FOOTER_LINE = 764
CONTENT_BOTTOM = FOOTER_LINE - 10

FOOTER_TEXT = "Documento generado por GenLab · Laboratorio de genética"

# Argentina has no daylight saving time, so a fixed offset is enough.
ARG = timezone(timedelta(hours=-3), "ART")

# Lowercase particles inside a person's name ("María de los Ángeles").
_NAME_PARTICLES = {"de", "del", "la", "las", "los", "y", "e", "da", "do", "van", "von", "di"}

# (text color, fill) of each kind of notice.
_TONES: dict[str, tuple[Color, Color]] = {
    "brand": (BRAND, BRAND_SOFT),
    "info": (INFO, INFO_SOFT),
    "warn": (WARN, WARN_SOFT),
    "ok": (OK, OK_SOFT),
    "error": (ERROR, ERROR_SOFT),
}


def title_case_name(name: str) -> str:
    """ "joel martinez" as "Joel Martinez". Particles stay lowercase and "o'brien" is "O'Brien"."""

    def capitalize(word: str) -> str:
        for separator in ("-", "'"):
            if separator in word:
                return separator.join(capitalize(part) for part in word.split(separator))
        return word[:1].upper() + word[1:].lower()

    words = name.split()
    return " ".join(
        word.lower() if index and word.lower() in _NAME_PARTICLES else capitalize(word)
        for index, word in enumerate(words)
    )


def format_date(moment: datetime) -> str:
    """dd/mm/aaaa, in Argentine time."""
    return f"{moment.astimezone(ARG):%d/%m/%Y}"


def format_time(moment: datetime) -> str:
    """HH:MM, in Argentine time."""
    return f"{moment.astimezone(ARG):%H:%M}"


@dataclass(frozen=True)
class Field:
    """A piece of data of a card: a small label and its value."""

    label: str
    value: str
    size: float = 12
    full: bool = False  # takes the whole row of the card instead of sharing it with the next one


@dataclass(frozen=True)
class Card:
    """A panel with a heading and its fields. `highlight` is for the data to find at a glance."""

    heading: str
    fields: tuple[Field, ...]
    highlight: bool = False

    PADDING = 16
    MAX_VALUE_LINES = 2

    def _rows(self) -> list[list[Field]]:
        rows: list[list[Field]] = []
        for field in self.fields:
            if field.full or not rows or len(rows[-1]) == 2 or rows[-1][0].full:
                rows.append([field])
            else:
                rows[-1].append(field)
        return rows

    def _value_lines(self, field: Field, width: float) -> list[str]:
        lines = wrap_text(field.value, field.size, width, bold=True)
        if len(lines) > self.MAX_VALUE_LINES:
            lines = lines[: self.MAX_VALUE_LINES]
            lines[-1] = lines[-1].rstrip() + "…"
        return lines

    def _column_width(self, row: list[Field], width: float) -> float:
        inner = width - 2 * self.PADDING
        return inner if len(row) == 1 else (inner - 16) / 2

    @staticmethod
    def _line_height(field: Field) -> float:
        return field.size + 4

    def _row_height(self, row: list[Field], width: float) -> float:
        column = self._column_width(row, width)
        return max(
            13 + len(self._value_lines(field, column)) * self._line_height(field) for field in row
        )

    def height(self, width: float) -> float:
        rows = self._rows()
        gaps = 10 * (len(rows) - 1)
        return 2 * self.PADDING + 14 + sum(self._row_height(row, width) for row in rows) + gaps

    def draw(self, canvas: Canvas, x: float, top: float, width: float, height: float) -> None:
        canvas.rect(x, top, width, height, fill=BRAND_SOFT if self.highlight else PANEL)
        if self.highlight:
            canvas.rect(x, top, 4, height, fill=BRAND)
        pad = self.PADDING
        canvas.text(
            x + pad,
            top + pad + 8,
            self.heading.upper(),
            9,
            bold=True,
            color=BRAND if self.highlight else MUTED,
        )
        cursor = top + pad + 14
        for row in self._rows():
            column = self._column_width(row, width)
            for index, field in enumerate(row):
                left = x + pad + index * (column + 16)
                canvas.text(left, cursor + 10, field.label, 9, color=MUTED)
                baseline = cursor + 13 + field.size
                for line in self._value_lines(field, column):
                    canvas.text(left, baseline, line, field.size, bold=True, color=INK)
                    baseline += self._line_height(field)
            cursor += self._row_height(row, width) + 10


class Document:
    """One A4 page with the GenLab header and footer, filled from the top down."""

    def __init__(
        self,
        kind: str,
        *,
        title: str | None = None,
        reference: str | None = None,
        issued_at: datetime | None = None,
    ) -> None:
        """`kind` is the type of document shown in the header; `title` is the one the PDF viewer
        shows in its tab. `reference` is a line printed in the footer, in bold, to identify the
        document (for example the code of a coupon)."""
        self.canvas = Canvas()
        self.y: float = CONTENT_TOP - 8
        self.title = title or kind
        self.reference = reference
        self.issued_at = issued_at or datetime.now(ARG)
        self._header(kind)

    # --- frame ----------------------------------------------------------------------------

    def _header(self, kind: str) -> None:
        page = self.canvas
        page.mark(LEFT, 52, 54, BRAND, SIGNAL)
        page.text(LEFT + 66, 77, "GenLab", 22, bold=True, color=INK)
        page.text(RIGHT - text_width(kind, 12), 77, kind, 12, color=MUTED)
        page.line(LEFT, RIGHT, HEADER_LINE, HAIR)

    def _footer(self) -> None:
        page = self.canvas
        page.line(LEFT, RIGHT, FOOTER_LINE, HAIR)
        if self.reference:
            page.text(LEFT, FOOTER_LINE + 20, self.reference, 10, bold=True, color=INK)
        baseline = FOOTER_LINE + 38
        page.text(LEFT, baseline, FOOTER_TEXT, 9, color=MUTED)
        issued = f"Emitido el {format_date(self.issued_at)} · Página 1 de 1"
        page.text(RIGHT - text_width(issued, 9), baseline, issued, 9, color=MUTED)

    def build(self) -> bytes:
        """Closes the page with its footer and returns the PDF."""
        if self.y > CONTENT_BOTTOM:
            raise ValueError("The content of the document does not fit in one page.")
        self._footer()
        return build_document(self.canvas, self.title)

    # --- blocks ---------------------------------------------------------------------------

    def space(self, points: float) -> None:
        self.y += points

    def title_block(self, title: str, subtitle: str | None = None) -> None:
        """The title of the document, big, with an optional line below it. Long titles wrap."""
        for line in wrap_text(title, 26, WIDTH, bold=True):
            self.y += 32
            self.canvas.text(LEFT, self.y, line, 26, bold=True, color=INK)
        self.y += 6
        if subtitle:
            for line in wrap_text(subtitle, 12, WIDTH):
                self.y += 18
                self.canvas.text(LEFT, self.y, line, 12, color=MUTED)
        self.y += 22

    def paragraph(
        self, text: str, *, size: float = 11, bold: bool = False, color: Color = INK
    ) -> None:
        """Wrapped text across the whole width."""
        for line in wrap_text(text, size, WIDTH, bold=bold):
            self.y += size + 5
            self.canvas.text(LEFT, self.y, line, size, bold=bold, color=color)
        self.y += 12

    def cards(self, *cards: Card) -> None:
        """One or more cards in a row, with the same height."""
        gap = 16
        width = (WIDTH - gap * (len(cards) - 1)) / len(cards)
        height = max(card.height(width) for card in cards)
        for index, card in enumerate(cards):
            card.draw(self.canvas, LEFT + index * (width + gap), self.y, width, height)
        self.y += height + 16

    def bullets(self, heading: str, items: tuple[str, ...] | list[str]) -> None:
        """A list with a colored dot before each item."""
        self.canvas.text(LEFT, self.y + 14, heading, 13, bold=True, color=INK)
        self.y += 28
        for item in items:
            lines = wrap_text(item, 11, WIDTH - 24)
            self.canvas.circle(LEFT + 6, self.y + 12, 3, BRAND)
            for line in lines:
                self.y += 16
                self.canvas.text(LEFT + 20, self.y, line, 11, color=INK)
            self.y += 6
        self.y += 4

    def table(
        self,
        headers: tuple[str, ...],
        rows: list[tuple[str, ...]],
        widths: tuple[float, ...],
        *,
        row_height: float = 22,
    ) -> None:
        """A simple table. The columns take `widths` points each (they add up to the page width).
        If the rows do not fit in the page, the last line says how many were left out."""
        self.canvas.rect(LEFT, self.y, WIDTH, row_height, fill=PANEL)
        x = LEFT
        for header, width in zip(headers, widths, strict=True):
            self.canvas.text(x + 10, self.y + row_height - 7, header, 10, bold=True, color=MUTED)
            x += width
        self.y += row_height
        room = int((CONTENT_BOTTOM - self.y - 16) // row_height)
        shown = rows if len(rows) <= room else rows[: max(room - 1, 0)]
        for row in shown:
            x = LEFT
            for cell, width in zip(row, widths, strict=True):
                lines = wrap_text(cell, 11, width - 20)
                text = lines[0] if len(lines) == 1 else lines[0].rstrip(" .") + "…"
                self.canvas.text(x + 10, self.y + row_height - 7, text, 11, color=INK)
                x += width
            self.y += row_height
            self.canvas.line(LEFT, RIGHT, self.y, HAIR)
        if len(shown) < len(rows):
            left_out = len(rows) - len(shown)
            noun = "fila" if left_out == 1 else "filas"
            self.canvas.text(
                LEFT + 10,
                self.y + row_height - 7,
                f"… y {left_out} {noun} más",
                10,
                color=MUTED,
            )
            self.y += row_height
        self.y += 16

    def notice(self, text: str, *, label: str, tone: str = "info") -> None:
        """A highlighted box. The label says what kind of notice it is, so color is not the only
        cue."""
        color, fill = _TONES[tone]
        lines = wrap_text(text, 11, WIDTH - 40)
        height = 2 * 14 + 14 + len(lines) * 16
        self.canvas.rect(LEFT, self.y, WIDTH, height, fill=fill, stroke=color, line_width=0.75)
        self.canvas.rect(LEFT, self.y, 4, height, fill=color)
        self.canvas.text(LEFT + 20, self.y + 26, label.upper(), 9, bold=True, color=color)
        baseline = self.y + 26
        for line in lines:
            baseline += 16
            self.canvas.text(LEFT + 20, baseline, line, 11, color=INK)
        self.y += height + 16

    def signature_lines(self, labels: tuple[str, ...]) -> None:
        """One line to write on per label, with the label before it."""
        for label in labels:
            self.y += 34
            self.canvas.text(LEFT, self.y, label, 11, bold=True, color=INK)
            start = LEFT + text_width(label, 11, bold=True) + 10
            self.canvas.line(start, RIGHT, self.y + 2, LINE)
        self.y += 14
