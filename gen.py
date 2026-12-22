import functools
import glob
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from io import BytesIO

import requests
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

# ---------- CONFIG ----------
# Layout is designed on an 850 x 755 grid and rendered S times larger.
S = 2
W, H = 850 * S, 755 * S

LANG = "en"  # Pokédex entry language: en, es, fr, de, it, ko, ...
OUTPUT_DIR = "cards"

# Every run also makes a phone wallpaper of each card: the same card centred on a
# tall canvas of this aspect ratio (width, height), background extended to fill it.
WALLPAPERS = True
WALLPAPER_DIR = "wallpapers"
WALLPAPER_RATIO = (9, 16)
# Wallpapers show the Pokémon's whole evolution line as pixel sprites under the card.
WALLPAPER_EVOLUTIONS = False
EVO_PIXEL = 2  # pixel-art scale of the evolution sprites
# Wallpapers show the Pokémon's own pixel sprite (shiny on shiny wallpapers):
# "footer" = bottom right of the card's footer, opposite the genus;
# "below" = centred a third of the way into the space under the card; None = off.
WALLPAPER_SPRITE = None
WALLPAPER_SPRITE_SCALE = 4  # screen px per sprite px (at full 1700 px width), for "below"
# "footer": an ink silhouette, about FOOTER_SPRITE_HEIGHT grid units tall (whole-pixel
# scaling, so it varies a little), standing on the genus text's baseline.
FOOTER_SPRITE_HEIGHT = 32
WALLPAPER_WIDTH = 1290  # px; the widest phone screens (iPhone Pro Max) are 1290

# Every run also makes a desktop tile of each card, for macOS "Tile" wallpaper mode:
# a flat background (so repeats join without seams), cropped tight around the
# content, sized so a whole number of rows fills the screen height exactly.
# macOS tiles up from the bottom edge, so with whole rows the top row starts at the header.
TILES = True
TILE_DIR = "tiles"
TILE_SCREEN_HEIGHT = 2338  # px: the screen's height (1169 pt "looks like" x 2 on Retina)
TILE_ROWS = 3              # rows of tiles from top to bottom
TILE_LIGHTEN = 0.28  # for "flat": 0 = pure type colour, 1 = white
# Tile background: "mirror" = the card's gradient there and back, starting and ending
# on the main type's colour (top and bottom match, so repeats join seamlessly), "gradient" = the card's gradient (visible seams), "flat".
TILE_BACKGROUND = "mirror"
TILE_GRADIENT_STRENGTH = 0.45  # "mirror": 1 = full card colours, 0 = flat main type colour

# Files are saved as JPEG at the best quality that keeps each one under MAX_BYTES
# (grain makes PNGs 5-10 MB). Quality steps down from JPEG_QUALITY to JPEG_MIN_QUALITY;
# if that still isn't enough, the image is scaled down a little.
MAX_BYTES = 1_000_000
JPEG_QUALITY = 92
JPEG_MIN_QUALITY = 75
EXT = ".jpg"

# Sprite style (override with --style on the command line):
#   "artwork" - official artwork, printed-halftone treatment
#   "home"    - Pokémon HOME 3D-style render
#   "pixel"   - modern in-game pixel sprite (every Pokémon)
#   "gen1"    - original Red/Blue Game Boy sprite (#1-151, else falls back to "pixel").
#               Red/Blue had no shinies, so its shiny card uses the modern pixel shiny.
SPRITE_STYLE = "artwork"

# Other image sets PokéAPI has, usable as --style. Coverage of #1-493 (normal/shiny):
SPRITE_SOURCES = {
    "home": "other/home",  # 3D renders; all, with shinies
    "artwork-1996": "other/official-artwork/versions/generation-i/red-and-blue",  # 1-151, no shinies
    "artwork-1996-green": "other/official-artwork/versions/generation-i/red-and-green",  # 1-151, no shinies
    "bdsp": "versions/generation-viii/brilliant-diamond-shining-pearl",  # all, with shinies
    "x-y": "versions/generation-vi/x-y",  # all, with shinies, small (~125 px)
    "oras": "versions/generation-vi/omega-ruby-alpha-sapphire",  # all, with shinies, small
    "usum": "versions/generation-vii/ultra-sun-ultra-moon",  # all, with shinies, small
    "lets-go": "versions/generation-vii/lets-go-pikachu-lets-go-eevee",  # 1-151
    "sword-shield": "versions/generation-viii/sword-shield",  # partial
    "scarlet-violet": "versions/generation-ix/scarlet-violet",  # partial
    "legends-arceus": "versions/generation-viii/legends-arceus",  # partial
}
# Where a set lacks an image, the official artwork is used instead.

# For "artwork" and "home": add a printed look (muted colours, fine dot screen).
PRINT_EFFECT = False

# How "artwork"/"home" images are treated on the card:
#   "clean"     - as is, with the white sticker border
#   "shadow"    - clean, plus a soft drop shadow lifting it off the panel
#   "ink"       - a dark ink outline inside the white border, like a printed sticker
#   "riso"      - risograph-style duotone in the Pokémon's type colours
#   "poster"    - colours reduced to a few flat tones (cel-shaded look)
#   "softprint" - the printed dot-screen look at half strength
# Combine treatments with "+", e.g. "shadow+softprint".
ART_TREATMENT = "softprint+shadow"

# Artwork images all fill their canvas, so on their own Caterpie would be drawn as
# big as Charizard. Instead the art is sized by the Pokémon's Pokédex height, on a
# log scale: at or above SIZE_FULL_AT metres it fills the space; at or below
# SIZE_SMALL_AT metres it gets SIZE_MIN of that. Set SIZE_BY_HEIGHT = False to
# make every Pokémon fill the space.
SIZE_BY_HEIGHT = True

# White sticker outline around artwork: width in grid units (0 = none) and opacity (0-1).
OUTLINE_WIDTH = 0
OUTLINE_OPACITY = 1.0
SIZE_SMALL_AT = 0.1   # at or below this height (m): smallest size
SIZE_FULL_AT = 14.0   # at or above this height (m): fills the panel
SIZE_MIN = 0.08       # smallest size, as a share of the full size
SIZE_CURVE = 1.6      # >1 keeps small and mid-size Pokémon smaller for longer
SIZE_MAX = 1.25       # largest size: >1 lets giants outgrow the panel and overlap the card

