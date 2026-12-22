"""Pokémon cards, phone wallpapers and desktop tiles, from PokéAPI.

  python gen.py                  #1
  python gen.py 25 150           specific Pokédex numbers
  python gen.py 1-151            a range
  python gen.py --gen 1-6        whole generations
  python gen.py --force          redo images that already exist
  python gen.py --only tiles     some outputs only: cards, wallpapers, tiles, posters (comma-separated)
  python gen.py --jobs 8         Pokémon rendered in parallel (default 4)
"""
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

from pokedex.config import GENERATIONS
from pokedex.formats import already_done, generate

OUTPUT_NAMES = {"cards", "wallpapers", "tiles", "posters"}


def parse_range(text):
    if "-" in text:
        start, end = text.split("-", 1)
        return list(range(int(start), int(end) + 1))
    return [int(text)]


def parse_args(args):
    opts = {"force": False, "jobs": 4, "only": None}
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
                sys.exit("--only takes: cards, wallpapers, tiles, posters (comma-separated)")
        elif arg == "--force":
            opts["force"] = True
        else:
            ids.extend(parse_range(arg))
    return list(dict.fromkeys(ids)) or [1], opts


def run_one(pid, only, force):
    try:
        return pid, generate(pid, only, force), None
    except Exception as e:  # report it and carry on with the batch
        return pid, [], f"{type(e).__name__}: {e}"


def main():
    ids, opts = parse_args(sys.argv[1:])
    todo = ids if opts["force"] else [i for i in ids if not already_done(i, opts["only"])]
    if len(todo) < len(ids):
        print(f"⏭️  Skipping {len(ids) - len(todo)} already generated (use --force to redo)")

    failed = []
    start = time.time()
    with ProcessPoolExecutor(max_workers=opts["jobs"]) as pool:
        futures = [pool.submit(run_one, pid, opts["only"], opts["force"]) for pid in todo]
        for n, future in enumerate(as_completed(futures), 1):
            pid, log, error = future.result()
            for line in log:
                print(f"[{n}/{len(todo)}] {line}")
            if error:
                failed.append(pid)
                print(f"[{n}/{len(todo)}] ❌ #{pid}: {error}", file=sys.stderr)

    print(f"\nDone in {time.time() - start:.0f}s: {len(todo) - len(failed)} Pokémon generated, {len(failed)} failed.")
    if failed:
        print("Retry the failures with: python gen.py " + " ".join(map(str, sorted(failed))))
        sys.exit(1)


if __name__ == "__main__":
    main()
