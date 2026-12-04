"""Short-lived PDF decoder. Only natal cells leave this process."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from io import BytesIO
import math
import sys

from pypdf import PdfReader

from astai.pdf_fields import FIELDS, field_key, normalize
from astai.pdf_intake import BirthPreview, IntakeError, MAX_BYTES, MAX_PAGES, ReviewField, SourceValue

OTHER_LABELS = {
    "sex", "gender", "day of birth", "julian day", "ayan", "day", "sid", "tithi", "paksha",
    "local time correction", "war time correction", "lmt at birth", "gmt at birth",
}


@dataclass(frozen=True)
class Cell:
    x: float
    y: float
    text: str


def _page_rows(page) -> list[list[Cell]]:
    cells = []

    def visit(text, cm, tm, _font, _size):
        # Transform the text origin into page coordinates, independent of paint order.
        text = text.strip()
        if not text or len(text) > 180 or "\n" in text or "\r" in text:
            return
        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
        if math.isfinite(x) and math.isfinite(y):
            cells.append(Cell(x, y, text))
        if len(cells) > 6000:
            raise IntakeError("The PDF page is too complex for this intake.")

    page.extract_text(orientations=(0,), visitor_text=visit)
    rows: list[list[Cell]] = []
    for cell in sorted(cells, key=lambda c: (-c.y, c.x)):
        if not rows or rows[-1][0].y - cell.y > 2.5:
            rows.append([])
        rows[-1].append(cell)
    return [sorted(row, key=lambda c: c.x) for row in rows]


def _pairs(rows: list[list[Cell]], traditional: bool):
    def key(cell):
        return field_key(cell.text, traditional=traditional)

    def is_heading(cell):
        return bool(key(cell)) or cell.text.casefold() in OTHER_LABELS

    # Stop at the next column of row labels even if the current value is blank.
    label_columns = sorted({cell.x for row in rows for cell in row if key(cell)})
    birth_year = None
    consumed = -1
    for index, row in enumerate(rows):
        if index == consumed:
            continue
        birth = [c.x for c in row if c.text.casefold() in ("janam (birth)", "birth", "natal")]
        year = [c.x for c in row if c.text.casefold() in ("varsha (year)", "year", "annual")]
        if year or birth:
            birth_year = (birth[0], year[0]) if len(birth) == len(year) == 1 else ()
            continue
        if birth_year is not None:
            labels = [c for c in row if key(c)]
            if len(labels) == 1 and birth_year:
                natal_x, year_x = birth_year
                values = [c for c in row if c != labels[0] and abs(c.x - natal_x) < abs(c.x - year_x)]
                if len(values) == 1:
                    yield key(labels[0]), labels[0].text, values[0].text
            continue
        below = rows[index + 1] if index + 1 < len(rows) else []
        aligned_data = bool(below) and not any(is_heading(c) for c in below) and all(
            any(abs(c.x - h.x) <= 6 for h in row) for c in below
        )
        if all(is_heading(c) for c in row) or (sum(is_heading(c) for c in row) >= 2 and aligned_data):
            # Horizontal headings bind by x, including when a value is absent
            # or the PDF painted the columns in a different order.
            if not below or row[0].y - below[0].y > 40 or any(is_heading(c) for c in below):
                continue
            consumed = index + 1
            for i, heading in enumerate(row):
                if not key(heading):
                    continue
                right = row[i + 1].x - 3 if i + 1 < len(row) else math.inf
                if len(row) == 1:
                    right = heading.x + 6
                matches = [v for v in below if heading.x - 3 <= v.x < right]
                if len(matches) == 1:
                    yield key(heading), heading.text, matches[0].text
            continue
        if aligned_data and len(row) > 1 and any(key(c) in ("name", "place") for c in row):
            # One known label among unfamiliar columns can be either a heading
            # or a row label. Neither neighbor is a reliable value.
            continue
        for i, heading in enumerate(row[:-1]):
            field = key(heading)
            if not field:
                continue
            value = row[i + 1]
            right = next((x - 3 for x in label_columns if x > heading.x + 6), math.inf)
            if heading.x + 3 < value.x < right and not is_heading(value):
                yield field, heading.text, value.text


def _panel(rows, traditional: bool):
    name = "traditional" if traditional else "basic details"
    for i, row in enumerate(rows):
        heading = next((cell for cell in row if cell.text.casefold() == name), None)
        if heading is None:
            continue
        peers = [c for c in row if c != heading]
        left = heading.x - 6 if any(c.x < heading.x for c in peers) else -math.inf
        right = min((c.x - 6 for c in peers if c.x > heading.x), default=math.inf)
        section = []
        for following in rows[i + 1:]:
            if any(c.text.casefold().startswith(("favourable points", "ghatak", "lagna chart", "planetary positions")) for c in following):
                break
            in_panel = [c for c in following if left <= c.x < right]
            if in_panel:
                section.append(in_panel)
        yield from _pairs(section, traditional)


def _add_traditional(natal, adjacent):
    def values(panel, key):
        return {c.value.casefold() for c in panel.get(key, ()) if c.value is not None}

    primary_name, adjacent_name = values(natal, "name"), values(adjacent, "name")
    if primary_name and adjacent_name and primary_name != adjacent_name:
        raise IntakeError("Choose a PDF containing one natal chart. The names on the natal panels differ.")
    matches = 0
    conflict = False
    for field in ("date_of_birth", "time_of_birth", "place"):
        left, right = values(natal, field), values(adjacent, field)
        if left and right:
            if left == right and len(left) == 1:
                matches += 1
            else:
                conflict = True
    same_name = bool(primary_name and primary_name == adjacent_name and len(primary_name) == 1)
    linked = not conflict and (same_name or matches >= 2)
    for field, items in adjacent.items():
        if field not in natal and not linked:
            items = [item.model_copy(update={"linked_to_natal_panel": False}) for item in items]
        natal[field].extend(items)


def _decode(data: bytes) -> BirthPreview:
    reader = PdfReader(BytesIO(data), strict=True)
    if reader.is_encrypted:
        raise IntakeError("This PDF is password-protected. Use an unlocked copy or manual entry.")
    if len(reader.pages) > MAX_PAGES:
        raise IntakeError(f"Choose a PDF of {MAX_PAGES} pages or fewer.")
    sources: dict[str, list[SourceValue]] = defaultdict(list)
    natal_page = None
    for number, page in enumerate(reader.pages, 1):
        rows = _page_rows(page)
        competing = ("varshaphal", "annual predictions", "kp system", "k.p. system")
        stop = next((i for i, row in enumerate(rows) if any(
            c.text.strip("| ").casefold().startswith(competing) for c in row
        )), len(rows))
        rows = rows[:stop]
        titles = {c.text.casefold() for row in rows for c in row}
        branded = any("astrosage" in t for t in titles)
        basic = "basic details" in titles and (branded or "avkahada chakra" in titles)
        traditional = (
            natal_page == number - 1 and "traditional" in titles and branded and {"name", "julian day"} <= titles
        )
        if not (basic or traditional):
            continue
        if basic:
            heading_count = sum(c.text.casefold() == "basic details" for row in rows for c in row)
            if natal_page is not None or heading_count != 1:
                raise IntakeError("Choose a PDF containing one natal chart. Multiple Basic Details panels were found.")
            natal_page = number
            traditional = False
        panel: dict[str, list[SourceValue]] = defaultdict(list)
        for field, label, raw in _panel(rows, traditional):
            # Compact dotted coordinates on the Traditional chart use a different
            # convention. The Basic Details panel owns coordinates and timezone.
            if traditional and field not in ("name", "date_of_birth", "time_of_birth", "place", "ayanamsa"):
                continue
            if len(raw) > 100 or len(panel[field]) >= 12:
                raise IntakeError("The natal panel has too many or overlong values. Use manual entry.")
            value, reason = normalize(field, raw, label)
            panel[field].append(SourceValue(page=number, label=label, snippet=raw, value=value, reason=reason))
        if basic and not panel:
            raise IntakeError("The natal table has no readable labeled values. Use manual entry.")
        if basic:
            sources.update(panel)
        else:
            _add_traditional(sources, panel)
    if natal_page is None or not sources:
        raise IntakeError("No supported text-based Basic Details panel was found. Enter the birth details manually.")
    fields = {}
    for field in FIELDS:
        items = sources[field]
        values = {item.value for item in items}
        if any(not item.linked_to_natal_panel for item in items):
            suggested, reason = None, "Adjacent table identity is unconfirmed; verify the cell before entering it"
        elif len(values) == 1 and None not in values:
            suggested = items[0].value
            reason = items[0].reason
        elif not items:
            suggested, reason = None, "Missing from the natal panel"
        else:
            suggested = None
            reason = "Conflicting natal values; choose a correction" if len(values) > 1 else items[0].reason
        fields[field] = ReviewField(suggested=suggested, reason=reason, sources=items)
    return BirthPreview(fields=fields)


def main() -> int:
    try:
        if sys.platform.startswith("linux"):
            import resource

            memory = 512 * 1024 * 1024
            soft, hard = resource.getrlimit(resource.RLIMIT_AS)
            ceiling = min(n for n in (soft, hard, memory) if n != resource.RLIM_INFINITY)
            resource.setrlimit(resource.RLIMIT_AS, (ceiling, hard))
        result = _decode(sys.stdin.buffer.read(MAX_BYTES + 1))
        sys.stdout.write(result.model_dump_json())
        return 0
    except IntakeError as exc:
        sys.stdout.write(str(exc))
    except Exception:
        sys.stdout.write("This PDF could not be decoded. Choose a readable text PDF or enter the details manually.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