# Pixel sprites are tiny (about 25-90 px across), so they're enlarged by a whole
# number. Most use PIXEL_SCALE, keeping pixels the same size and small Pokémon
# looking small, as in the games. Two limits adjust that:
#   - the very smallest (Cleffa, Togepi, ...) are enlarged further until their
#     longest side reaches PIXEL_MIN_SIZE (in grid units), so they never look lost;
#   - large ones are scaled down only as far as needed to fit.
PIXEL_SCALE = 14
PIXEL_MIN_SIZE = 280

INK = (33, 33, 33)  # ng-pokedex --text-color
PANEL = (244, 243, 239)
PANEL_DOT = (178, 178, 174)

# What sits behind the sprite:
#   "dots"   - off-white dotted panel with a dark outline
#   "glass"  - frosted-glass panel, as in the ng-pokedex detail card
#   "circle" - frosted-glass circle, as behind the ng-pokedex artwork
#   "none"   - nothing: the sprite sits on the gradient with a soft shadow
#   "glassdots"      - the dotted panel, frosted: see-through, with a dark outline
#   "glassdots-edge" - the same, with a soft white glass edge instead of the outline
# Background gradient: "horizontal" (left to right) or "vertical" (top to bottom).
# Stops: second type, sprite colour, first type.
GRADIENT_DIRECTION = "vertical"

BACKDROP = "glassdots"
GLASS_FILL = 115  # opacity (0-255) of the frosted panel's white
GLASS_DOTS = 40   # opacity (0-255) of its dots

# Same palette as ng-pokedex.
TYPE_COLORS = {
    "normal": "#A8A77A", "fire": "#EE8130", "water": "#6390F0", "electric": "#F7D02C",
    "grass": "#7AC74C", "ice": "#96D9D6", "fighting": "#C22E28", "poison": "#A33EA1",
    "ground": "#E2BF65", "flying": "#A890F0", "psychic": "#F95587", "bug": "#A6B91A",
    "rock": "#B6A136", "ghost": "#735797", "dragon": "#6F35FC", "dark": "#705848",
    "steel": "#B7B7CE", "fairy": "#D685AD",
}

FONT_TEXT = "fonts/Outfit.ttf"  # variable: weight
FONT_MONO = "fonts/ShareTechMono-Regular.ttf"
FONT_JP = "fonts/DelaGothicOne-Regular.ttf"

# Characters a font lacks (e.g. ♀/♂ in Outfit) are drawn with this one instead.
FONT_FALLBACK = FONT_JP

API = "https://pokeapi.co/api/v2"
TIMEOUT = 15
RETRIES = 3

# National Dex ranges, for --gen.
GENERATIONS = {
    1: (1, 151), 2: (152, 251), 3: (252, 386), 4: (387, 493), 5: (494, 649),
    6: (650, 721), 7: (722, 809), 8: (810, 905), 9: (906, 1025),
}

# Run from anywhere: font paths are relative to this file.
os.chdir(os.path.dirname(os.path.abspath(__file__)))


def u(v):
    """Grid units -> pixels."""
    return int(round(v * S))


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


# ---------- HELPERS ----------
def get_font(path, size, weight=None):
    try:
        font = ImageFont.truetype(path, size)
    except OSError:
        print(f"⚠️  Font not found: {path} — using Pillow's default", file=sys.stderr)
        return ImageFont.load_default(size)
    if weight is not None:
        try:
            axes = font.get_variation_axes()
            font.set_variation_by_axes(
                [weight if a["name"] == b"Weight" else a["default"] for a in axes]
            )
        except OSError:
            pass  # not a variable font
    return font


def http_get(url):
    """GET with a few retries for flaky connections and server errors."""
    for attempt in range(RETRIES):
        try:
            response = requests.get(url, timeout=TIMEOUT)
            if response.status_code < 500:
                response.raise_for_status()
                return response
            response.raise_for_status()
        except requests.HTTPError as e:
            if e.response is not None and e.response.status_code < 500:
                raise  # 404 etc.: retrying won't help
            if attempt == RETRIES - 1:
                raise
        except requests.RequestException:
            if attempt == RETRIES - 1:
                raise
        time.sleep(2 ** attempt)


def get_json(url):
    return http_get(url).json()


def fetch_image(url):
    return Image.open(BytesIO(http_get(url).content)).convert("RGBA")


def clean_text(text):
    text = " ".join(text.split())  # collapse \n, \f and repeated spaces
    return text.replace("POKéMON", "Pokémon")


def pick(entries, key, langs):
    for lang in langs:
        for e in entries:
            if e["language"]["name"] == lang:
                return e[key]
    return ""


def get_pokemon_data(pokemon_id):
    pokemon = get_json(f"{API}/pokemon/{pokemon_id}")
    # Alternate forms (ids > 10000) don't share their id with the species.
    species = get_json(pokemon["species"]["url"])

    def entries_in(lang):
        return [
            clean_text(e["flavor_text"])
            for e in species["flavor_text_entries"]
            if e["language"]["name"] == lang
        ]

    entries = entries_in(LANG) or entries_in("en")
    entries = list(dict.fromkeys(reversed(entries)))  # newest first, no repeats

    return {
        "name": pick(species["names"], "name", ["en"]).upper() or pokemon["name"].upper(),
        # Filenames use the species name, so default forms read "deoxys", not "deoxys-normal".
        "slug": species["name"],  # plain ASCII, e.g. "nidoran-f"
        "name_jp": pick(species["names"], "name", ["ja-hrkt", "ja"]),
        "genus": pick(species["genera"], "genus", [LANG, "en"]),
        "entries": entries,
        "types": [t["type"]["name"] for t in sorted(pokemon["types"], key=lambda t: t["slot"])],
        "sprites": pokemon["sprites"],
        "number": species["id"],
        "height_m": pokemon["height"] / 10,  # API gives decimetres
        "species": species["name"],
        "evolution_chain": (species.get("evolution_chain") or {}).get("url"),
    }


# ---------- DRAWING PRIMITIVES ----------
_glyph_cache = {}


def has_glyph(font, char):
    """True if the font really draws char (rather than its empty-box placeholder)."""
    key = (getattr(font, "path", None), char)
    if key not in _glyph_cache:
        probe = ImageFont.truetype(font.path, 40) if hasattr(font, "path") else font
        missing = "\ue000"  # private-use character: no font draws it
        _glyph_cache[key] = char.isspace() or (
            probe.getbbox(char), bytes(probe.getmask(char))
        ) != (probe.getbbox(missing), bytes(probe.getmask(missing)))
    return _glyph_cache[key]


