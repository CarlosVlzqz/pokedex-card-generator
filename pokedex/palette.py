"""Gradient colours: the type colours plus a colour from the Pokémon's own artwork that
stands apart from them, so the background never turns plain or muddy."""
import colorsys
import math

from PIL import Image

from .effects import soften, type_rgb

MIN_CHROMA = 0.18   # below this a colour is gray, beige or shading: never used
MUTED_CHROMA = 0.12  # main colour for art with nothing vivid (Luxio's blue-gray)
MIN_DIST = 90       # how different two neighbouring stops must be (redmean RGB distance)
MIN_HUE = 35        # degrees between the main and secondary colours
MIN_SHARE = 0.04    # ignore colours covering less of the art than this


def hls(rgb):
    return colorsys.rgb_to_hls(*(c / 255 for c in rgb))


def chroma(rgb):
    return (max(rgb) - min(rgb)) / 255


def vivid(rgb, minimum=MIN_CHROMA):
    return chroma(rgb) >= minimum and 0.12 < hls(rgb)[1] < 0.9


def dist(a, b):
    r = (a[0] + b[0]) / 2
    dr, dg, db = (x - y for x, y in zip(a, b))
    return math.sqrt((2 + r / 256) * dr * dr + 4 * dg * dg + (2 + (255 - r) / 256) * db * db)


def hue_gap(a, b):
    d = abs(hls(a)[0] - hls(b)[0]) * 360
    return min(d, 360 - d)


def shifted(rgb, dl):
    h, l, s = hls(rgb)
    return tuple(round(c * 255) for c in colorsys.hls_to_rgb(h, min(max(l + dl, 0), 1), s))


def sprite_colors(sprite, minimum=MIN_CHROMA, n=8):
    """The art's colours at least this vivid, most prominent first (share weighted by how vivid)."""
    small = sprite.copy()
    small.thumbnail((96, 96))
    px = [p[:3] for p in small.get_flattened_data() if p[3] > 200]
    if not px:
        return []
    strip = Image.new("RGB", (len(px), 1))
    strip.putdata(px)
    q = strip.quantize(colors=n)
    pal = q.getpalette()
    found = []
    for count, i in q.getcolors():
        rgb = tuple(pal[i * 3: i * 3 + 3])
        share = count / len(px)
        if share >= MIN_SHARE and vivid(rgb, minimum):
            found.append((share * (0.6 + chroma(rgb)), soften(rgb)))
    return [rgb for _, rgb in sorted(found, reverse=True)]


def competes(a, b):
    """Too alike to read as two colours side by side."""
    return dist(a, b) < MIN_DIST or (hue_gap(a, b) < MIN_HUE and abs(hls(a)[1] - hls(b)[1]) < 0.2)


def pokemon_stops(d, sprite):
    """Top to bottom: 2nd type, the Pokémon's colour, 1st type (single types: colour, type).
    The Pokémon's colour is its main one, or the next that doesn't compete with a type colour."""
    types = [type_rgb(t) for t in d["types"]]
    candidates = sprite_colors(sprite) + sprite_colors(sprite, MUTED_CHROMA)
    color = next((c for c in candidates if not any(competes(c, t) for t in types)), None)
    if color is None:
        color = shifted(types[0], 0.18 if hls(types[0])[1] < 0.6 else -0.18)  # no fit: a shade of the type
    return [types[1], color, types[0]] if len(types) >= 2 else [color, types[0]]
