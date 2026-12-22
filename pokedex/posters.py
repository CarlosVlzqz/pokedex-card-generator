import math

from PIL import Image, ImageDraw

from .art import print_art
from .config import API, FONT_MONO, FONT_TEXT, INK, LAST_DEX, POSTER_GRID, u
from .data import artwork_url, fetch_image, get_json, get_pokemon_data
from .effects import add_grain, dominant_color, draw_star, linear_gradient, soften, type_rgb
from .layout import draw_badges, draw_name, draw_panel, place_art
from .text import draw_runs_centered, draw_tracked, get_font, runs_width, text_runs, tracked_width

PW, PH = u(POSTER_GRID[0]), u(POSTER_GRID[1])
LEFT, RIGHT = u(110), PW - u(110)
PANEL = (LEFT, u(300), RIGHT, PH - u(70))
PAD = u(30)
LINK_W = u(250)  # space between stages for the arrow and its condition
LABEL_H = u(64)
COMPACT_ROWS = 5  # from this many branches, names go beside the art instead of below
STAGE_GROWTH = 1.12  # each stage drawn this much larger than the one before
SPECIAL_ROCKS = {"leafeon": "Moss Rock", "glaceon": "Ice Rock"}
STATS = {1: "Atk > Def", -1: "Atk < Def", 0: "Atk = Def"}


def title(slug):
    return slug.replace("-", " ").title()


def condition(target, details):
    """Short label for how a Pokémon evolves, e.g. "Lvl 21", "Leaf Stone", "Friendship (Day)"."""
    if not details:
        return ""
    plain = [d for d in details if not d.get("evolved_pokemon_form")]
    d = next((d for d in plain if d.get("is_default")), (plain or details)[0])
    name = lambda key: title(d[key]["name"])
    trigger = d["trigger"]["name"]
    parts = []
    if trigger == "use-item":
        parts.append(name("item"))
    elif trigger == "trade":
        parts.append("Trade" + (f" holding {name('held_item')}" if d.get("held_item") else ""))
        if d.get("trade_species"):
            parts.append(f"for {name('trade_species')}")
    elif trigger == "shed":
        parts.append("Spare party slot")
    elif trigger == "level-up":
        if d.get("min_level"):
            parts.append(f"Lvl {d['min_level']}")
        if d.get("relative_physical_stats") is not None:
            parts.append(STATS[d["relative_physical_stats"]])
        if d.get("min_happiness"):
            parts.append("Friendship")
        if d.get("min_affection"):
            parts.append("Affection")
        if d.get("min_beauty"):
            parts.append("Beauty")
        if d.get("held_item"):
            parts.append(f"Hold {name('held_item')}")
        if d.get("known_move"):
            parts.append(f"Knows {name('known_move')}")
        if d.get("known_move_type"):
            parts.append(f"{name('known_move_type')} move")
        if d.get("near_special_rock") or d.get("location"):
            parts.append(SPECIAL_ROCKS.get(target, "Special place"))
        if d.get("party_species"):
            parts.append(f"With {name('party_species')}")
        if d.get("party_type"):
            parts.append(f"With {name('party_type')} type")
        if d.get("needs_overworld_rain"):
            parts.append("Rain")
        if d.get("turn_upside_down"):
            parts.append("Upside down")
        parts = parts or ["Level up"]
    else:
        parts.append(title(trigger))
    label = ", ".join(parts)
    if d.get("gender"):
        label += " ♀" if d["gender"] == 1 else " ♂"
    if d.get("time_of_day"):
        label += f" ({d['time_of_day'].title()})"
    return label


def evolution_tree(pokemon_id):
    """{"number", "condition", "children"} for the Pokémon's whole line, up to LAST_DEX."""
    species = get_json(f"{API}/pokemon-species/{pokemon_id}")
    chain = get_json(species["evolution_chain"]["url"])["chain"]

    def build(node):
        number = int(node["species"]["url"].rstrip("/").split("/")[-1])
        if number > LAST_DEX:
            return None
        children = [c for c in map(build, node["evolves_to"]) if c]
        return {"number": number, "condition": condition(node["species"]["name"], node["evolution_details"]),
                "children": children}

    return build(chain)


def walk(tree, depth=0):
    yield tree, depth
    for child in tree["children"]:
        yield from walk(child, depth + 1)