def font_for(font, char):
    """The font to draw char with: font itself, or the fallback at the same size."""
    if has_glyph(font, char):
        return font
    return get_font(FONT_FALLBACK, int(font.size))


def text_runs(text, font):
    """Split text into (piece, font) runs so missing characters use the fallback font."""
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
    """Draw mixed-font text centred on center (x, y)."""
    x = center[0] - runs_width(draw, runs) / 2
    for t, f in runs:
        draw.text((x, center[1]), t, font=f, fill=fill, anchor="lm")
        x += draw.textlength(t, font=f)


def tracked_width(draw, text, font, tracking):
    return sum(draw.textlength(c, font=font_for(font, c)) for c in text) + tracking * (
        len(text) - 1
    )


def draw_tracked(draw, center_x, top, text, font, tracking, fill, **kw):
    """Letter-spaced text, horizontally centred."""
    x = center_x - tracked_width(draw, text, font, tracking) / 2
    ascent = font.getmetrics()[0]
    for c in text:
        f = font_for(font, c)
        # Align fallback glyphs on the same baseline.
        draw.text((x, top + ascent - f.getmetrics()[0]), c, font=f, fill=fill, **kw)
        x += draw.textlength(c, font=f) + tracking


def dot_pattern(size, step, radius, dot, bg):
    """A tiled halftone screen."""
    tile = Image.new("RGB", (step, step), bg)
    ImageDraw.Draw(tile).ellipse(
        (step / 2 - radius, step / 2 - radius, step / 2 + radius, step / 2 + radius), fill=dot
    )
    pattern = Image.new("RGB", size, bg)
    for y in range(0, size[1], step):
        for x in range(0, size[0], step):
            pattern.paste(tile, (x, y))
    return pattern


def dominant_color(sprite):
    """Most common colour of the sprite, ignoring outlines and highlights (like colorthief)."""
    small = sprite.copy()
    small.thumbnail((96, 96))
    pixels = [
        p[:3]
        for p in small.get_flattened_data()
        if p[3] > 200 and not all(c > 235 for c in p[:3]) and not all(c < 40 for c in p[:3])
    ]
    if not pixels:
        return (200, 200, 200)
    strip = Image.new("RGB", (len(pixels), 1))
    strip.putdata(pixels)
    quant = strip.quantize(colors=6)
    palette = quant.getpalette()
    count, index = max(quant.getcolors())
    return tuple(palette[index * 3 : index * 3 + 3])


def size_factor(height_m):
    """Share of the full art size for a Pokémon of this height (see SIZE_BY_HEIGHT)."""
    import math

    if height_m <= 0:
        return 1
    t = (math.log(height_m) - math.log(SIZE_SMALL_AT)) / (
        math.log(SIZE_FULL_AT) - math.log(SIZE_SMALL_AT)
    )
    t = min(max(t, 0), 1) ** SIZE_CURVE
    return SIZE_MIN + (SIZE_MAX - SIZE_MIN) * t


def soften(rgb, min_light=0.42, max_light=0.82):
    """Keep a gradient colour out of the extremes, so very dark sprites (shiny
    Charizard) don't put a black band across the card behind dark text."""
    import colorsys

    h, l, s = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    l = min(max(l, min_light), max_light)
    return tuple(round(c * 255) for c in colorsys.hls_to_rgb(h, l, s))


def linear_gradient(size, stops, direction="horizontal"):
    """Evenly spaced colour stops: left to right ("horizontal") or top to bottom."""
    w, h = size
    n = w if direction == "horizontal" else h
    strip = Image.new("RGB", (n, 1))
    segments = len(stops) - 1
    for x in range(n):
        t = x / (n - 1) * segments
        i = min(int(t), segments - 1)
        f = t - i
        a, b = stops[i], stops[i + 1]
        strip.putpixel((x, 0), tuple(int(a[k] + (b[k] - a[k]) * f) for k in range(3)))
    if direction != "horizontal":
        strip = strip.transpose(Image.Transpose.ROTATE_270)  # left->right becomes top->bottom
    return strip.resize((w, h))


def treatments():
    return set(ART_TREATMENT.split("+"))


