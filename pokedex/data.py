import time
from io import BytesIO

import requests
from PIL import Image

from .config import API, LANG, RETRIES, TIMEOUT


def http_get(url):
    """GET, retrying connection problems and server errors."""
    for attempt in range(RETRIES):
        try:
            response = requests.get(url, timeout=TIMEOUT)
            response.raise_for_status()
            return response
        except requests.HTTPError as e:
            if e.response is not None and e.response.status_code < 500:
                raise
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
    return " ".join(text.split()).replace("POKéMON", "Pokémon")


def pick(entries, key, langs):
    for lang in langs:
        for e in entries:
            if e["language"]["name"] == lang:
                return e[key]
    return ""


def get_pokemon_data(pokemon_id):
    pokemon = get_json(f"{API}/pokemon/{pokemon_id}")
    species = get_json(pokemon["species"]["url"])

    def entries_in(lang):
        return [
            clean_text(e["flavor_text"])
            for e in species["flavor_text_entries"]
            if e["language"]["name"] == lang
        ]

    entries = entries_in(LANG) or entries_in("en")
    return {
        "name": pick(species["names"], "name", ["en"]).upper() or pokemon["name"].upper(),
        "slug": species["name"],  # species, not form: "deoxys", not "deoxys-normal"
        "name_jp": pick(species["names"], "name", ["ja-hrkt", "ja"]),
        "genus": pick(species["genera"], "genus", [LANG, "en"]),
        "entries": list(dict.fromkeys(reversed(entries))),  # newest first, no repeats
        "types": [t["type"]["name"] for t in sorted(pokemon["types"], key=lambda t: t["slot"])],
        "sprites": pokemon["sprites"],
        "number": species["id"],
        "height_m": pokemon["height"] / 10,
    }


def artwork_url(d, shiny):
    return d["sprites"]["other"]["official-artwork"]["front_shiny" if shiny else "front_default"]
