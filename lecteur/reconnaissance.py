"""Parcours de toutes les entreprises, pour savoir combien de communiqués se trouvent et pourquoi les autres manquent."""

from collections.abc import Callable
from datetime import date

from lecteur import Alerte
from lecteur.extraction import texte
from lecteur.sec import Communique, Entreprise, dernier_communique, recuperer


def parcourir(
    liste: list[Entreprise], debut_exclu: date, fin_incluse: date, contact: str, chercher: Callable = dernier_communique
) -> tuple[list[Communique], list[str]]:
    trouves, alertes = [], []
    for e in liste:
        try:
            trouves.append(chercher(e.cik, e.ticker, debut_exclu, fin_incluse, contact))
        except Alerte as a:
            alertes.append(str(a))
    return trouves, alertes


def bilan(trouves: list[Communique], alertes: list[str]) -> str:
    n, total = len(trouves), len(trouves) + len(alertes)
    s = "s" if n > 1 else ""
    return "\n".join([f"{n} communiqué{s} trouvé{s} sur {total}, {len(alertes)} alertes", *alertes])


def releve(trouves: list[Communique], contact: str, lire: Callable = recuperer) -> list[str]:
    """Une ligne par communiqué : entreprise, nombre de mots extraits, début du texte ou motif du rejet."""
    lignes = []
    for c in trouves:
        try:
            t = texte(lire(c.url, contact))
            lignes.append(f"{c.ticker}\t{len(t.split())}\t{t[:90]!r}")
        except Alerte as a:
            lignes.append(f"{c.ticker}\t0\t{a}")
    return lignes
