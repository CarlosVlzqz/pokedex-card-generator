from PIL import Image, ImageDraw

from .art import print_art, size_factor
from . import theme
from .config import FONT_JP, FONT_MONO, FONT_TEXT, W, u
from .effects import draw_star, shadow_from_mask, soft_shadow, type_rgb
from .text import draw_runs_centered, draw_tracked, get_font, runs_width, text_runs, tracked_width

LEFT, RIGHT = u(97), u(750)
PANEL = (LEFT, u(290), RIGHT, u(650))
HEADER_DROP = u(22)


def draw_panel(img, panel=PANEL):
    """Frosted dotted panel: translucent glass with faint dots, an ink outline and a soft shadow."""
    t = theme.current
    pw, ph = panel[2] - panel[0], panel[3] - panel[1]
    radius = u(10)
    img.alpha_composite(soft_shadow(
        img.size, lambda dr: dr.rounded_rectangle(panel, radius=radius, fill=255), u(8), u(16), 0.15
    ))

    step, r = u(3.2), u(0.6)
    tile = Image.new("RGBA", (step, step), t["glass"])
    ImageDraw.Draw(tile).ellipse(
        (step / 2 - r, step / 2 - r, step / 2 + r, step / 2 + r), fill=t["dots"]
    )
    layer = Image.new("RGBA", (pw, ph))
    for y in range(0, ph, step):
        for x in range(0, pw, step):
            layer.paste(tile, (x, y))
    mask = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, pw - 1, ph - 1), radius=radius, fill=255)
    img.alpha_composite(Image.composite(layer, Image.new("RGBA", (pw, ph), (0, 0, 0, 0)), mask), panel[:2])

    edge = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(edge).rounded_rectangle(panel, radius=radius, outline=t["outline"], width=u(1.5))
    img.alpha_composite(edge)


def pick_entry(draw, entries, width):
    """The newest Pokédex entry that fits on one line, shrinking the text if none does."""
    def fits(line, font):
        return runs_width(draw, text_runs(line, font)) <= width

    line, font = "", get_font(FONT_TEXT, u(14), weight=500)
    for entry in entries + [min(entries, key=len, default="")]:
        font = get_font(FONT_TEXT, u(14), weight=500)
        line = f"/ {entry} /" if entry else ""
        while not fits(line, font) and font.size > u(10.5):
            font = get_font(FONT_TEXT, font.size - 1, weight=500)
        if fits(line, font):
            break
    while not fits(line, font) and font.size > 8:
        font = get_font(FONT_TEXT, font.size - 1, weight=500)
    return line, font


def draw_badges(img, types, top):
    draw = ImageDraw.Draw(img)
    font = get_font(FONT_MONO, u(16))
    h, gap = u(32), u(12)
    widths = [max(u(104), int(draw.textlength(t.upper(), font=font)) + u(28)) for t in types]
    x = W // 2 - (sum(widths) + gap * (len(widths) - 1)) / 2
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    bd = ImageDraw.Draw(layer)
    for t, bw in zip(types, widths):
        bd.rounded_rectangle((x, top, x + bw, top + h), radius=u(4), fill=type_rgb(t) + (255,),
                             outline=(0, 0, 0, 51), width=u(1))
        bd.line((x + u(4), top + u(1.5), x + bw - u(4), top + u(1.5)), fill=(255, 255, 255, 77), width=u(1))
        bd.line((x + u(4), top + h - u(1.5), x + bw - u(4), top + h - u(1.5)), fill=(0, 0, 0, 51), width=u(1))
        tx, ty = x + bw / 2, top + h / 2
        bd.text((tx, ty + u(1)), t.upper(), font=font, fill=(0, 0, 0, 77), anchor="mm")
        bd.text((tx, ty), t.upper(), font=font, fill="white", anchor="mm", stroke_width=1, stroke_fill="white")
        x += bw + gap
    img.alpha_composite(layer)