def treat_art(rgb, alpha, treatment, type_rgbs):
    """Apply an ART_TREATMENT colour look to the scaled artwork."""
    if treatment == "softprint":
        screen = dot_pattern(rgb.size, u(3), u(0.75), (214, 214, 210), (255, 255, 255))
        return Image.blend(rgb, ImageChops.multiply(ImageEnhance.Color(rgb).enhance(0.92), screen), 0.5)
    if treatment == "poster":
        smooth = rgb.filter(ImageFilter.SMOOTH_MORE)
        flat = smooth.quantize(colors=10, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        return flat.convert("RGB")
    if treatment == "riso":
        main = type_rgbs[0]
        dark = tuple(int(c * 0.28) for c in (type_rgbs[1] if len(type_rgbs) > 1 else main))
        gray = ImageOps.autocontrast(rgb.convert("L"), cutoff=1)
        duo = ImageOps.colorize(gray, black=dark, mid=main, white=(250, 247, 238))
        screen = dot_pattern(rgb.size, u(3), u(0.7), (205, 200, 190), (255, 255, 255))
        return ImageChops.multiply(duo, screen)
    return rgb


def print_sprite(sprite, max_w, max_h, type_rgbs=((128, 128, 128),)):
    """Scale the artwork, apply ART_TREATMENT and add a white sticker border."""
    sprite = sprite.crop(sprite.getbbox())
    scale = min(max_w / sprite.width, max_h / sprite.height)
    sprite = sprite.resize(
        (int(sprite.width * scale), int(sprite.height * scale)), Image.LANCZOS
    )

    rgb = sprite.convert("RGB")
    for t in treatments():
        rgb = treat_art(rgb, sprite.getchannel("A"), t, type_rgbs)
    if PRINT_EFFECT:  # printed look: slightly muted colours and a fine dot screen
        rgb = ImageEnhance.Color(rgb).enhance(0.9)
        screen = dot_pattern(rgb.size, u(3), u(0.75), (214, 214, 210), (255, 255, 255))
        rgb = ImageChops.multiply(rgb, screen)
    alpha = sprite.getchannel("A")

    border = max(1, u(OUTLINE_WIDTH))
    pad = border + 2
    solid = Image.new("L", (alpha.width + 2 * pad, alpha.height + 2 * pad), 0)
    solid.paste(alpha.point(lambda a: 255 if a > 60 else 0), (pad, pad))
    outline = solid.filter(ImageFilter.MaxFilter(2 * border + 1)).filter(
        ImageFilter.GaussianBlur(0.6 * S)
    )
    if OUTLINE_WIDTH <= 0:
        outline = Image.new("L", outline.size, 0)
    else:
        outline = outline.point(lambda a: int(a * OUTLINE_OPACITY))

    out = Image.new("RGBA", outline.size, (255, 255, 255, 0))
    out.putalpha(outline)
    if "ink" in treatments():
        ink_w = u(2)
        ring = solid.filter(ImageFilter.MaxFilter(2 * ink_w + 1)).filter(ImageFilter.GaussianBlur(0.5 * S))
        ink = Image.new("RGBA", outline.size, INK + (0,))
        ink.putalpha(ring)
        out = Image.alpha_composite(out, ink)
    art = Image.new("RGBA", outline.size, (0, 0, 0, 0))
    art.paste(rgb, (pad, pad), alpha)
    return Image.alpha_composite(out, art)


def pixel_sprite(sprite, max_w, max_h):
    """Scale pixel art by a whole number with no smoothing, plus a stepped white border."""
    sprite = sprite.crop(sprite.getbbox())
    longest = max(sprite.width, sprite.height)
    scale = max(PIXEL_SCALE, -(-u(PIXEL_MIN_SIZE) // longest))  # ceil division
    scale = max(1, min(scale, max_w // sprite.width, max_h // sprite.height))
    sprite = sprite.resize((sprite.width * scale, sprite.height * scale), Image.NEAREST)

    border = u(5)
    pad = border + 2
    solid = Image.new("L", (sprite.width + 2 * pad, sprite.height + 2 * pad), 0)
    solid.paste(sprite.getchannel("A").point(lambda a: 255 if a > 127 else 0), (pad, pad))
    outline = solid.filter(ImageFilter.MaxFilter(2 * border + 1))  # square = pixel-stepped

    out = Image.new("RGBA", outline.size, (255, 255, 255, 0))
    out.putalpha(outline)
    out.alpha_composite(sprite, (pad, pad))
    return out


def choose_sprite(sprites, style, shiny):
    """Return (url, is_pixel_art) for the requested style and variant."""
    key = "front_shiny" if shiny else "front_default"
    artwork = sprites["other"]["official-artwork"][key]
    pixel = sprites[key]
    if style == "gen1" and not shiny:
        gen1 = sprites["versions"]["generation-i"]["red-blue"]["front_transparent"]
        if gen1:
            return gen1, True
    if style in ("gen1", "pixel") and pixel:
        return pixel, True
    if style in SPRITE_SOURCES:
        url = sprite_url(sprites, style, shiny)
        if url:
            return url, False
    if shiny and not artwork:
        return None, False  # no shiny artwork: skip it rather than mix in another style
    return artwork or pixel, not artwork  # set lacks this Pokémon/variant


def sprite_url(sprites, style, shiny):
    """The image for a SPRITE_SOURCES set, or None if that set doesn't have it."""
    node = sprites
    for part in SPRITE_SOURCES[style].split("/"):
        node = (node or {}).get(part)
    return (node or {}).get("front_shiny" if shiny else "front_default")


def shadow_layer(size, draw_fn, offset, blur, opacity):
    """Soft drop shadow (CSS text-shadow) for whatever draw_fn draws."""
    mask = Image.new("L", size, 0)
    draw_fn(ImageDraw.Draw(mask), 255)
    mask = mask.filter(ImageFilter.GaussianBlur(blur)).point(lambda a: int(a * opacity))
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    layer.paste((0, 0, 0, 255), (0, offset), mask)
    return layer


def draw_star(draw, cx, cy, r, fill):
    """Four-point sparkle, like the ng-pokedex shiny button."""
    k = r * 0.28
    draw.polygon(
        [(cx, cy - r), (cx + k, cy - k), (cx + r, cy), (cx + k, cy + k),
         (cx, cy + r), (cx - k, cy + k), (cx - r, cy), (cx - k, cy - k)],
        fill=fill,
    )


def soft_shadow(size, shape_fn, offset, blur, opacity):
    """Blurred black shadow of whatever shape_fn draws on an L mask."""
    mask = Image.new("L", size, 0)
    shape_fn(ImageDraw.Draw(mask))
    mask = mask.filter(ImageFilter.GaussianBlur(blur)).point(lambda a: int(a * opacity))
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    layer.paste((0, 0, 0, 255), (0, offset), mask)
    return layer


def draw_backdrop(img, panel, style):
    if style == "dots":
        pw, ph = panel[2] - panel[0], panel[3] - panel[1]
        dots = dot_pattern((pw, ph), u(3.2), u(0.55), PANEL_DOT, PANEL)
        mask = Image.new("L", (pw, ph), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, pw - 1, ph - 1), radius=u(5), fill=255)
        img.paste(dots, panel[:2], mask)
        ImageDraw.Draw(img).rounded_rectangle(panel, radius=u(5), outline=INK, width=u(1.5))
        return img

    if style in ("glass", "circle"):
        if style == "glass":
            def shape(dr, **kw):
                dr.rounded_rectangle(panel, radius=u(22), **kw)
        else:
            c = ((panel[0] + panel[2]) / 2, u(470))
            r = u(215)
            def shape(dr, **kw):
                dr.ellipse((c[0] - r, c[1] - r, c[0] + r, c[1] + r), **kw)
        # ng-pokedex: box-shadow 0 8px 32px rgba(0,0,0,.1), rgba(255,255,255,.25) fill,
        # 1px rgba(255,255,255,.4) border.
        img.alpha_composite(soft_shadow(img.size, lambda dr: shape(dr, fill=255), u(8), u(16), 0.18))
        glass = Image.new("RGBA", img.size, (0, 0, 0, 0))
        shape(ImageDraw.Draw(glass), fill=(255, 255, 255, 64), outline=(255, 255, 255, 115), width=u(1.5))
        img.alpha_composite(glass)
        return img

    if style in ("glassdots", "glassdots-edge"):
        # The dotted panel, but frosted: a translucent white fill so the gradient shows
        # through, translucent dots on top, and a soft shadow underneath.
        pw, ph = panel[2] - panel[0], panel[3] - panel[1]
        radius = u(10)

        def shape(dr, **kw):
            dr.rounded_rectangle(panel, radius=radius, **kw)

        img.alpha_composite(soft_shadow(img.size, lambda dr: shape(dr, fill=255), u(8), u(16), 0.15))
        mask = Image.new("L", (pw, ph), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, pw - 1, ph - 1), radius=radius, fill=255)

        step, r = u(3.2), u(0.6)
        tile = Image.new("RGBA", (step, step), (255, 255, 255, GLASS_FILL))
        ImageDraw.Draw(tile).ellipse(
            (step / 2 - r, step / 2 - r, step / 2 + r, step / 2 + r), fill=INK + (GLASS_DOTS,)
        )
        layer = Image.new("RGBA", (pw, ph))
        for y in range(0, ph, step):
            for x in range(0, pw, step):
                layer.paste(tile, (x, y))
        clear = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        layer = Image.composite(layer, clear, mask)
        img.alpha_composite(layer, panel[:2])

        edge = Image.new("RGBA", img.size, (0, 0, 0, 0))
        if style == "glassdots":
            shape(ImageDraw.Draw(edge), outline=INK + (200,), width=u(1.5))
        else:
            shape(ImageDraw.Draw(edge), outline=(255, 255, 255, 150), width=u(1.5))
        img.alpha_composite(edge)
        return img

    return img  # "none"


def add_grain(img, amount=0.07):
    noise = Image.effect_noise(img.size, 60).convert("RGB")
    return Image.blend(img, ImageChops.overlay(img, noise), amount * 4)


# ---------- CARD ----------
def background_stops(d, sprite):
    """Gradient colours (ng-pokedex: sprite colour + type colours), top/left first."""
    type_rgbs = [hex_rgb(TYPE_COLORS.get(t, "#cccccc")) for t in d["types"]]
    main = soften(dominant_color(sprite))
    if len(type_rgbs) >= 2:
        return [type_rgbs[1], main, type_rgbs[0]]
    return [main] + type_rgbs


def render_card(d, sprite, is_pixel, shiny):
    """The W x H card."""
    bg = linear_gradient((W, H), background_stops(d, sprite), GRADIENT_DIRECTION)
    return add_grain(render_layout(d, sprite, is_pixel, shiny, bg).convert("RGB"))


def render_wallpaper(d, sprite, is_pixel, shiny):
    """The card on a tall WALLPAPER_RATIO canvas, its gradient running the full height,
    with the evolution line underneath; card and evolutions centred together."""
    rw, rh = WALLPAPER_RATIO
    tall_h = round(W * rh / rw)
    bg = linear_gradient((W, tall_h), background_stops(d, sprite), GRADIENT_DIRECTION).convert("RGBA")

    stages = evolution_stages(d) if WALLPAPER_EVOLUTIONS else []
    evo_gap, evo_h = -u(14), u(270)  # tucked just under the card's footer
    block_h = H + (evo_gap + evo_h if stages else 0)
    top = (tall_h - block_h) // 2

    # Render the card on exactly the strip of background it covers, so it blends in.
    card = render_layout(d, sprite, is_pixel, shiny, bg.crop((0, top, W, top + H)))
    bg.paste(card, (0, top))
    if stages:
        draw_evolutions(bg, stages, d["species"], shiny, (u(97), top + H + evo_gap, u(750), top + H + evo_gap + evo_h))
    if WALLPAPER_SPRITE:
        draw_pixel_buddy(bg, d, shiny, top, tall_h, WALLPAPER_SPRITE)
    return add_grain(bg.convert("RGB"))


def draw_pixel_buddy(img, d, shiny, card_top, tall_h, where):
    """The Pokémon's own game sprite, crisp and unfiltered, standing on a small flat shadow."""
    url = d["sprites"].get("front_shiny" if shiny else "front_default") or d["sprites"].get("front_default")
    if not url:
        return
    im = fetch_image(url).convert("RGBA")
    if im.getbbox():
        im = im.crop(im.getbbox())
    if where == "footer":
        # Ink silhouette, roughly the same height for every Pokémon, on the genus baseline,
        # right-aligned with the card's content edge.
        # Single-colour ink that keeps the sprite's shading: dark outlines solid, light
        # fills faint (like a one-colour print), so the shape stays readable.
        lum = ImageOps.grayscale(im.convert("RGB"))
        solid = im.getchannel("A").point(lambda a: 255 if a > 96 else 0)
        alpha = ImageChops.multiply(lum.point(lambda v: int(255 - v * 0.72)), solid)
        ink = Image.new("RGBA", im.size, INK + (255,))
        ink.putalpha(alpha)
        target = u(FOOTER_SPRITE_HEIGHT)
        big = ink.resize((max(1, round(im.width * target / im.height)), target), Image.NEAREST)
        foot = get_font(FONT_MONO, u(15))
        baseline = ImageDraw.Draw(img).textbbox((0, card_top + u(712)), "E", font=foot, anchor="lm")[3]
        img.alpha_composite(big, (int(u(750) - big.width), int(baseline - big.height)))
        return
    else:
        scale = WALLPAPER_SPRITE_SCALE
        cx, feet = W // 2, card_top + H + (tall_h - card_top - H) // 3
    big = im.resize((im.width * scale, im.height * scale), Image.NEAREST)
    # Flat ellipse shadow under the feet.
    sw, sh = big.width * 0.7, max(u(4), big.width * 0.09)
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse((cx - sw / 2, feet - sh / 2, cx + sw / 2, feet + sh / 2), fill=INK + (45,))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(u(1.5))))
    img.alpha_composite(big, (int(cx - big.width / 2), int(feet - big.height + scale * 2)))


# ---------- EVOLUTION LINE (wallpapers) ----------
@functools.lru_cache(maxsize=None)
def species_entry(species_url):
    """Name and default-form pixel sprites for one species (cached per process)."""
    sp = get_json(species_url)
    default = next(v for v in sp["varieties"] if v["is_default"])["pokemon"]["url"]
    sprites = get_json(default)["sprites"]
    return {
        "species": sp["name"],
        "name": pick(sp["names"], "name", ["en"]).upper() or sp["name"].upper(),
        "normal": sprites.get("front_default"),
        "shiny": sprites.get("front_shiny"),
    }


@functools.lru_cache(maxsize=None)
def chain_stages(chain_url):
    """[[stage 1 species], [stage 2 species, ...], ...] from an evolution chain."""
    stages = []

    def walk(node, depth):
        if len(stages) <= depth:
            stages.append([])
        stages[depth].append(node["species"]["url"])
        for nxt in node["evolves_to"]:
            walk(nxt, depth + 1)

    walk(get_json(chain_url)["chain"], 0)
    return tuple(tuple(stage) for stage in stages)


def evolution_stages(d):
    if not d.get("evolution_chain"):
        return []
    return [[species_entry(url) for url in stage] for stage in chain_stages(d["evolution_chain"])]


@functools.lru_cache(maxsize=None)
def fetch_cached(url):
    return fetch_image(url)


def draw_evolutions(img, stages, current, shiny, box):
    """Stages as columns joined by chevrons; branches stack in a grid within their column."""
    left, top, right, bottom = box
    draw = ImageDraw.Draw(img)
    label_font = get_font(FONT_MONO, u(11))
    single = len(stages) == 1 and len(stages[0]) == 1
    label = "DOES NOT EVOLVE" if single else "EVOLUTION"
    draw_tracked(draw, (left + right) / 2, top, label, label_font, label_font.size * 0.25, INK)
    top += u(22)

    # Grid shape of each stage: up to 3 rows, then more columns.
    shapes = []
    for stage in stages:
        rows = min(len(stage), 3)
        shapes.append((rows, math.ceil(len(stage) / rows)))
    arrow_w = u(22)
    total_cols = sum(c for _, c in shapes)
    max_rows = max(r for r, _ in shapes)
    caption_h = u(16)
    slot_h = min((bottom - top) / max_rows, u(110))
    bottom = top + slot_h * max_rows  # hug the label instead of floating in the box
    # Square-ish slots, so branching lines pack into a tight grid instead of spreading out.
    slot_w = min(u(100), slot_h - caption_h + u(14), (right - left - arrow_w * (len(stages) - 1)) / total_cols)
    tile = min(slot_w, slot_h - caption_h) - u(4)

    # One whole-number pixel scale for every sprite, so stages keep their relative size.
    sprites = {}
    for stage in stages:
        for m in stage:
            url = m["shiny" if shiny else "normal"] or m["normal"]
            if url:
                im = fetch_cached(url)
                sprites[m["species"]] = im.crop(im.getbbox()) if im.getbbox() else im
    longest = max((max(im.size) for im in sprites.values()), default=1)
    # Same size on every wallpaper (EVO_PIXEL screen px per sprite px), smaller only if it won't fit.
    scale = max(1, min(EVO_PIXEL, int(tile // longest)))
    # Sprites sit on a shared baseline; arrows go at the middle of an average sprite.
    avg_h = sum(im.height for im in sprites.values()) / max(1, len(sprites)) * scale

    font = get_font(FONT_MONO, u(8) if total_cols > 4 else u(9))
    width = total_cols * slot_w + arrow_w * (len(stages) - 1)
    x = (left + right) / 2 - width / 2
    for si, (stage, (rows, cols)) in enumerate(zip(stages, shapes)):
        col_h = rows * slot_h
        y0 = top + ((bottom - top) - col_h) / 2
        for i, m in enumerate(stage):
            r, c = i % rows, i // rows
            cx = x + c * slot_w + slot_w / 2
            cy = y0 + r * slot_h + (slot_h - caption_h) / 2
            # No backgrounds: the Pokémon this wallpaper is about is full strength, the rest faded.
            is_current = m["species"] == current
            im = sprites.get(m["species"])
            if im:
                big = im.resize((im.width * scale, im.height * scale), Image.NEAREST)
                if not is_current:
                    big.putalpha(big.getchannel("A").point(lambda a: a * 55 // 100))
                img.alpha_composite(big, (int(cx - big.width / 2), int(cy + tile / 2 - big.height)))
            draw = ImageDraw.Draw(img, "RGBA")
            name = m["name"]
            while draw.textlength(name, font=font) > slot_w - u(2) and len(name) > 3:
                name = name[:-1]
            draw.text((cx, cy + tile / 2 + u(9)), name, font=font,
                      fill=INK + ((255,) if is_current else (140,)), anchor="mm")
        x += cols * slot_w
        if si < len(stages) - 1:
            mid_row = (max_rows - 1) / 2
            ay = top + mid_row * slot_h + (slot_h - caption_h) / 2 + tile / 2 - avg_h / 2
            ax = x + arrow_w / 2
            k = u(4.5)
            draw.line([(ax - k / 2, ay - k), (ax + k / 2, ay), (ax - k / 2, ay + k)], fill=INK + (180,), width=u(1.5), joint="curve")
            x += arrow_w


def render_tile(d, sprite, is_pixel, shiny):
    """The card cropped tight, for repeating as a desktop wallpaper (see TILE_BACKGROUND)."""
    crop = (u(72), u(20), u(775), u(742))
    if TILE_BACKGROUND == "flat":
        # First type's colour, lightened a little so that type's badge still stands out.
        base = hex_rgb(TYPE_COLORS.get(d["types"][0], "#cccccc"))
        bg = Image.new("RGB", (W, H), tuple(round(c + (255 - c) * TILE_LIGHTEN) for c in base))
    else:
        stops = background_stops(d, sprite)
        if TILE_BACKGROUND == "mirror":
            # Start and end on the main (first) type's colour: main type -> ... -> back.
            first = hex_rgb(TYPE_COLORS.get(d["types"][0], "#cccccc"))
            if stops[-1] == first:
                stops = stops[::-1]
            elif stops[0] != first:
                stops = [first] + stops
            # Subtler: pull the other colours toward the main type's (TILE_GRADIENT_STRENGTH).
            stops = [tuple(round(f + (c - f) * TILE_GRADIENT_STRENGTH) for f, c in zip(first, st))
                     for st in stops]
            stops = stops + stops[-2::-1]  # there and back: first row == last row
        # The gradient spans exactly the cropped area, so its ends meet the next tile.
        bg = Image.new("RGB", (W, H))
        bg.paste(linear_gradient((W, crop[3] - crop[1]), stops, "vertical"), (0, crop[1]))
    img = render_layout(d, sprite, is_pixel, shiny, bg, jp_edge=u(84))
    img = img.crop(crop)
    tile_h = round(TILE_SCREEN_HEIGHT / TILE_ROWS)
    img = img.resize((round(img.width * tile_h / img.height), tile_h), Image.LANCZOS)
    return add_grain(img.convert("RGB"))


def render_layout(d, sprite, is_pixel, shiny, background, jp_edge=None):
    """Draw the card's contents over background (a W x H image)."""
    cx = W // 2
    left, right = u(97), u(750)
    content_w = right - left

    type_rgbs = [hex_rgb(TYPE_COLORS.get(t, "#cccccc")) for t in d["types"]]
    img = background.convert("RGBA")
    draw = ImageDraw.Draw(img)

    # ---------- English name (with the Japanese name huge and faint behind it) ----------
    name_font = get_font(FONT_TEXT, u(66), weight=900)
    tracking = name_font.size * 0.2
    while tracked_width(draw, d["name"], name_font, tracking) > content_w + u(60):
        name_font = get_font(FONT_TEXT, name_font.size - u(2), weight=900)
        tracking = name_font.size * 0.2
    name_top = u(78)
    _, cap_t, _, cap_b = draw.textbbox((0, name_top), "B", font=name_font)
    name_mid = (cap_t + cap_b) / 2

    if d["name_jp"]:
        # As large as possible while staying fully inside the card.
        edge = jp_edge or u(30)
        size = u(260)
        while True:
            jp_font = get_font(FONT_JP, size)
            l, t, r, b = draw.textbbox((cx, name_mid), d["name_jp"], font=jp_font, anchor="mm")
            if (l >= edge and r <= W - edge and t >= u(12)) or size <= u(40):
                break
            size -= u(4)
        jp_layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(jp_layer).text(
            (cx, name_mid), d["name_jp"], font=jp_font, fill=INK + (71,), anchor="mm"
        )  # opacity ~0.28
        img.alpha_composite(jp_layer)

    def name_drawer(dr, fill):
        draw_tracked(dr, cx, name_top, d["name"], name_font, tracking, fill)

    img.alpha_composite(shadow_layer(img.size, name_drawer, u(4), u(10), 0.3))
    draw = ImageDraw.Draw(img)
    name_drawer(draw, INK)

    # ---------- "NO. 0001" ----------
    mono = get_font(FONT_MONO, u(19))
    draw_tracked(draw, cx, u(40), f"NO. {d['number']:04}", mono, mono.size * 0.25, INK)

    # ---------- Entry: "/ text /" on one line ----------
    def entry_width(line, font):
        return runs_width(draw, text_runs(line, font))

    entry_line, entry_font = "", get_font(FONT_TEXT, u(14), weight=500)
    for entry in d["entries"] + [min(d["entries"], key=len, default="")]:
        font = get_font(FONT_TEXT, u(14), weight=500)
        line = f"/ {entry} /" if entry else ""
        while entry_width(line, font) > content_w and font.size > u(10.5):
            font = get_font(FONT_TEXT, font.size - 1, weight=500)
        entry_line, entry_font = line, font
        if entry_width(line, font) <= content_w:
            break
    while entry_width(entry_line, entry_font) > content_w and entry_font.size > 8:
        entry_font = get_font(FONT_TEXT, entry_font.size - 1, weight=500)
    draw_runs_centered(draw, (cx, u(186)), text_runs(entry_line, entry_font), INK)

    # ---------- Rule ----------
    rule_y = u(206)
    draw.line((left, rule_y, right, rule_y), fill=INK, width=u(1.5))

    # ---------- Type badges (ng-pokedex .type-badge) ----------
    badge_font = get_font(FONT_MONO, u(16))
    badge_h, gap, min_w = u(32), u(12), u(104)
    widths = [
        max(min_w, int(draw.textlength(t.upper(), font=badge_font)) + u(28)) for t in d["types"]
    ]
    x = cx - (sum(widths) + gap * (len(widths) - 1)) / 2
    y = rule_y + u(18)
    badges = Image.new("RGBA", img.size, (0, 0, 0, 0))
    bd = ImageDraw.Draw(badges)
    for t, bw, color in zip(d["types"], widths, type_rgbs):
        box = (x, y, x + bw, y + badge_h)
        bd.rounded_rectangle(box, radius=u(4), fill=color + (255,), outline=(0, 0, 0, 51), width=u(1))
        bd.line((x + u(4), y + u(1.5), x + bw - u(4), y + u(1.5)), fill=(255, 255, 255, 77), width=u(1))
        bd.line((x + u(4), y + badge_h - u(1.5), x + bw - u(4), y + badge_h - u(1.5)), fill=(0, 0, 0, 51), width=u(1))
        label = t.upper()
        tx, ty = x + bw / 2, y + badge_h / 2
        bd.text((tx, ty + u(1)), label, font=badge_font, fill=(0, 0, 0, 77), anchor="mm")
        bd.text((tx, ty), label, font=badge_font, fill="white", anchor="mm",
                stroke_width=1, stroke_fill="white")  # weight 800 in CSS
        x += bw + gap
    img.alpha_composite(badges)

    # ---------- Backdrop behind the sprite ----------
    img = draw_backdrop(img, (left, u(290), right, u(650)), BACKDROP)
    draw = ImageDraw.Draw(img)

    # ---------- Sprite, overflowing the panel ----------
    if is_pixel:
        art = pixel_sprite(sprite, u(560), u(420))
    else:
        f = size_factor(d["height_m"]) if SIZE_BY_HEIGHT else 1
        art = print_sprite(sprite, int(u(560) * f), int(u(420) * f), type_rgbs)
    art_pos = (cx - art.width // 2, u(485) - art.height // 2)
    if art_pos[0] < 0 or art_pos[1] < 0:  # giants can outgrow the card: trim the overflow
        art = art.crop((max(0, -art_pos[0]), max(0, -art_pos[1]), art.width, art.height))
        art_pos = (max(0, art_pos[0]), max(0, art_pos[1]))
    if BACKDROP == "none" or ("shadow" in treatments() and not is_pixel):
        shadow_mask = Image.new("L", img.size, 0)
        shadow_mask.paste(art.getchannel("A"), art_pos)
        shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
        shadow.paste((0, 0, 0, 255), (0, u(10)), shadow_mask.filter(ImageFilter.GaussianBlur(u(14))).point(lambda a: int(a * 0.3)))
        img.alpha_composite(shadow)
    img.alpha_composite(art, art_pos)

    # ---------- Footer: category left, shiny sparkle right ----------
    draw = ImageDraw.Draw(img)
    foot = get_font(FONT_MONO, u(19))
    foot_y = u(712)
    # Centred and letter-spaced, echoing "NO. 0001" at the top.
    asc, desc = foot.getmetrics()
    draw_tracked(draw, cx, foot_y - (asc + desc) / 2, d["genus"].upper(), foot, foot.size * 0.2, INK)
    if shiny:
        # Sparkle in the panel's top-right corner (drawn over the art).
        star_r = u(12)
        draw_star(draw, right - u(24), u(290) + u(24), star_r, INK)

    return img


def encode_jpeg(img, quality):
    buf = BytesIO()
    img.save(buf, "JPEG", quality=quality, optimize=True, progressive=True,
             subsampling=0 if quality >= 90 else 2)
    return buf.getvalue()


def save_small(img, path):
    """Save as JPEG at the highest quality that fits MAX_BYTES (see config)."""
    img = img.convert("RGB")
    while True:
        for quality in range(JPEG_QUALITY, JPEG_MIN_QUALITY - 1, -3):
            data = encode_jpeg(img, quality)
            if len(data) <= MAX_BYTES:
                with open(path, "wb") as f:
                    f.write(data)
                return quality, img.size
        img = img.resize((round(img.width * 0.9), round(img.height * 0.9)), Image.LANCZOS)


def card_paths(d, folder=None):
    base = os.path.join(folder or OUTPUT_DIR, f"{d['number']:04}_{d['slug']}")
    return base + EXT, base + "_shiny" + EXT


def output_dirs():
    return [OUTPUT_DIR] + ([WALLPAPER_DIR] if WALLPAPERS else []) + ([TILE_DIR] if TILES else [])


def already_done(pokemon_id):
    """All outputs for this id exist (default forms only: their id is the dex number)."""
    return pokemon_id <= 1025 and all(
        len(glob.glob(os.path.join(folder, f"{pokemon_id:04}_*{EXT}"))) >= 2 for folder in output_dirs()
    )


def generate_card(pokemon_id, style=SPRITE_STYLE, only=None):
    """Render the normal and shiny cards for one Pokémon. Returns log lines."""
    d = get_pokemon_data(pokemon_id)
    for folder in output_dirs():
        os.makedirs(folder, exist_ok=True)
    log = []
    for i, shiny in enumerate((False, True)):
        url, is_pixel = choose_sprite(d["sprites"], style, shiny)
        if not url:
            log.append(f"⚠️  #{pokemon_id}: no {'shiny' if shiny else 'normal'} sprite")
            continue
        sprite = fetch_image(url)
        done = []
        if not only or "cards" in only:
            path = card_paths(d)[i]
            save_small(render_card(d, sprite, is_pixel, shiny), path)
            done.append(path)
        if WALLPAPERS and (not only or "wallpapers" in only):
            wall = card_paths(d, WALLPAPER_DIR)[i]
            wallpaper = render_wallpaper(d, sprite, is_pixel, shiny)
            if WALLPAPER_WIDTH and wallpaper.width > WALLPAPER_WIDTH:
                scale = WALLPAPER_WIDTH / wallpaper.width
                wallpaper = wallpaper.resize(
                    (WALLPAPER_WIDTH, round(wallpaper.height * scale)), Image.LANCZOS
                )
            save_small(wallpaper, wall)
            done.append(wall)
        if TILES and (not only or "tiles" in only):
            tile = card_paths(d, TILE_DIR)[i]
            save_small(render_tile(d, sprite, is_pixel, shiny), tile)
            done.append(tile)
        log.append(f"✅ {d['name']}{' ✦' if shiny else ''} → {', '.join(done)}")
    return log


# ---------- RUN ----------
# Usage: python gen.py                     -> #1
#        python gen.py 25 150              -> specific ids
#        python gen.py 1-151               -> a range
#        python gen.py --gen 1-4           -> whole generations (here #1-493)
#        python gen.py 1-151 --style gen1  -> sprite style: artwork | pixel | gen1
#        python gen.py --gen 1 --force     -> redo cards that already exist
#        python gen.py --gen 1 --jobs 8    -> Pokémon rendered at once (default 4)
#        python gen.py --gen 1-6 --force --only tiles   -> just some outputs
#                                             (cards, wallpapers, tiles; comma-separated)
# Each Pokémon produces a normal and a shiny card in cards/, and the same as
# phone wallpapers in wallpapers/ (turn off with WALLPAPERS = False).
STYLES = ("artwork", "pixel", "gen1") + tuple(SPRITE_SOURCES)


def parse_range(text):
    if "-" in text:
        start, end = text.split("-", 1)
        return list(range(int(start), int(end) + 1))
    return [int(text)]


def parse_args(args):
    opts = {"style": SPRITE_STYLE, "force": False, "jobs": 4, "only": None}
    ids, rest = [], list(args)

    def value(arg):
        return arg.split("=", 1)[1] if "=" in arg else (rest.pop(0) if rest else "")

    while rest:
        arg = rest.pop(0)
        if arg.startswith("--style"):
            opts["style"] = value(arg)
            if opts["style"] not in STYLES:
                sys.exit(f"--style must be one of: {', '.join(STYLES)}")
        elif arg.startswith("--gen"):
            for g in parse_range(value(arg)):
                if g not in GENERATIONS:
                    sys.exit(f"--gen must be between 1 and {max(GENERATIONS)}")
                ids.extend(range(GENERATIONS[g][0], GENERATIONS[g][1] + 1))
        elif arg.startswith("--jobs"):
            opts["jobs"] = max(1, int(value(arg)))
        elif arg.startswith("--only"):
            opts["only"] = set(value(arg).split(","))
            if not opts["only"] <= {"cards", "wallpapers", "tiles"}:
                sys.exit("--only takes: cards, wallpapers, tiles (comma-separated)")
        elif arg == "--force":
            opts["force"] = True
        else:
            ids.extend(parse_range(arg))
    return list(dict.fromkeys(ids)) or [1], opts


def run_one(pid, style, only=None):
    try:
        return pid, generate_card(pid, style, only), None
    except Exception as e:  # report and carry on with the rest of the batch
        return pid, [], f"{type(e).__name__}: {e}"


if __name__ == "__main__":
    ids, opts = parse_args(sys.argv[1:])
    todo = ids if opts["force"] else [i for i in ids if not already_done(i)]
    if len(todo) < len(ids):
        print(f"⏭️  Skipping {len(ids) - len(todo)} already generated (use --force to redo)")

    failed = []
    start = time.time()
    with ProcessPoolExecutor(max_workers=opts["jobs"]) as pool:
        futures = [pool.submit(run_one, pid, opts["style"], opts["only"]) for pid in todo]
        for n, future in enumerate(as_completed(futures), 1):
            pid, log, error = future.result()
            for line in log:
                print(f"[{n}/{len(todo)}] {line}")
            if error:
                failed.append(pid)
                print(f"[{n}/{len(todo)}] ❌ #{pid}: {error}", file=sys.stderr)

    print(f"\nDone in {time.time() - start:.0f}s: {len(todo) - len(failed)} Pokémon generated, {len(failed)} failed.")
    if failed:
        print("Retry the failures with: python gen.py " + " ".join(map(str, sorted(failed))))
        sys.exit(1)
