from PIL import Image

from .config import EXT

GAP, CARD_W = 8, 380


def contact_sheet(root, theme_name, ids):
    """Cards from a preview folder in a grid, normal rows then shiny rows. Returns its path."""
    folder = root / "cards" / theme_name
    rows = []
    for shiny in (False, True):
        paths = [p for i in ids for p in sorted(folder.glob(f"{i:04}_*{EXT}")) if p.stem.endswith("_shiny") == shiny]
        rows.extend(paths[n:n + 5] for n in range(0, len(paths), 5))
    if not rows:
        return root
    first = Image.open(rows[0][0])
    h = round(first.height * CARD_W / first.width)
    sheet = Image.new("RGB", (5 * (CARD_W + GAP) + GAP, len(rows) * (h + GAP) + GAP), (128, 128, 128))
    for r, row in enumerate(rows):
        for c, path in enumerate(row):
            card = Image.open(path).resize((CARD_W, h), Image.LANCZOS)
            sheet.paste(card, (GAP + c * (CARD_W + GAP), GAP + r * (h + GAP)))
    path = root / f"sheet-{theme_name}{EXT}"
    sheet.save(path, quality=88)
    return path


def tile_sheet(root, theme_name, ids, columns=5, rows=2):
    """Normal tiles edge to edge as macOS lays them out, repeated down, to show how rows join."""
    paths = [p for i in ids[:columns] for p in sorted((root / "tiles" / theme_name).glob(f"{i:04}_*{EXT}"))
             if not p.stem.endswith("_shiny")]
    if not paths:
        return root
    tiles = [Image.open(p) for p in paths]
    scale = CARD_W / tiles[0].width
    tw, th = CARD_W, round(tiles[0].height * scale)
    sheet = Image.new("RGB", (tw * len(tiles), th * rows))
    for c, tile in enumerate(tiles):
        tile = tile.resize((tw, th), Image.LANCZOS)
        for r in range(rows):
            sheet.paste(tile, (c * tw, r * th))
    path = root / f"tiles-{theme_name}{EXT}"
    sheet.save(path, quality=88)
    return path
