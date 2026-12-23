"""Pokémon cards, phone wallpapers and desktop tiles, from PokéAPI.
Saved to output/<cards|wallpapers|landscapes|tiles>/<light|dark>/ (shinies end in _shiny).

  python gen.py                  #1
  python gen.py 25 150           specific Pokédex numbers
  python gen.py 1-151            a range
  python gen.py --gen 1-6        whole generations
  python gen.py --force          redo images that already exist
  python gen.py --only tiles     some outputs only: cards, wallpapers, landscapes, tiles (comma-separated)
  python gen.py --theme dark     light (default) or dark
  python gen.py --preview dark-38  render the preview set (or given numbers) into previews/dark-38/ with a contact sheet
  python gen.py --jobs 8         Pokémon rendered in parallel (default 4)
"""
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

from pokedex import theme
from pokedex.config import GENERATIONS, PREVIEW_DIR, PREVIEW_IDS
from pokedex.formats import already_done, generate, set_output_root
from pokedex.sheet import contact_sheet, tile_sheet

OUTPUT_NAMES = {"cards", "wallpapers", "landscapes", "tiles"}


def parse_range(text):
    if "-" in text:
        start, end = text.split("-", 1)
        return list(range(int(start), int(end) + 1))
    return [int(text)]


def parse_args(args):
    opts = {"force": False, "jobs": 4, "only": None, "theme": "light", "preview": None}
    ids, rest = [], list(args)

    def value(arg):
        return arg.split("=", 1)[1] if "=" in arg else (rest.pop(0) if rest else "")

    while rest:
        arg = rest.pop(0)
        if arg.startswith("--gen"):
            for g in parse_range(value(arg)):
                if g not in GENERATIONS:
                    sys.exit(f"--gen must be between 1 and {max(GENERATIONS)}")
                ids.extend(range(GENERATIONS[g][0], GENERATIONS[g][1] + 1))
        elif arg.startswith("--jobs"):
            opts["jobs"] = max(1, int(value(arg)))
        elif arg.startswith("--only"):
            opts["only"] = set(value(arg).split(","))
            if not opts["only"] <= OUTPUT_NAMES:
                sys.exit("--only takes: cards, wallpapers, landscapes, tiles (comma-separated)")
        elif arg.startswith("--theme"):
            opts["theme"] = value(arg)
            if opts["theme"] not in theme.THEMES:
                sys.exit("--theme takes: " + ", ".join(theme.THEMES))
        elif arg.startswith("--preview"):
            opts["preview"] = value(arg)
            if not opts["preview"] or "/" in opts["preview"]:
                sys.exit("--preview takes a folder name, e.g. --preview dark-38")
        elif arg == "--force":
            opts["force"] = True
        else:
            ids.extend(parse_range(arg))
    default = PREVIEW_IDS if opts["preview"] else [1]
    return list(dict.fromkeys(ids)) or default, opts


def run_one(pid, only, theme_name, root):
    theme.use(theme_name)
    if root:
        set_output_root(root)
    try:
        return pid, generate(pid, only), None
    except Exception as e:  # report it and carry on with the batch
        return pid, [], f"{type(e).__name__}: {e}"


def main():
    ids, opts = parse_args(sys.argv[1:])
    theme.use(opts["theme"])
    root = PREVIEW_DIR / opts["preview"] if opts["preview"] else None
    if root:
        set_output_root(root)
    todo = ids if opts["force"] else [i for i in ids if not already_done(i)]
    if len(todo) < len(ids):
        print(f"⏭️  Skipping {len(ids) - len(todo)} already generated (use --force to redo)")

    failed = []
    start = time.time()
    with ProcessPoolExecutor(max_workers=opts["jobs"]) as pool:
        futures = [pool.submit(run_one, pid, opts["only"], opts["theme"], root) for pid in todo]
        for n, future in enumerate(as_completed(futures), 1):
            pid, log, error = future.result()
            for line in log:
                print(f"[{n}/{len(todo)}] {line}")
            if error:
                failed.append(pid)
                print(f"[{n}/{len(todo)}] ❌ #{pid}: {error}", file=sys.stderr)

    print(f"\nDone in {time.time() - start:.0f}s: {len(todo) - len(failed)} Pokémon generated, {len(failed)} failed.")
    if root:
        for sheet in (contact_sheet, tile_sheet):
            print(f"🖼️  {sheet(root, opts['theme'], ids).relative_to(root.parent.parent)}")
    if failed:
        print("Retry the failures with: python gen.py " + " ".join(map(str, sorted(failed))))
        sys.exit(1)


if __name__ == "__main__":
    main()