def visible_area(art):
    alpha = art.getchannel("A")
    return sum(alpha.point(lambda a: 255 if a > 128 else 0).histogram()[255:]) or 1


def art_pieces(tree, members, box_w, box_h):
    """The artwork for each Pokémon, scaled so all cover the same visible area (times
    STAGE_GROWTH per stage) and the largest still fits its box."""
    info = {}
    for node, depth in walk(tree):
        art = members[node["number"]][1]
        art = art.crop(art.getbbox())
        fit = min(box_w / art.width, box_h / art.height)
        info[node["number"]] = (art, visible_area(art), STAGE_GROWTH ** depth, fit)
    target = min(area * fit ** 2 / g ** 2 for _, area, g, fit in info.values())
    pieces = {}
    for n, (art, area, g, _) in info.items():
        k = g * math.sqrt(target / area)
        pieces[n] = print_art(art, max(1, round(art.width * k)), max(1, round(art.height * k)))
    return pieces


def place_rows(tree):
    """Give each leaf its own row; parents sit midway between their children."""
    leaf = [0]

    def place(node):
        if node["children"]:
            rows = [place(c) for c in node["children"]]
            node["row"] = (rows[0] + rows[-1]) / 2
        else:
            node["row"] = leaf[0]
            leaf[0] += 1
        return node["row"]

    place(tree)
    return leaf[0]


def draw_arrow(draw, points, width):
    draw.line(points, fill=INK, width=width, joint="curve")
    (x0, y0), (x1, y1) = points[-2], points[-1]
    k = u(9)
    draw.line([(x1 - k, y1 - k), (x1, y1), (x1 - k, y1 + k)], fill=INK, width=width, joint="curve")


def draw_pill(img, center, text, max_w):
    draw = ImageDraw.Draw(img)
    font = get_font(FONT_TEXT, u(18), weight=700)
    while runs_width(draw, text_runs(text, font)) > max_w - u(22) and font.size > u(9):
        font = get_font(FONT_TEXT, font.size - 1, weight=700)
    w = runs_width(draw, text_runs(text, font)) + u(22)
    h = font.size + u(14)
    x, y = center
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle((x - w / 2, y - h / 2, x + w / 2, y + h / 2), radius=h / 2,
                                            fill=(255, 255, 255, 150), outline=INK + (60,), width=u(1))
    img.alpha_composite(layer)
    draw_runs_centered(ImageDraw.Draw(img), (x, y), text_runs(text, font), INK)


def draw_label(draw, x, top, d, compact, max_w):
    """Name and number, centred on x (or starting at x when compact)."""
    font = get_font(FONT_TEXT, u(19) if compact else u(22), weight=800)
    tracking = font.size * 0.12
    while tracked_width(draw, d["name"], font, tracking) > max_w and font.size > u(10):
        font = get_font(FONT_TEXT, font.size - 1, weight=800)
        tracking = font.size * 0.12
    num = get_font(FONT_MONO, u(14))
    number = f"NO. {d['number']:04}"
    if compact:
        draw_tracked(draw, x + tracked_width(draw, d["name"], font, tracking) / 2, top, d["name"], font, tracking, INK)
        draw_tracked(draw, x + tracked_width(draw, number, num, num.size * 0.25) / 2, top + font.size + u(6),
                     number, num, num.size * 0.25, INK)
    else:
        draw_tracked(draw, x, top, d["name"], font, tracking, INK)
        draw_tracked(draw, x, top + font.size + u(6), number, num, num.size * 0.25, INK)


