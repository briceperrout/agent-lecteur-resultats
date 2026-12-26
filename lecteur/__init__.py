"""Un modèle de langage figé lit les communiqués de résultats du S&P 500 et les note."""

from pathlib import Path

import yaml

RACINE = Path(__file__).resolve().parent.parent


class Alerte(Exception):
    """Donnée absente ou rejetée. Elle est signalée, jamais remplacée par une valeur inventée."""


class Panne(Alerte):
    """Problème technique passager : la même demande peut réussir plus tard. L'entreprise n'est pas écartée pour autant."""


def _modeles() -> dict:
    return yaml.safe_load((RACINE / "modeles.yaml").read_text(encoding="utf-8"))


def reglages() -> dict:
    return _modeles()["reglages"]


def modele_config(nom: str) -> dict:
    modeles = {n: c for n, c in _modeles().items() if n != "reglages"}
    if nom not in modeles:
        raise Alerte(f"modèle inconnu : {nom} (choix : {', '.join(modeles)})")
    return modeles[nom]
