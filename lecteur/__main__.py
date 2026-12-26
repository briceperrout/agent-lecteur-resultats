"""Commandes : python -m lecteur <commande>."""

import argparse
import os
import sys
from datetime import date
from pathlib import Path

from lecteur import RACINE, Alerte, reconnaissance, sec

LISTE_ESSAI = RACINE / "donnees/entreprises_essai.csv"


def _periode(p: argparse.ArgumentParser) -> None:
    p.add_argument("--debut", type=date.fromisoformat, required=True, help="date de départ, exclue")
    p.add_argument("--fin", type=date.fromisoformat, required=True, help="date de fin, incluse")


def _analyseur() -> argparse.ArgumentParser:
    a = argparse.ArgumentParser(prog="python -m lecteur")
    commandes = a.add_subparsers(dest="commande", metavar="commande")
    commandes.add_parser("lire", help="lire et noter des communiqués")
    r = commandes.add_parser("reconnaissance", help="chercher le dernier communiqué de chaque entreprise")
    _periode(r)
    r.add_argument("--exemples", type=Path, help="dossier où garder trois réponses de la SEC")
    return a


def _reconnaissance(a: argparse.Namespace) -> None:
    contact = os.environ.get("SEC_CONTACT", "")
    trouves, alertes = reconnaissance.parcourir(sec.entreprises(LISTE_ESSAI), a.debut, a.fin, contact)
    print(reconnaissance.bilan(trouves, alertes))
    if a.exemples:
        a.exemples.mkdir(parents=True, exist_ok=True)
        for c in trouves[:3]:
            entete = f"{c.url.rsplit('/', 1)[0]}/{c.accession}-index-headers.html"
            (a.exemples / f"{c.ticker}-entete.html").write_bytes(sec.recuperer(entete, contact))
            (a.exemples / f"{c.ticker}-lien.txt").write_text(f"{c.url}\n{c.depose_le.isoformat()}\n", encoding="utf-8")


def principal(arguments: list[str] | None = None) -> int:
    analyseur = _analyseur()
    a = analyseur.parse_args(arguments)
    if a.commande is None:
        analyseur.print_help(sys.stderr)
        return 2
    {"reconnaissance": _reconnaissance}[a.commande](a)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(principal())
    except Alerte as e:
        sys.exit(f"Alerte : {e}")
