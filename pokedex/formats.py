import glob
from io import BytesIO

from PIL import Image

from .config import (
    CARD_DIR, LANDSCAPE_DIR, LANDSCAPE_SIZE, LANDSCAPES, EXT, OUTPUT_DIR, H, JPEG_MIN_QUALITY, JPEG_QUALITY, MAX_BYTES, ROOT, TILE_DIR,
    TILE_CROP, TILE_ENTRY, TILE_PANEL_INSET, TILE_ROWS, TILE_SCREEN_HEIGHT, TILES, W, WALLPAPER_DIR,
    WALLPAPER_RATIO, WALLPAPER_WIDTH, WALLPAPERS, u,
)
from .data import artwork_url, fetch_image, get_pokemon_data
from .effects import add_grain, linear_gradient
from . import theme
from .layout import render_layout
from .palette import pokemon_stops


def background_stops(d, sprite):
    """Gradient colours, top first: second type, sprite colour, first type."""
    return [theme.current["shade"](c) for c in pokemon_stops(d, sprite)]


def render_card(d, sprite, shiny):
    bg = linear_gradient((W, H), background_stops(d, sprite))
    return add_grain(render_layout(d, sprite, shiny, bg).convert("RGB"), theme.current["grain"])


def render_wallpaper(d, sprite, shiny):
    """The card centred on a tall canvas, its gradient running the full height."""
    rw, rh = WALLPAPER_RATIO
    tall_h = round(W * rh / rw)
    bg = linear_gradient((W, tall_h), background_stops(d, sprite)).convert("RGBA")
    top = (tall_h - H) // 2
    bg.paste(render_layout(d, sprite, shiny, bg.crop((0, top, W, top + H))), (0, top))
    img = add_grain(bg.convert("RGB"), theme.current["grain"])
    if img.width > WALLPAPER_WIDTH:
        img = img.resize((WALLPAPER_WIDTH, round(img.height * WALLPAPER_WIDTH / img.width)), Image.LANCZOS)
    return img


def render_tile(d, sprite, shiny):
    """The card without its entry, on a smaller panel, on the card's own gradient."""
    crop = TILE_CROP
    bg = linear_gradient((W, H), background_stops(d, sprite))
    img = render_layout(d, sprite, shiny, bg, jp_edge=crop[0] + u(20), entry=TILE_ENTRY, panel_inset=TILE_PANEL_INSET)
    return finish_tile(img.crop(crop))


def finish_tile(img):
    tile_h = round(TILE_SCREEN_HEIGHT / TILE_ROWS)
    img = img.resize((round(img.width * tile_h / img.height), tile_h), Image.LANCZOS)
    return add_grain(img.convert("RGB"), theme.current["grain"])


def render_landscape(d, sprite, shiny):
    """The card centred on a wide canvas, its gradient running the full height."""
    lw, lh = LANDSCAPE_SIZE
    bg = linear_gradient((lw, lh), background_stops(d, sprite)).convert("RGBA")
    left, top = (lw - W) // 2, (lh - H) // 2
    bg.paste(render_layout(d, sprite, shiny, bg.crop((left, top, left + W, top + H))), (left, top))
    return add_grain(bg.convert("RGB"), theme.current["grain"])


OUTPUTS = {"cards": (CARD_DIR, render_card)}
if WALLPAPERS:
    OUTPUTS["wallpapers"] = (WALLPAPER_DIR, render_wallpaper)
if LANDSCAPES:
    OUTPUTS["landscapes"] = (LANDSCAPE_DIR, render_landscape)
if TILES:
    OUTPUTS["tiles"] = (TILE_DIR, render_tile)


def save_small(img, path):
    """Save as JPEG at the best quality under MAX_BYTES, shrinking the image if needed."""
    img = img.convert("RGB")
    while True:
        for quality in range(JPEG_QUALITY, JPEG_MIN_QUALITY - 1, -3):
            buf = BytesIO()
            img.save(buf, "JPEG", quality=quality, optimize=True, progressive=True,
                     subsampling=0 if quality >= 90 else 2)
            if buf.tell() <= MAX_BYTES:
                path.write_bytes(buf.getvalue())
                return
        img = img.resize((round(img.width * 0.9), round(img.height * 0.9)), Image.LANCZOS)


output_root = OUTPUT_DIR


def set_output_root(path):
    """Write under path instead of output/, keeping the same layout (used by previews)."""
    global output_root
    output_root = path


def themed_outputs(only=None):
    """(folder, render) for each chosen output, in the current theme's folder."""
    return [(output_root / folder.relative_to(OUTPUT_DIR) / theme.name, render)
            for name, (folder, render) in OUTPUTS.items() if not only or name in only]


def output_paths(d, folder):
    base = f"{d['number']:04}_{d['slug']}"
    return folder / (base + EXT), folder / (base + "_shiny" + EXT)


def already_done(pokemon_id):
    return pokemon_id <= 1025 and all(
        len(glob.glob(str(folder / f"{pokemon_id:04}_*{EXT}"))) >= 2 for folder, _ in themed_outputs()
    )


def generate(pokemon_id, only=None):
    """Render and save the normal and shiny images for one Pokémon. Returns log lines."""
    d = get_pokemon_data(pokemon_id)
    outputs = themed_outputs(only)
    for folder, _ in outputs:
        folder.mkdir(parents=True, exist_ok=True)
    log = []
    for i, shiny in enumerate((False, True)):
        url = artwork_url(d, shiny)
        if not url:
            log.append(f"⚠️  #{pokemon_id}: no {'shiny' if shiny else 'normal'} artwork")
            continue
        sprite = fetch_image(url)
        done = []
        for folder, render in outputs:
            path = output_paths(d, folder)[i]
            save_small(render(d, sprite, shiny), path)
            done.append(str(path.relative_to(ROOT)))
        log.append(f"✅ {d['name']}{' ✦' if shiny else ''} → {', '.join(done)}")
    return log
