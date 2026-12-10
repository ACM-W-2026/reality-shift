"""Server-side localisation scoring over predecoded private mask runs.

Coordinates use the top-left origin. Mask rows contain half-open pixel runs.
The content loader must supply verified mask data; this module never exposes it.
"""

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class LocalizationResult:
    hit_pixels: int
    selected_pixels: int
    mask_pixels: int
    passed: bool


def _union(intervals):
    result = []
    for start, end in sorted(intervals):
        if result and start <= result[-1][1]:
            result[-1] = (result[-1][0], max(end, result[-1][1]))
        else:
            result.append((start, end))
    return result


def evaluate_regions(
    rectangles,
    mask_rows,
    width,
    height,
    *,
    min_recall=0.6,
    min_precision=0.1,
    max_fraction=0.05,
):
    """Compare bounded normalized rectangles with a private binary mask.

    Thresholds are event policy inputs; the defaults are provisional and must
    be validated against the final images and cold player tests.
    """
    if width <= 0 or height <= 0 or len(mask_rows) != height:
        raise ValueError("Invalid mask dimensions")
    if not (0 < min_recall <= 1 and 0 < min_precision <= 1 and 0 < max_fraction <= 1):
        raise ValueError("Invalid localisation thresholds")
    if len(rectangles) > 128:
        raise ValueError("Too many regions")
    pixel_rects = []
    for rect in rectangles:
        if len(rect) != 4 or any(
            type(x) not in (int, float) or not isfinite(x) for x in rect
        ):
            raise ValueError("Invalid normalized region")
        x1, y1, x2, y2 = rect
        if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
            raise ValueError("Invalid normalized region")
        # Bounds are inclusive pixel indices; runs below use half-open ranges.
        pixel_rects.append(
            (
                round(x1 * (width - 1)),
                round(y1 * (height - 1)),
                round(x2 * (width - 1)) + 1,
                round(y2 * (height - 1)) + 1,
            )
        )
    selected = hits = mask_size = 0
    for y, row in enumerate(mask_rows):
        for start, end in row:
            if (
                type(start) is not int
                or type(end) is not int
                or not 0 <= start < end <= width
            ):
                raise ValueError("Invalid private mask run")
        mask = _union(row)
        chosen = _union([(x1, x2) for x1, y1, x2, y2 in pixel_rects if y1 <= y < y2])
        mask_size += sum(end - start for start, end in mask)
        selected += sum(end - start for start, end in chosen)
        hits += sum(max(0, min(b, d) - max(a, c)) for a, b in mask for c, d in chosen)
    if mask_size == 0:
        raise ValueError("Private mask is empty")
    passed = bool(
        selected
        and selected <= width * height * max_fraction
        and hits / mask_size >= min_recall
        and hits / selected >= min_precision
    )
    return LocalizationResult(hits, selected, mask_size, passed)


def decode_mask(data, width, height, threshold):
    """Decode the release's 8-bit grayscale PNG into sparse runs at startup."""
    import struct
    import zlib

    if data[:8] != b"\x89PNG\r\n\x1a\n" or struct.unpack(">IIBBBBB", data[16:29]) != (
        width,
        height,
        8,
        0,
        0,
        0,
        0,
    ):
        raise ValueError("Unexpected private mask format")
    chunks = []
    offset = 8
    while offset + 12 <= len(data):
        size, tag = struct.unpack_from(">I4s", data, offset)
        if tag == b"IDAT":
            chunks.append(data[offset + 8 : offset + 8 + size])
        offset += size + 12
    expected = (width + 1) * height
    decoder = zlib.decompressobj()
    raw = decoder.decompress(b"".join(chunks), expected + 1)
    if len(raw) != expected or not decoder.eof:
        raise ValueError("Unexpected private mask size")
    previous = bytearray(width)
    rows = []
    for y in range(height):
        start = y * (width + 1)
        mode = raw[start]
        row = bytearray(raw[start + 1 : start + 1 + width])
        if mode > 4:
            raise ValueError("Invalid PNG filter")
        for x, value in enumerate(row):
            left = row[x - 1] if x else 0
            up = previous[x]
            diagonal = previous[x - 1] if x else 0
            if mode == 4:
                estimate = left + up - diagonal
                predictor = min((left, up, diagonal), key=lambda n: abs(estimate - n))
            else:
                predictor = (0, left, up, (left + up) // 2)[mode]
            row[x] = (value + predictor) & 255
        runs = []
        start = None
        for x, value in enumerate(row):
            if value >= threshold and start is None:
                start = x
            elif value < threshold and start is not None:
                runs.append((start, x))
                start = None
        if start is not None:
            runs.append((start, width))
        rows.append(runs)
        previous = row
    return rows
