"""Essais avant le gel : tirage des communiqués, mesures de fiabilité, choix du modèle.

Les seuils ont été fixés le 26 décembre 2026, avant tout essai (partie 8 de la spec).
"""

import csv
import io
import random
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from itertools import combinations
from pathlib import Path
from statistics import mean

import pandas as pd

from lecteur import Alerte, Panne
from lecteur.consigne import CRITERES, NON_DIT, ORDRES
from lecteur.extraction import empreinte
from lecteur.extraction import texte as extraire
from lecteur.lecture import Lecture
from lecteur.sec import NEW_YORK, Communique, Entreprise, dernier_communique, recuperer

COMMUNIQUES = 20
NOTES_DE_BRICE = 10
SEUILS = {"citations": 0.95, "stabilite": 0.8, "accord": 8}
GRAINE = 20261226
RESERVE = 20  # remplaçantes possibles dans un lot
VUS_AVANT = {320193, 18230}  # Apple et Caterpillar, lues pendant la mise au point


@dataclass(frozen=True)
class Tire:
    communique: Communique
    nom: str
    empreinte: str  # du texte complet, au moment du tirage


def tirer(ciks: list[int], lot: int, deja: set[int], nombre: int = COMMUNIQUES) -> list[int]:
    """Le tirage ne dépend que du numéro du lot. Demander plus d'entreprises donne des remplaçantes, sans changer les premières."""
    restants = sorted(set(ciks) - deja)
    if len(restants) < nombre:
        raise Alerte(f"pas assez d'entreprises pour le lot {lot}")
    random.Random(GRAINE + lot).shuffle(restants)
    return restants[:nombre]


def taux_citations(lectures: list[Lecture]) -> float:
    """Part de citations exactes. Un « NON DIT » bien noté 0 n'est pas une citation ; mal noté, c'est une erreur."""
    citees = [n for x in lectures for n in x.notes if not (n.exacte and n.citation.strip() == NON_DIT)]
    if not citees:
        raise Alerte("aucune citation à vérifier")
    return sum(n.exacte for n in citees) / len(citees)


def stabilite(lectures: list[Lecture]) -> float:
    """Moyenne des dix corrélations de rang entre les cinq lectures des mêmes communiqués."""
    cles = [(x.communique.cik, x.ordre) for x in lectures]
    ciks = {c for c, _ in cles}
    if len(ciks) != COMMUNIQUES or sorted(cles) != sorted((c, o) for c in ciks for o in range(len(ORDRES))):
        raise Alerte(f"il faut {COMMUNIQUES} communiqués lus {len(ORDRES)} fois, sans manque ni doublon")
    t = pd.DataFrame([(*c, x.total) for c, x in zip(cles, lectures, strict=True)], columns=["cik", "ordre", "total"])
    rangs = t.pivot(index="cik", columns="ordre", values="total").rank()
    paires = [rangs[a].corr(rangs[b]) if rangs[a].nunique() > 1 and rangs[b].nunique() > 1 else 0.0 for a, b in combinations(rangs, 2)]
    return float(mean(paires))


def _sens(total: float) -> int:
    return (total > 1) - (total < -1)


def accord(modele: dict[int, float], brice: dict[int, int]) -> int:
    if modele.keys() != brice.keys():
        raise Alerte("les notes de Brice et celles du modèle ne portent pas sur les mêmes entreprises")
    return sum(_sens(modele[c]) == _sens(brice[c]) for c in brice)


def reussi(mesures: dict) -> bool:
    return all(mesures[m] >= seuil for m, seuil in SEUILS.items())


def mesurer(lectures: list[Lecture], brice: dict[int, int]) -> dict:
    officielles = {x.communique.cik: x.total for x in lectures if x.ordre == 0 and x.communique.cik in brice}
    m = {
        "citations": round(taux_citations(lectures), 4),
        "stabilite": round(stabilite(lectures), 4),
        "accord": accord(officielles, brice),
        "secondes": round(mean(x.secondes for x in lectures), 1),
        "coupes": len({x.communique.cik for x in lectures if x.coupe}),
    }
    exactes = {"citations": taux_citations(lectures), "stabilite": stabilite(lectures), "accord": m["accord"]}
    return m | {"reussi": reussi(exactes)}


def choisir(mesures: dict[str, dict]) -> str | None:
    """Parmi les modèles qui passent les trois essais, le plus stable, puis le plus rapide."""
    bons = {n: m for n, m in mesures.items() if m["reussi"]}
    return min(bons, key=lambda n: (-bons[n]["stabilite"], bons[n]["secondes"]), default=None)


