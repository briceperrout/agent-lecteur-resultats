"""Commandes : python -m lecteur <commande>."""

import argparse
import sys

from lecteur import Alerte


def _analyseur() -> argparse.ArgumentParser:
    a = argparse.ArgumentParser(prog="python -m lecteur")
    commandes = a.add_subparsers(dest="commande", metavar="commande")
    commandes.add_parser("lire", help="lire et noter des communiqués")
    return a


def principal(arguments: list[str] | None = None) -> int:
    analyseur = _analyseur()
    if analyseur.parse_args(arguments).commande is None:
        analyseur.print_help(sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(principal())
    except Alerte as e:
        sys.exit(f"Alerte : {e}")