def render_poster(tree, members, shiny):
    """members maps Pokédex number -> (data, artwork)."""
    base = members[tree["number"]][0]
    nodes = list(walk(tree))
    depths = max(depth for _, depth in nodes) + 1

    stops = []
    for level in range(depths):
        d, art = members[next(n["number"] for n, depth in nodes if depth == level)]
        a, b = dominant_color(art), type_rgb(d["types"][0])
        stops.append(soften(tuple((x + y) // 2 for x, y in zip(a, b))))
    img = linear_gradient((PH, PW), stops).transpose(Image.Transpose.ROTATE_90).convert("RGBA")

    cx = PW // 2
    mono = get_font(FONT_MONO, u(20))
    draw_tracked(ImageDraw.Draw(img), cx, u(52), "EVOLUTION LINE", mono, mono.size * 0.3, INK)
    draw_name(img, base["name"], base["name_jp"], u(96), u(92), RIGHT - LEFT, u(330), u(60))
    rule_y = u(230)
    ImageDraw.Draw(img).line((LEFT, rule_y, RIGHT, rule_y), fill=INK, width=u(1.5))
    types = list(dict.fromkeys(t for n, _ in nodes for t in members[n["number"]][0]["types"]))
    draw_badges(img, types, rule_y + u(18))
    draw_panel(img, PANEL)

    rows = place_rows(tree)
    compact = rows >= COMPACT_ROWS
    x0, y0, x1, y1 = PANEL[0] + PAD, PANEL[1] + PAD, PANEL[2] - PAD, PANEL[3] - PAD
    col_w = (x1 - x0 - LINK_W * (depths - 1)) / depths
    row_h = (y1 - y0) / rows
    label_h = 0 if compact else LABEL_H
    box_w = col_w * 0.42 if compact else col_w - u(24)
    box_h = row_h - u(4) if compact else row_h - label_h - u(12)
    pieces = art_pieces(tree, members, box_w, box_h)
    tallest = max(p.height for p in pieces.values())
    crowded = {depth for depth in range(depths) if compact and sum(dp == depth for _, dp in nodes) > 1}
    widest = {depth: max(pieces[n["number"]].width for n, dp in nodes if dp == depth) for depth in range(depths)}

    def column(depth):
        left = x0 + depth * (col_w + LINK_W)
        return left, left + col_w

    def art_center(node, depth):
        left, right = column(depth)
        if depth in crowded:
            return left + widest[depth] / 2 + u(10), y0 + (node["row"] + 0.5) * row_h
        y = y0 + (node["row"] + 0.5) * row_h - label_h / 2
        return (left + right) / 2, y

    draw = ImageDraw.Draw(img)
    line_w = u(2.5)
    pills = []
    for node, depth in nodes:
        if not node["children"]:
            continue
        _, start = column(depth)
        end = column(depth + 1)[0]
        py = art_center(node, depth)[1]
        start, end = start + u(10), end - u(10)
        if len(node["children"]) == 1:
            child = node["children"][0]
            draw_arrow(draw, [(start, py), (end, py)], line_w)
            pills.append(((start + end) / 2 - u(8), py, child["condition"], end - start - u(36)))
            continue
        bus = start + u(22)
        ys = [art_center(c, depth + 1)[1] for c in node["children"]]
        draw.line([(start, py), (bus, py)], fill=INK, width=line_w)
        draw.line([(bus, min(ys + [py])), (bus, max(ys + [py]))], fill=INK, width=line_w)
        for child, cy in zip(node["children"], ys):
            draw_arrow(draw, [(bus, cy), (end, cy)], line_w)
            pills.append(((bus + end) / 2 - u(8), cy, child["condition"], end - bus - u(36)))
    for x, y, text, width in pills:
        if text:
            draw_pill(img, (x, y), text, width)

    for node, depth in nodes:
        d = members[node["number"]][0]
        piece = pieces[node["number"]]
        ax, ay = art_center(node, depth)
        place_art(img, piece, (int(ax - piece.width / 2), int(ay - piece.height / 2)))
        draw = ImageDraw.Draw(img)
        left, right = column(depth)
        if depth in crowded:
            x = left + widest[depth] + u(34)
            draw_label(draw, x, ay - u(20), d, True, right - x)
        elif compact:
            draw_label(draw, ax, ay + piece.height / 2 + u(14), d, False, col_w)
        else:
            draw_label(draw, ax, ay + tallest / 2 + u(14), d, False, col_w)

    if shiny:
        draw_star(ImageDraw.Draw(img), RIGHT - u(26), PANEL[1] + u(26), u(13), INK)
    return add_grain(img.convert("RGB"))


def poster_job(pokemon_id):
    """This Pokémon's evolution line, if its poster is this Pokémon's job, else None.

    A line belongs to its lowest-numbered member, so each poster is made once.
    """
    tree = evolution_tree(pokemon_id)
    numbers = [n["number"] for n, _ in walk(tree)] if tree else []
    if len(numbers) < 2 or min(numbers) != pokemon_id:
        return None
    return tree, numbers


def load_members(numbers, shiny):
    members = {}
    for n in numbers:
        d = get_pokemon_data(n)
        url = artwork_url(d, shiny)
        if not url:
            return None
        members[n] = (d, fetch_image(url))
    return members
