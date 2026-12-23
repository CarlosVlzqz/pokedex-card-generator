from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# The layout is designed on an 850 x 755 grid and rendered S times larger.
S = 2
W, H = 850 * S, 755 * S


def u(v):
    """Grid units -> pixels."""
    return int(round(v * S))


LANG = "en"  # Pokédex entry language: en, es, fr, de, it, ko, ...

OUTPUT_DIR = ROOT / "output"  # output/<format>/<theme>/, shinies end in _shiny
PREVIEW_DIR = ROOT / "previews"  # previews/<name>/, same layout plus sheet-<theme>.jpg
# Charizard, Wailord, Snorlax, Metagross, Joltik, Dragonite, Lugia, Palkia, Luxio, Giratina
PREVIEW_IDS = [6, 321, 143, 376, 595, 149, 249, 484, 404, 487]
CARD_DIR = OUTPUT_DIR / "cards"

WALLPAPERS = True
WALLPAPER_DIR = OUTPUT_DIR / "wallpapers"
WALLPAPER_RATIO = (9, 16)
WALLPAPER_WIDTH = 1080  # vertical 1080x1920 monitor

LANDSCAPES = True
LANDSCAPE_DIR = OUTPUT_DIR / "landscapes"
LANDSCAPE_SIZE = (3024, 1964)  # MacBook Pro 14" built-in display

# macOS "Tile" wallpaper. macOS tiles up from the bottom edge, so a whole number
# of rows puts the top row's header right at the top of the screen.
TILES = True
TILE_DIR = OUTPUT_DIR / "tiles"
TILE_SCREEN_HEIGHT = 2338  # px: 1169 pt "looks like" height x 2 on Retina
TILE_ROWS = 3
TILE_CROP = (u(30), u(0), u(820), u(755))  # the part of the card a tile shows
TILE_ENTRY = False  # the Pokédex entry line and its rule
TILE_PANEL_INSET = (u(60), u(20))  # the panel this much smaller on each side (the art keeps its size)

# Saved as JPEG at the best quality that stays under MAX_BYTES.
MAX_BYTES = 1_000_000
JPEG_QUALITY = 92
JPEG_MIN_QUALITY = 75
EXT = ".jpg"

# Art is sized by Pokédex height, on a log scale between these heights (m).
SIZE_SMALL_AT = 0.1
SIZE_FULL_AT = 14.0
SIZE_MIN = 0.08
SIZE_CURVE = 1.6  # >1 keeps small and mid-size Pokémon smaller for longer
SIZE_MAX = 1.25   # >1 lets giants overflow the panel

INK = (33, 33, 33)
GLASS_FILL = 115  # opacity (0-255) of the panel's white
GLASS_DOTS = 40   # opacity (0-255) of its dots

TYPE_COLORS = {
    "normal": "#A8A77A", "fire": "#EE8130", "water": "#6390F0", "electric": "#F7D02C",
    "grass": "#7AC74C", "ice": "#96D9D6", "fighting": "#C22E28", "poison": "#A33EA1",
    "ground": "#E2BF65", "flying": "#A890F0", "psychic": "#F95587", "bug": "#A6B91A",
    "rock": "#B6A136", "ghost": "#735797", "dragon": "#6F35FC", "dark": "#705848",
    "steel": "#B7B7CE", "fairy": "#D685AD",
}

FONT_TEXT = str(ROOT / "fonts/Outfit.ttf")  # variable weight
FONT_MONO = str(ROOT / "fonts/ShareTechMono-Regular.ttf")
FONT_JP = str(ROOT / "fonts/DelaGothicOne-Regular.ttf")
FONT_FALLBACK = FONT_JP  # for characters a font lacks, e.g. ♀/♂ in Outfit

API = "https://pokeapi.co/api/v2"
TIMEOUT = 15
RETRIES = 3

GENERATIONS = {
    1: (1, 151), 2: (152, 251), 3: (252, 386), 4: (387, 493), 5: (494, 649),
    6: (650, 721), 7: (722, 809), 8: (810, 905), 9: (906, 1025),
}
