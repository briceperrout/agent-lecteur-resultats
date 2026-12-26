"""Commandes : python -m lecteur <commande>."""

import argparse
import os
import sys
from datetime import date
from pathlib import Path

from lecteur import RACINE, Alerte, Panne, extraction, lecture, modele, reconnaissance, reglages, sec

CACHE = RACINE / "cache"
LISTE_ESSAI = RACINE / "donnees/entreprises_essai.csv"


def _periode(p: argparse.ArgumentParser) -> None:
    p.add_argument("--debut", type=date.fromisoformat, required=True, help="date de départ, exclue")
    p.add_argument("--fin", type=date.fromisoformat, required=True, help="date de fin, incluse")


def _analyseur() -> argparse.ArgumentParser:
    a = argparse.ArgumentParser(prog="python -m lecteur")
    commandes = a.add_subparsers(dest="commande", metavar="commande")
    li = commandes.add_parser("lire", help="lire et noter des communiqués")
    _periode(li)
    li.add_argument("--modele", required=True)
    li.add_argument("--cik", type=int, nargs="+", required=True)
    li.add_argument("--ordres", type=int, nargs="+", help="lectures d'essai, une par ordre des critères ; sinon, lecture officielle")
    li.add_argument("--sortie", type=Path, required=True)
    li.add_argument("--processeur", help="remplace celui de llama.yaml")
    r = commandes.add_parser("reconnaissance", help="chercher le dernier communiqué de chaque entreprise")
    _periode(r)
    r.add_argument("--textes", action="store_true", help="extraire aussi chaque texte et compter ses mots")
    return a


def _reconnaissance(a: argparse.Namespace) -> None:
    contact = os.environ.get("SEC_CONTACT", "")
    trouves, alertes = reconnaissance.parcourir(sec.entreprises(LISTE_ESSAI), a.debut, a.fin, contact)
    print(reconnaissance.bilan(trouves, alertes))
    if a.textes:
        print(*reconnaissance.releve(trouves, contact), sep="\n")


def _lire(a: argparse.Namespace) -> None:
    contact = os.environ.get("SEC_CONTACT", "")
    tickers = {e.cik: e.ticker for e in sec.entreprises(LISTE_ESSAI)}
    lectures, alertes = [], []
    with modele.Serveur(modele.obtenir(a.modele, CACHE), reglages(), modele.programme(CACHE, a.processeur)) as serveur:
        for cik in a.cik:
            ticker = tickers[cik]
            try:
                c = sec.dernier_communique(cik, ticker, a.debut, a.fin, contact)
                texte = extraction.texte(sec.recuperer(c.url, contact))
            except Panne:
                raise
            except Alerte as e:
                alertes.append(f"{ticker} : {e}")
                continue
            for ordre in a.ordres if a.ordres is not None else [None]:
                try:
                    lectures.append(lecture.lire_officiel(c, texte, serveur, a.modele) if ordre is None
                                    else lecture.lire(c, texte, serveur, a.modele, ordre))
                    print(f"{ticker} : {lectures[-1].secondes} s", flush=True)
                except Panne:
                    raise
                except Alerte as e:
                    alertes.append(f"{ticker}{'' if ordre is None else f' ordre {ordre + 1}'} : {e}")
    a.sortie.parent.mkdir(parents=True, exist_ok=True)
    a.sortie.write_text("".join(x.en_ligne() + "\n" for x in lectures), encoding="utf-8")
    a.sortie.with_suffix(".alertes.txt").write_text("".join(x + "\n" for x in alertes), encoding="utf-8")
    print(f"{len(lectures)} lecture(s), {len(alertes)} alerte(s)")


def principal(arguments: list[str] | None = None) -> int:
    analyseur = _analyseur()
    a = analyseur.parse_args(arguments)
    if a.commande is None:
        analyseur.print_help(sys.stderr)
        return 2
    {"reconnaissance": _reconnaissance, "lire": _lire}[a.commande](a)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(principal())
    except Alerte as e:
        sys.exit(f"Alerte : {e}")