def composer(
    liste: list[Entreprise], lot: int, deja: set[int], debut_exclu: date, fin_incluse: date, contact: str,
    chercher: Callable = dernier_communique, telecharger: Callable = recuperer,
) -> tuple[list[Tire], list[str]]:
    """Vingt communiqués lisibles. Une entreprise sans communiqué est remplacée par la suivante du tirage, et c'est noté."""
    par_cik = {e.cik: e for e in liste}
    tires, remplaces = [], []
    for cik in tirer(list(par_cik), lot, deja, COMMUNIQUES + RESERVE):
        e = par_cik[cik]
        try:
            c = chercher(cik, e.ticker, debut_exclu, fin_incluse, contact)
            tires.append(Tire(c, e.nom, empreinte(extraire(telecharger(c.url, contact)))))
        except Panne:
            raise
        except Alerte as a:
            remplaces.append(f"{e.ticker} : {a}")
        if len(tires) == COMMUNIQUES:
            return tires, remplaces
    raise Alerte(f"lot {lot} incomplet : trop d'entreprises sans communiqué lisible")


CHAMPS = ("cik", "ticker", "nom", "accession", "depose_le", "url", "empreinte")


def ecrire_tirage(chemin: Path, tires: list[Tire]) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with open(chemin, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(CHAMPS)
        for x in tires:
            c = x.communique
            w.writerow([c.cik, c.ticker, x.nom, c.accession, c.depose_le.isoformat(), c.url, x.empreinte])


def lire_tirage(chemin: Path) -> list[Tire]:
    with open(chemin, encoding="utf-8", newline="") as f:
        return [
            Tire(Communique(int(x["cik"]), x["ticker"], x["accession"], datetime.fromisoformat(x["depose_le"]).astimezone(NEW_YORK), x["url"]),
                 x["nom"], x["empreinte"])
            for x in csv.DictReader(f)
        ]


def deja_vus(racine: Path, avant_le_lot: int | None = None) -> set[int]:
    """Entreprises déjà lues : elles ne peuvent plus servir à un nouvel essai."""
    vus = set(VUS_AVANT)
    for f in racine.glob("essais/lot-*/tirage.csv"):
        if avant_le_lot is None or int(f.parent.name.removeprefix("lot-")) < avant_le_lot:
            vus |= {x.communique.cik for x in lire_tirage(f)}
    return vus


def feuille(tires: list[Tire]) -> str:
    """Tableau à remplir par Brice, pour les dix premiers communiqués du tirage."""
    b = io.StringIO()
    w = csv.writer(b, lineterminator="\n")
    w.writerow(["cik", "entreprise", "lien", *CRITERES])
    for x in tires[:NOTES_DE_BRICE]:
        w.writerow([x.communique.cik, x.nom, x.communique.url, *[""] * len(CRITERES)])
    return b.getvalue()


def lire_feuille(contenu: str) -> dict[int, int]:
    """Total de Brice par entreprise."""
    totaux = {}
    for x in csv.DictReader(io.StringIO(contenu)):
        for c in CRITERES:
            if (x[c] or "").strip() not in {"-2", "-1", "0", "1", "2", "+1", "+2"}:
                raise Alerte(f"{x['entreprise']} : note absente ou invalide pour {c}")
        totaux[int(x["cik"])] = sum(int(x[c]) for c in CRITERES)
    if len(totaux) != NOTES_DE_BRICE:
        raise Alerte(f"la feuille doit contenir {NOTES_DE_BRICE} communiqués")
    return totaux


def verifier_lot(tires: list[Tire], lectures: list[Lecture]) -> None:
    if {(x.communique.cik, x.empreinte) for x in tires} != {(x.communique.cik, x.empreinte) for x in lectures}:
        raise Alerte("les lectures ne correspondent pas au tirage")


def tableau(mesures: dict[str, dict], choix: str | None) -> str:
    lignes = ["| Modèle | Citations exactes | Stabilité | Accord avec Brice | Temps moyen | Réussi |", "|---|---|---|---|---|---|"]
    lignes += [
        f"| {n} | {m['citations']:.1%} | {m['stabilite']:.2f} | {m['accord']} sur {NOTES_DE_BRICE} | {m['secondes'] / 60:.1f} min | {'oui' if m['reussi'] else 'non'} |"
        for n, m in mesures.items()
    ]
    return "\n".join([*lignes, "", f"Modèle retenu : {choix or 'aucun'}", ""])
