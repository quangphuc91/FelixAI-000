"""Pure-Python DXF inspection and flat-pattern bend layer rewriting.

SolidWorks flat-pattern DXF export places cut geometry, bend lines, and bend notes
together on layer 0. This module diffs two exports (with and without bend lines),
moves bend lines and MTEXT/TEXT notes onto layer BEND, and injects a valid
AcDbLayerTableRecord with an incremented $HANDSEED handle.
"""

BEND_LAYER = "BEND"
TEXT_ENTITIES = ("MTEXT", "TEXT")

# DXF header $INSUNITS (code 70) -> unit name
DXF_UNITS = {1: "inch", 2: "ft", 4: "mm", 5: "cm", 6: "m"}


def dxf_unit(path, fallback=None):
    """The length unit a DXF file is written in, from its $INSUNITS header value."""
    try:
        with open(path, encoding="latin-1") as f:
            lines = [line.strip() for line in f.read().splitlines()]
        at = lines.index("$INSUNITS")
        return DXF_UNITS.get(int(lines[at + 2]), fallback)
    except (OSError, ValueError, IndexError):
        return fallback


def dxf_lines(raw: list) -> list:
    """[(index of the LINE's layer value line, rounded end points)] for LINE entities in ENTITIES."""
    pairs = [(raw[i].strip(), i + 1) for i in range(0, len(raw) - 1, 2)]
    out, in_entities, current = [], False, None
    for code, at in pairs:
        val = raw[at].strip()
        if code == "0":
            if current and current[0] is not None:
                out.append((current[0], tuple(sorted([(current[1].get("10"), current[1].get("20")),
                                                      (current[1].get("11"), current[1].get("21"))]))))
            current = [None, {}] if in_entities and val == "LINE" else None
            if val == "ENDSEC":
                in_entities = False
        elif code == "2" and val == "ENTITIES":
            in_entities = True
        elif current is not None:
            if code == "8":
                current[0] = at
            elif code in ("10", "20", "11", "21"):
                current[1][code] = round(float(val), 6)
    return out


def dxf_texts(raw: list) -> list:
    """[index of the layer value line] of the text entities (bend notes) in ENTITIES."""
    out, in_entities, current = [], False, False
    for i in range(0, len(raw) - 1, 2):
        code, val = raw[i].strip(), raw[i + 1].strip()
        if code == "0":
            current = in_entities and val in TEXT_ENTITIES
            if val == "ENDSEC":
                in_entities = False
        elif code == "2" and val == "ENTITIES":
            in_entities = True
        elif current and code == "8":
            out.append(i + 1)
    return out


def drop_texts(text: str) -> str:
    """Return DXF text with all MTEXT/TEXT entities removed from ENTITIES."""
    raw = text.splitlines(keepends=True)
    keep, in_entities, skipping = [], False, False
    for i in range(0, len(raw) - 1, 2):
        code, val = raw[i].strip(), raw[i + 1].strip()
        if code == "0":
            skipping = in_entities and val in TEXT_ENTITIES
            if val == "ENDSEC":
                in_entities = False
        elif code == "2" and val == "ENTITIES":
            in_entities = True
        if not skipping:
            keep += raw[i:i + 2]
    return "".join(keep + raw[len(raw) - len(raw) % 2:])


def bend_layer(with_bends: str, without: str) -> tuple:
    """Move bend lines and bend notes to layer BEND and add the layer table record."""
    raw = with_bends.splitlines(keepends=True)
    plain = {ends for _at, ends in dxf_lines(without.splitlines(keepends=True))}
    lines = [at for at, ends in dxf_lines(raw) if ends not in plain]
    notes = dxf_texts(raw)
    bends = lines + notes
    if not bends:
        return with_bends, 0, 0
    strip = [line.strip() for line in raw]
    eol = raw[0][len(raw[0].rstrip("\r\n")):] or "\n"

    def line(code, val):
        return [f"{code:>3}{eol}", f"{val}{eol}"]

    try:
        seed_at = strip.index("$HANDSEED") + 2
        handle = int(strip[seed_at], 16)
        table = next(i for i in range(1, len(strip) - 1, 2) if strip[i - 1] == "0" and strip[i] == "TABLE"
                     and strip[i + 1] == "2" and strip[i + 2] == "LAYER")
        owner = strip[table + 4] if strip[table + 3] == "5" else "0"
        count_at = next(i for i in range(table + 3, len(strip), 2) if strip[i] == "70") + 1
        end = next(i for i in range(table + 1, len(strip) - 1, 2) if strip[i] == "0" and strip[i + 1] == "ENDTAB")
        plot_style = next((strip[i + 1] for i in range(table + 1, end, 2) if strip[i] == "390"), None)
        have_layer = any(strip[i] == "2" and strip[i + 1] == BEND_LAYER for i in range(table + 1, end, 2))
    except (ValueError, StopIteration, IndexError):
        return with_bends, 0, 0

    for at in bends:
        raw[at] = BEND_LAYER + eol
    if have_layer:
        return "".join(raw), len(lines), len(notes)

    record = (line(0, "LAYER") + line(5, f"{handle:X}") + line(330, owner) + line(100, "AcDbSymbolTableRecord")
              + line(100, "AcDbLayerTableRecord") + line(2, BEND_LAYER) + line(70, 0) + line(62, 1)
              + line(6, "Continuous") + line(370, -3) + (line(390, plot_style) if plot_style else []))
    raw[end:end] = record
    raw[count_at] = f"{int(strip[count_at]) + 1}{eol}"
    raw[seed_at] = f"{handle + 1:X}{eol}"
    return "".join(raw), len(lines), len(notes)


def final_dxf(with_bends: str, without: str) -> tuple:
    """Build final DXF text from exports with and without bend lines.

    Returns (text, lines_moved [-1 if stripped], notes_moved).
    """
    text, moved, notes = bend_layer(with_bends, without)
    if moved or notes:
        return text, moved, notes
    if len(dxf_lines(with_bends.splitlines(keepends=True))) != len(dxf_lines(without.splitlines(keepends=True))):
        return drop_texts(without), -1, 0
    return drop_texts(with_bends), 0, 0