def draw_art(img, sprite, height_m, glow_rgb):
    """The artwork centred on the panel, sized by height; giants overflow it."""
    f = size_factor(height_m)
    art = print_art(sprite, int(u(560) * f), int(u(420) * f))
    pos = (W // 2 - art.width // 2, u(485) - art.height // 2)
    if pos[0] < 0 or pos[1] < 0:
        art = art.crop((max(0, -pos[0]), max(0, -pos[1]), art.width, art.height))
        pos = (max(0, pos[0]), max(0, pos[1]))
    mask = Image.new("L", img.size, 0)
    mask.paste(art.getchannel("A"), pos)
    if theme.current["glow"]:
        img.alpha_composite(shadow_from_mask(mask, 0, u(40), theme.current["glow"], glow_rgb))
    img.alpha_composite(shadow_from_mask(mask, u(10), u(14), 0.3))
    img.alpha_composite(art, pos)


def render_layout(d, sprite, shiny, background, jp_edge=None, entry=True, panel_inset=(0, 0)):
    """Draw the card's contents over background (a W x H image)."""
    cx = W // 2
    INK = theme.current["ink"]
    img = background.convert("RGBA")
    draw = ImageDraw.Draw(img)

    # English name, with the Japanese name huge and faint behind it.
    name_font = get_font(FONT_TEXT, u(66), weight=900)
    while tracked_width(draw, d["name"], name_font, name_font.size * 0.2) > RIGHT - LEFT + u(60):
        name_font = get_font(FONT_TEXT, name_font.size - u(2), weight=900)
    tracking = name_font.size * 0.2
    drop = 0 if entry else HEADER_DROP  # without the entry, the header moves down into its space
    name_top = u(78) + drop
    _, cap_t, _, cap_b = draw.textbbox((0, name_top), "B", font=name_font)
    name_mid = (cap_t + cap_b) / 2

    if d["name_jp"]:
        edge = jp_edge or u(30)
        size = u(260)
        while True:
            jp_font = get_font(FONT_JP, size)
            l, t, r, _ = draw.textbbox((cx, name_mid), d["name_jp"], font=jp_font, anchor="mm")
            if (l >= edge and r <= W - edge and t >= u(12) + drop) or size <= u(40):
                break
            size -= u(4)
        jp_layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(jp_layer).text((cx, name_mid), d["name_jp"], font=jp_font, fill=INK + (theme.current["jp_alpha"],), anchor="mm")
        img.alpha_composite(jp_layer)

    img.alpha_composite(soft_shadow(
        img.size, lambda dr: draw_tracked(dr, cx, name_top, d["name"], name_font, tracking, 255), u(4), u(10), theme.current["name_shadow"]
    ))
    draw = ImageDraw.Draw(img)
    draw_tracked(draw, cx, name_top, d["name"], name_font, tracking, INK)

    mono = get_font(FONT_MONO, u(19))
    draw_tracked(draw, cx, u(40) + drop, f"NO. {d['number']:04}", mono, mono.size * 0.25, INK)

    rule_y = u(206)
    if entry:
        line, font = pick_entry(draw, d["entries"], RIGHT - LEFT)
        draw_runs_centered(draw, (cx, u(186)), text_runs(line, font), INK)
        draw.line((LEFT, rule_y, RIGHT, rule_y), fill=INK, width=u(1.5))
    draw_badges(img, d["types"], rule_y + u(18))

    ix, iy = panel_inset
    panel = (PANEL[0] + ix, PANEL[1] + iy, PANEL[2] - ix, PANEL[3] - iy)
    draw_panel(img, panel)
    draw_art(img, sprite, d["height_m"], type_rgb(d["types"][0]))

    draw = ImageDraw.Draw(img)
    asc, desc = mono.getmetrics()
    draw_tracked(draw, cx, u(712) - (asc + desc) / 2, d["genus"].upper(), mono, mono.size * 0.2, INK)
    if shiny:
        draw_star(draw, panel[2] - u(24), panel[1] + u(24), u(12), INK)
    return img
