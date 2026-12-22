import colorsys

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .config import TYPE_COLORS


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def type_rgb(type_name):
    return hex_rgb(TYPE_COLORS.get(type_name, "#cccccc"))


def dot_pattern(size, step, radius, dot, bg):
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
    """Most common colour of the sprite, ignoring outlines and highlights."""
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
    _, index = max(quant.getcolors())
    return tuple(palette[index * 3 : index * 3 + 3])


def soften(rgb, min_light=0.42, max_light=0.82):
    """Clamp lightness so very dark or pale sprites don't hurt the text's contrast."""
    h, l, s = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    l = min(max(l, min_light), max_light)
    return tuple(round(c * 255) for c in colorsys.hls_to_rgb(h, l, s))


def linear_gradient(size, stops):
    """Evenly spaced colour stops, top to bottom."""
    w, h = size
    strip = Image.new("RGB", (h, 1))
    segments = len(stops) - 1
    for x in range(h):
        t = x / (h - 1) * segments
        i = min(int(t), segments - 1)
        f = t - i
        a, b = stops[i], stops[i + 1]
        strip.putpixel((x, 0), tuple(int(a[k] + (b[k] - a[k]) * f) for k in range(3)))
    return strip.transpose(Image.Transpose.ROTATE_270).resize((w, h))


def shadow_from_mask(mask, offset, blur, opacity, color=(0, 0, 0)):
    mask = mask.filter(ImageFilter.GaussianBlur(blur)).point(lambda a: int(a * opacity))
    layer = Image.new("RGBA", mask.size, (0, 0, 0, 0))
    layer.paste(color + (255,), (0, offset), mask)
    return layer


def soft_shadow(size, draw_fn, offset, blur, opacity):
    """Blurred shadow of whatever draw_fn draws on a mask."""
    mask = Image.new("L", size, 0)
    draw_fn(ImageDraw.Draw(mask))
    return shadow_from_mask(mask, offset, blur, opacity)


def draw_star(draw, cx, cy, r, fill):
    k = r * 0.28
    draw.polygon(
        [(cx, cy - r), (cx + k, cy - k), (cx + r, cy), (cx + k, cy + k),
         (cx, cy + r), (cx - k, cy + k), (cx - r, cy), (cx - k, cy - k)],
        fill=fill,
    )


def add_grain(img, amount=0.07):
    noise = Image.effect_noise(img.size, 60).convert("RGB")
    return Image.blend(img, ImageChops.overlay(img, noise), amount * 4)
