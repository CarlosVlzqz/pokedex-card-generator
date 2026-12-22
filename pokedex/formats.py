import glob
from io import BytesIO

from PIL import Image

from .config import (
    CARD_DIR, EXT, POSTER_DIR, POSTERS, H, JPEG_MIN_QUALITY, JPEG_QUALITY, MAX_BYTES, ROOT, TILE_DIR,
    TILE_GRADIENT_STRENGTH, TILE_ROWS, TILE_SCREEN_HEIGHT, TILES, W, WALLPAPER_DIR,
    WALLPAPER_RATIO, WALLPAPER_WIDTH, WALLPAPERS, u,
)
from .data import artwork_url, fetch_image, get_pokemon_data
from .effects import add_grain, dominant_color, linear_gradient, soften, type_rgb
from .layout import render_layout
from .posters import load_members, poster_job, render_poster


def background_stops(d, sprite):
    """Gradient colours, top first: second type, sprite colour, first type."""
    types = [type_rgb(t) for t in d["types"]]
    main = soften(dominant_color(sprite))
    return [types[1], main, types[0]] if len(types) >= 2 else [main] + types


def render_card(d, sprite, shiny):
    bg = linear_gradient((W, H), background_stops(d, sprite))
    return add_grain(render_layout(d, sprite, shiny, bg).convert("RGB"))


def render_wallpaper(d, sprite, shiny):
    """The card centred on a tall canvas, its gradient running the full height."""
    rw, rh = WALLPAPER_RATIO
    tall_h = round(W * rh / rw)
    bg = linear_gradient((W, tall_h), background_stops(d, sprite)).convert("RGBA")
    top = (tall_h - H) // 2
    bg.paste(render_layout(d, sprite, shiny, bg.crop((0, top, W, top + H))), (0, top))
    img = add_grain(bg.convert("RGB"))
    if img.width > WALLPAPER_WIDTH:
        img = img.resize((WALLPAPER_WIDTH, round(img.height * WALLPAPER_WIDTH / img.width)), Image.LANCZOS)
    return img


def render_tile(d, sprite, shiny):
    """The card cropped tight, on a gradient whose top and bottom match so repeats join seamlessly."""
    crop = (u(72), u(20), u(775), u(742))
    first = type_rgb(d["types"][0])
    stops = background_stops(d, sprite)
    if stops[-1] == first:
        stops = stops[::-1]
    elif stops[0] != first:
        stops = [first] + stops
    stops = [tuple(round(f + (c - f) * TILE_GRADIENT_STRENGTH) for f, c in zip(first, st)) for st in stops]
    stops = stops + stops[-2::-1]
    bg = Image.new("RGB", (W, H))
    bg.paste(linear_gradient((W, crop[3] - crop[1]), stops), (0, crop[1]))

    img = render_layout(d, sprite, shiny, bg, jp_edge=u(84)).crop(crop)
    tile_h = round(TILE_SCREEN_HEIGHT / TILE_ROWS)
    img = img.resize((round(img.width * tile_h / img.height), tile_h), Image.LANCZOS)
    return add_grain(img.convert("RGB"))


OUTPUTS = {"cards": (CARD_DIR, render_card)}
if WALLPAPERS:
    OUTPUTS["wallpapers"] = (WALLPAPER_DIR, render_wallpaper)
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


def output_paths(d, folder):
    base = f"{d['number']:04}_{d['slug']}"
    return folder / (base + EXT), folder / (base + "_shiny" + EXT)


def already_done(pokemon_id, only=None):
    if POSTERS and (not only or "posters" in only):
        return False  # which poster a Pokémon owns is only known after fetching its line
    return pokemon_id <= 1025 and all(
        len(glob.glob(str(folder / f"{pokemon_id:04}_*{EXT}"))) >= 2 for folder, _ in OUTPUTS.values()
    )


def generate(pokemon_id, only=None, force=True):
    """Render and save the normal and shiny images for one Pokémon. Returns log lines."""
    outputs = [o for name, o in OUTPUTS.items() if not only or name in only]
    log = []
    if outputs:
        log += generate_images(pokemon_id, outputs, force)
    if POSTERS and (not only or "posters" in only):
        log += generate_posters(pokemon_id, force)
    return log


def generate_images(pokemon_id, outputs, force):
    d = get_pokemon_data(pokemon_id)
    for folder, _ in outputs:
        folder.mkdir(exist_ok=True)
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
            if path.exists() and not force:
                continue
            save_small(render(d, sprite, shiny), path)
            done.append(str(path.relative_to(ROOT)))
        if done:
            log.append(f"✅ {d['name']}{' ✦' if shiny else ''} → {', '.join(done)}")
    return log


def generate_posters(pokemon_id, force):
    job = poster_job(pokemon_id)
    if not job:
        return []
    tree, numbers = job
    POSTER_DIR.mkdir(exist_ok=True)
    log = []
    for shiny in (False, True):
        members = load_members(numbers, shiny)
        if not members:
            log.append(f"⚠️  #{pokemon_id}: no {'shiny ' if shiny else ''}artwork for the whole line, poster skipped")
            continue
        path = output_paths(members[tree["number"]][0], POSTER_DIR)[shiny]
        if path.exists() and not force:
            continue
        save_small(render_poster(tree, members, shiny), path)
        log.append(f"🖼️  {members[tree['number']][0]['name']} line{' ✦' if shiny else ''} → {path.relative_to(ROOT)}")
    return log
