import math

from PIL import Image, ImageChops, ImageEnhance

from .config import SIZE_CURVE, SIZE_FULL_AT, SIZE_MAX, SIZE_MIN, SIZE_SMALL_AT, u
from .effects import dot_pattern


def size_factor(height_m):
    """Share of the panel the art fills, by the Pokémon's height."""
    if height_m <= 0:
        return 1
    t = (math.log(height_m) - math.log(SIZE_SMALL_AT)) / (math.log(SIZE_FULL_AT) - math.log(SIZE_SMALL_AT))
    t = min(max(t, 0), 1) ** SIZE_CURVE
    return SIZE_MIN + (SIZE_MAX - SIZE_MIN) * t


def print_art(sprite, max_w, max_h):
    """Scale the artwork to fit and give it a soft printed dot-screen look."""
    sprite = sprite.crop(sprite.getbbox())
    scale = min(max_w / sprite.width, max_h / sprite.height)
    sprite = sprite.resize((int(sprite.width * scale), int(sprite.height * scale)), Image.LANCZOS)

    rgb = sprite.convert("RGB")
    screen = dot_pattern(rgb.size, u(3), u(0.75), (214, 214, 210), (255, 255, 255))
    rgb = Image.blend(rgb, ImageChops.multiply(ImageEnhance.Color(rgb).enhance(0.92), screen), 0.5)

    pad = 3
    art = Image.new("RGBA", (sprite.width + 2 * pad, sprite.height + 2 * pad), (0, 0, 0, 0))
    art.paste(rgb, (pad, pad), sprite.getchannel("A"))
    return art
