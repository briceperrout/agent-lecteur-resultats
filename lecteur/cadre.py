"""Le cadre d'un passage : la vraie version une fois les règles gelées, sinon la répétition. Seules la liste, les dates et le dossier changent."""

import json
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path

import yaml

from lecteur import Alerte
from lecteur.sec import NEW_YORK

VEILLE = timedelta(days=1)


@dataclass(frozen=True)
class Saison:
    decision: date
    lendemain: date  # jour de bourse suivant, si la décision est publiée trop tard
    debut_exclu: date
    fin_incluse: date


@dataclass(frozen=True)
class Cadre:
    officiel: bool
    dossier: Path
    liste: Path
    modele: str
    saisons: tuple[Saison, ...]
    nombre: int
    minimum: int
    heure_limite: time


def _saisons(decisions: list[date], lendemains: list[date], depuis: date) -> tuple[Saison, ...]:
    if len(decisions) != len(lendemains) or any(l <= d for d, l in zip(decisions, lendemains)):
        raise Alerte("règles : chaque décision doit avoir un lendemain de bourse, placé après elle")
    if [depuis, *decisions] != sorted({depuis, *decisions}):
        raise Alerte("règles : les décisions doivent se suivre, après le départ")
    debuts = [depuis, *(d - VEILLE for d in decisions[:-1])]
    return tuple(Saison(d, l, debut, d - VEILLE) for d, l, debut in zip(decisions, lendemains, debuts, strict=True))


def cadre(racine: Path) -> Cadre | None:
    registre = racine / "gel/empreintes.json"
    officiel = registre.exists()
    fichier = racine / ("gel/regles.yaml" if officiel else "repetition/regles.yaml")
    if not officiel and not fichier.exists():
        return None
    r = yaml.safe_load(fichier.read_text(encoding="utf-8"))
    if officiel:
        depuis = datetime.fromisoformat(json.loads(registre.read_text(encoding="utf-8"))["gele_le"]).astimezone(NEW_YORK).date()
        modele = yaml.safe_load((racine / "gel/modele.yaml").read_text(encoding="utf-8"))["nom"]
    else:
        depuis, modele = r["depuis"], r["modele"]
    return Cadre(
        officiel=officiel, dossier=racine / ("resultats" if officiel else "repetition"), liste=fichier.parent / "entreprises.csv", modele=modele,
        saisons=_saisons(r["decisions"], r["lendemains"], depuis), nombre=r["portefeuille"]["nombre"], minimum=r["minimum_notees"],
        heure_limite=time.fromisoformat(r["decision_manquee"]["heure_limite"]),
    )


def saison_ouverte(c: Cadre, jour: date) -> Saison | None:
    """Saison des communiqués déposés jusqu'à la veille de ce jour. La nuit de la décision lui appartient encore."""
    return next((s for s in c.saisons if s.debut_exclu < jour <= s.decision), None)
