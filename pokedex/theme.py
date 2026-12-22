import colorsys

from .config import GLASS_DOTS, GLASS_FILL, INK


def _darken(rgb, light=0.35, sat=0.8):
    h, _, s = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    return tuple(round(c * 255) for c in colorsys.hls_to_rgb(h, light, s * sat))


THEMES = {
    "light": {
        "ink": INK,
        "glass": (255, 255, 255, GLASS_FILL),
        "dots": INK + (GLASS_DOTS,),
        "outline": INK + (200,),
        "jp_alpha": 71,
        "name_shadow": 0.3,
        "glow": None,
        "shade": lambda rgb: rgb,
    },
    "dark": {
        "ink": (238, 236, 230),
        "glass": (58, 58, 62, 150),
        "dots": (255, 255, 255, 28),
        "outline": (238, 236, 230, 150),
        "jp_alpha": 40,
        "name_shadow": 0.55,
        "glow": 0.35,
        "shade": _darken,
    },
}

name = "light"
current = THEMES[name]


def use(theme_name):
    global name, current
    name, current = theme_name, THEMES[theme_name]
