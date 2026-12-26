#!/usr/bin/env python3
# check-static-ai.py — Vérifie l'absence de tabulations et l'équilibre des accolades Jinja2 sur des fichiers donnés.
# Généré par : Antigravity
# Licence : CC-BY-SA 4.0

import pathlib
import sys


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: check-static-ai.py <fichier> [...]", file=sys.stderr)
        return 1
    for arg in sys.argv[1:]:
        p = pathlib.Path(arg)
        txt = p.read_text(encoding="utf-8")
        if "\t" in txt:
            raise SystemExit(f"TAB détectée dans {p}")
        if txt.count("{{") != txt.count("}}"):
            raise SystemExit(f"Accolades {{ }} déséquilibrées dans {p}")
        if txt.count("{%") != txt.count("%}"):
            raise SystemExit(f"Balises {{% %}} déséquilibrées dans {p}")
    print(f"Checks statiques OK ({len(sys.argv) - 1} fichiers)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
