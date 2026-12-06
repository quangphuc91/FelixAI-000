"""Tests for core/units.py, core/files.py, and core/images.py."""

import struct
import zlib

import pytest

from solidworks_mcp.core import files, images, settings, units
from solidworks_mcp.core.results import Err, ToolError


# ---------------------------------------------------------------- units

@pytest.mark.parametrize(
    "raw,expected",
    [
        ("mm", "mm"),
        ("Millimeters", "mm"),
        ("in", "inch"),
        ("inches", "inch"),
        ('"', "inch"),
        ("ft", "ft"),
        ("feet", "ft"),
        ("'", "ft"),
        ("cm", "cm"),
        ("m", "m"),
    ],
)
def test_units_parse_aliases(raw, expected):
    assert units.parse(raw) == expected


def test_units_conversions_and_check_size():
    assert units.to_m(25.4, "mm") == pytest.approx(0.0254)
    assert units.to_m(1.0, "inch") == pytest.approx(0.0254)
    assert units.from_m(0.0254, "inch") == pytest.approx(1.0)
    assert units.size_m(50.0, "mm", "depth") == pytest.approx(0.05)

    with pytest.raises(ToolError) as exc:
        units.check_size(0.0, "depth")
    assert exc.value.code == Err.INPUT

    with pytest.raises(ToolError) as exc:
        units.check_size(600.0, "depth")
    assert exc.value.code == Err.INPUT

    with pytest.raises(ToolError) as exc:
        units.check_size("not-a-number", "depth")
    assert exc.value.code == Err.INPUT


@pytest.mark.xfail(strict=True, reason="M2 bug: units.check_size accepts Python bool True as 1.0 m")
def test_units_check_size_rejects_bool():
    with pytest.raises(ToolError) as exc:
        units.check_size(True, "depth")
    assert exc.value.code == Err.INPUT


@pytest.mark.xfail(strict=True, reason="M2 bug: units.size_m validates numeric strings in metres instead of converted unit")
def test_units_size_m_accepts_numeric_string_in_mm():
    # "600" mm == 0.6 m (valid!), not 600 m (> 500 m limit)
    assert units.size_m("600", "mm", "length") == pytest.approx(0.6)


# ---------------------------------------------------------------- files

def test_files_protected_paths_blocks_nested_writes(tmp_path):
    vault = tmp_path / "EngineeringVault"
    vault.mkdir()
    settings.set_override(protected_paths=[str(vault)])

    assert files.protected_root(str(vault / "sub" / "bracket.sldprt")) == str(vault)
    assert files.protected_root(str(tmp_path / "EngineeringVaultOther" / "a.sldprt")) is None

    with pytest.raises(ToolError) as exc:
        files.check_writable(str(vault / "sub" / "bracket.sldprt"))
    assert exc.value.code == Err.SAVE


# ---------------------------------------------------------------- images

def _make_bmp(width: int, height: int, bpp: int = 24, top_down: bool = False) -> bytes:
    """Build a minimal uncompressed 24-bit or 32-bit BMP in memory."""
    bytes_per_px = bpp // 8
    row_raw = width * bytes_per_px
    stride = (row_raw + 3) & ~3
    pixel_rows = []
    for y in range(height):
        row = bytearray()
        for x in range(width):
            # BGR(A) pattern
            r, g, b = (x * 40) % 256, (y * 60) % 256, 128
            row.extend([b, g, r] if bpp == 24 else [b, g, r, 255])
        row.extend(b"\x00" * (stride - row_raw))
        pixel_rows.append(bytes(row))
    if not top_down:
        pixel_rows.reverse()
    pixels = b"".join(pixel_rows)
    header_size = 14 + 40
    file_size = header_size + len(pixels)
    file_hdr = struct.pack("<2sIHHI", b"BM", file_size, 0, 0, header_size)
    dib_hdr = struct.pack(
        "<IiiHHIIiiII",
        40,
        width,
        -height if top_down else height,
        1,
        bpp,
        0,
        len(pixels),
        2835,
        2835,
        0,
        0,
    )
    return file_hdr + dib_hdr + pixels


def _parse_png_ihdr(png: bytes):
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    length, tag = struct.unpack(">I4s", png[8:16])
    assert tag == b"IHDR" and length == 13
    width, height, bit_depth, color_type = struct.unpack(">IIBB", png[16:26])
    return width, height, bit_depth, color_type


@pytest.mark.parametrize("bpp,top_down", [(24, False), (24, True), (32, False), (32, True)])
def test_bmp_to_png_roundtrip_and_dimensions(bpp, top_down):
    bmp = _make_bmp(6, 4, bpp=bpp, top_down=top_down)
    assert images.bmp_size(bmp[:26]) == (6, 4)

    png, w, h = images.bmp_to_png(bmp)
    assert (w, h) == (6, 4)
    assert _parse_png_ihdr(png) == (6, 4, 8, 2)
    assert png.endswith(b"IEND\xaeB`\x82")


def test_bmp_to_png_crop_and_pad():
    bmp = _make_bmp(10, 8, bpp=24)
    cropped, cw, ch = images.bmp_to_png(bmp, crop=(2, 1, 4, 3))
    assert (cw, ch) == (4, 3)
    assert _parse_png_ihdr(cropped)[:2] == (4, 3)

    padded, pw, ph = images.bmp_to_png(bmp, pad_to=(14, 12))
    assert (pw, ph) == (14, 12)
    assert _parse_png_ihdr(padded)[:2] == (14, 12)
