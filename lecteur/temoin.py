"""Petit cas inventé, rejoué au gel puis à chaque réparation. Il garde le code de décision identique avant même la première vraie décision."""

import csv
import json
import tempfile
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path

from lecteur import Panne
from lecteur.cadre import Cadre, saisons
from lecteur.consigne import CRITERES
from lecteur.controle import Note
from lecteur.decision import composer, quand
from lecteur.lecture import Lecture
from lecteur.passage import chercher
from lecteur.registre import Refus, ajouter, dossier_de, empreinte, ligne_lecture, ligne_refus
from lecteur.sec import NEW_YORK, Communique, PasEncore


def _depot(cik: int, jour: int, mois: int = 4) -> Communique:
    return Communique(cik, f"T{cik}", f"{cik}-{mois}-{jour}", datetime(2027, mois, jour, 16, 5, tzinfo=NEW_YORK), f"https://x/{cik}")


def _lecture(depot: Communique, total: float) -> Lecture:
    notes = [Note(k, (depot.cik + i) % 5 - 2, 0.0, "", "", True) for i, k in enumerate(CRITERES)]
    return Lecture(depot, "m", 0, "e", False, 1, "c", "q", notes, total, "", [], 1.0)


def jouer(regles: dict) -> str:
    """Empreinte de tout ce que le code de décision produit sur ce cas, avec les vraies dates et la vraie heure limite."""
    with tempfile.TemporaryDirectory() as t:
        racine = Path(t)
        suite = saisons(regles["decisions"], regles["lendemains"], date(2027, 4, 9))
        c = Cadre(True, racine / "a", racine / "liste.csv", "m", suite, regles["portefeuille"]["nombre"], 30, datetime.strptime(regles["decision_manquee"]["heure_limite"], "%H:%M").time())
        with open(c.liste, "w", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows([["cik", "ticker", "nom", "rang_taille"], *([i, f"T{i}", "N", 61 - i] for i in range(1, 61))])
        s1, s2 = suite[:2]
        # Totaux proches ou égaux, une deuxième publication, un refus simple plus récent, une entreprise écartée, une saison trop vide.
        lectures = [_lecture(_depot(i, 12 + i % 15), (i % 9) + (i % 4) / 300) for i in range(1, 41)] + [_lecture(_depot(7, 30), -3.0)]
        ajouter(dossier_de(c, s1) / "lectures.jsonl", [ligne_lecture(x) for x in lectures], "")
        refus = [Refus(8, "T8", "r8", _depot(8, 29).depose_le, "m", False), Refus(9, "T9", "r9", _depot(9, 11).depose_le, "m", True)]
        ajouter(dossier_de(c, s1) / "refus.jsonl", [ligne_refus(x) for x in refus], "")
        ajouter(dossier_de(c, s2) / "lectures.jsonl", [ligne_lecture(_lecture(_depot(i, 10, 7), 1.0)) for i in range(1, 6)], "")

        def symbole(x: Lecture) -> str | None:
            return {17: None, 26: "NOUVEAU"}.get(x.communique.cik, x.communique.ticker)

        def trouver(cik: int, ticker: str, debut: date, fin: date, contact: str) -> Communique:
            if cik % 11 == 0:
                raise Panne("p")
            if cik % 7 == 0:
                raise PasEncore("p")
            return replace(_depot(cik, 12 + cik % 15), url=f"{debut}/{fin}")

        produits = [composer(c, s, execution, symbole) for s, execution in ((s1, s1.decision), (s1, s1.lendemain), (s1, None), (s2, s2.decision), (s2, None))]
        produits += [json.loads(chercher(c, datetime(2027, m, j, h, 17, tzinfo=NEW_YORK), "", trouver).en_json())
                     for m, j, h in ((4, 9, 1), (4, 21, 1), (5, 28, 1), (5, 28, 11), (5, 29, 1), (6, 1, 16))]
        heures = [datetime(2027, m, j, h, 30, tzinfo=NEW_YORK) for m, j in ((5, 27), (5, 28), (5, 30), (6, 1)) for h in (1, 6, 9, 10, 15)]
        produits += [str(quand(s1, x, r, n, c.heure_limite)) for x in heures for r in (None, heures[5], heures[6]) for n in (0, 2)]
        return empreinte(json.dumps(produits, ensure_ascii=False, sort_keys=True))
