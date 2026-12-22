import functools
import sys

from PIL import ImageFont

from .config import FONT_FALLBACK


@functools.lru_cache(maxsize=None)
def get_font(path, size, weight=None):
    try:
        font = ImageFont.truetype(path, size)
    except OSError:
        print(f"⚠️  Font not found: {path} — using Pillow's default", file=sys.stderr)
        return ImageFont.load_default(size)
    if weight is not None:
        axes = font.get_variation_axes()
        font.set_variation_by_axes([weight if a["name"] == b"Weight" else a["default"] for a in axes])
    return font


@functools.lru_cache(maxsize=None)
def _has_glyph(path, char):
    if char.isspace():
        return True
    probe = ImageFont.truetype(path, 40)
    missing = "\ue000"  # private-use character: no font draws it
    return (probe.getbbox(char), bytes(probe.getmask(char))) != (
        probe.getbbox(missing), bytes(probe.getmask(missing))
    )


def font_for(font, char):
    """font, or the fallback font at the same size if font can't draw char."""
    if _has_glyph(font.path, char):
        return font
    return get_font(FONT_FALLBACK, int(font.size))


def text_runs(text, font):
    """Split text into [piece, font] runs, using the fallback font where needed."""
    runs = []
    for c in text:
        f = font_for(font, c)
        if runs and runs[-1][1] is f:
            runs[-1][0] += c
        else:
            runs.append([c, f])
    return runs


def runs_width(draw, runs):
    return sum(draw.textlength(t, font=f) for t, f in runs)


def draw_runs_centered(draw, center, runs, fill):
    x = center[0] - runs_width(draw, runs) / 2
    for t, f in runs:
        draw.text((x, center[1]), t, font=f, fill=fill, anchor="lm")
        x += draw.textlength(t, font=f)


def tracked_width(draw, text, font, tracking):
    return sum(draw.textlength(c, font=font_for(font, c)) for c in text) + tracking * (len(text) - 1)


def draw_tracked(draw, center_x, top, text, font, tracking, fill):
    """Letter-spaced text, centred on center_x."""
    x = center_x - tracked_width(draw, text, font, tracking) / 2
    ascent = font.getmetrics()[0]
    for c in text:
        f = font_for(font, c)
        draw.text((x, top + ascent - f.getmetrics()[0]), c, font=f, fill=fill)  # shared baseline
        x += draw.textlength(c, font=f) + tracking
