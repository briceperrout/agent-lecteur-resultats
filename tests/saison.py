"""Un cadre officiel et des lectures fabriquées, sans réseau ni modèle."""
import json
from datetime import datetime
from pathlib import Path

from lecteur import RACINE
from lecteur.cadre import cadre
from lecteur.consigne import CRITERES
from lecteur.controle import Note
from lecteur.lecture import Lecture
from lecteur.sec import NEW_YORK, Communique

CONTACT = "personne@exemple.test"
CONDITIONS = "c" * 64


def ny(*x):
    return datetime(*x, tzinfo=NEW_YORK)


NUIT = ny(2027, 4, 21, 1, 17)


def communique(cik, jour="2027-04-20", ticker=None):
    return Communique(cik, ticker or f"T{cik}", f"{cik}-{jour}", datetime.fromisoformat(f"{jour}T16:05:00").replace(tzinfo=NEW_YORK), f"https://x/{cik}/{jour}")


def lue(cik, jour="2027-04-20", total=1.0, ticker=None, conditions=CONDITIONS, exacte=True):
    notes = [Note(c, 0, total if c == CRITERES[0] else 0.0, "Orders increased 22 percent compared", "r", exacte) for c in CRITERES]
    return Lecture(communique(cik, jour, ticker), "gemma", 0, "e" * 64, False, 10, conditions, "q" * 64, notes, total, "[]", [{3: 1.0}] * 5, 60.0)


def journal(c, recherche, restants=0):
    from lecteur.registre import ajouter
    ligne = {"date": recherche.date().isoformat(), "recherche": recherche.isoformat(), "restants": restants}
    ajouter(c.dossier / "journal.jsonl", [json.dumps(ligne)], CONTACT)


def projet(racine: Path, nombre=500, gele_le="2027-04-09T16:00:00+00:00"):
    (racine / "gel").mkdir(exist_ok=True)
    (racine / "gel/regles.yaml").write_text((RACINE / "gel/regles.yaml").read_text())
    (racine / "gel/modele.yaml").write_text("nom: gemma\nreglages: {}\n")
    (racine / "gel/empreintes.json").write_text(json.dumps({"gele_le": gele_le}))
    (racine / "gel/entreprises.csv").write_text("cik,ticker,nom,rang_taille\n" + "".join(f"{i},T{i},N{i},{i}\n" for i in range(1, nombre + 1)))
    return cadre(racine)
