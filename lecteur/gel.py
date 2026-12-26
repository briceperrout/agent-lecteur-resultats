"""Gel des règles avant le départ, et réparations autorisées.

Une règle gelée ne change plus : la modifier, c'est créer une nouvelle stratégie. Le code, lui, peut être réparé si toutes
les lectures d'essai, refaites autour des réponses archivées, donnent exactement les mêmes notes.
"""

import csv
import hashlib
import io
import json
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import yaml

from lecteur import Alerte, extraction
from lecteur.essais import lire_tirage
from lecteur.lecture import Lecture, rejouer
from lecteur.sec import recuperer

REGLES = ("gel/regles.yaml", "gel/entreprises.csv", "gel/modele.yaml", "llama.yaml", "contraintes.txt",
          "docs/superpowers/specs/2026-12-26-agent-lecteur-resultats-design.md")
DOSSIER_REGLES = "consigne"
CODE = tuple(f"lecteur/{n}.py" for n in ("sec", "extraction", "consigne", "controle", "modele", "lecture"))
REGISTRE, REPARATIONS = "gel/empreintes.json", "gel/reparations.jsonl"


def _empreinte(chemin: Path) -> str:
    return hashlib.sha256(chemin.read_bytes()).hexdigest()


def _maintenant() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _regles(racine: Path) -> set[str]:
    return set(REGLES) | {f"{DOSSIER_REGLES}/{f.name}" for f in (racine / DOSSIER_REGLES).iterdir() if not f.name.startswith(".")}


def _dernier_lot(racine: Path) -> int:
    lots = [int(f.parent.name.removeprefix("lot-")) for f in racine.glob("essais/lot-*/tirage.csv")]
    if not lots:
        raise Alerte("aucune mesure : il faut un lot d'essai réussi avant le gel")
    return max(lots)


def _verifier_essai(racine: Path, modele: str) -> int:
    lot = _dernier_lot(racine)
    fichier = racine / f"essais/lot-{lot}/mesures.json"
    if not fichier.exists():
        raise Alerte(f"aucune mesure pour le lot {lot}")
    m = json.loads(fichier.read_text(encoding="utf-8"))
    if m["choix"] != modele or not m["modeles"][modele]["reussi"]:
        raise Alerte(f"{modele} n'est pas le modèle retenu par le lot {lot} (choix : {m['choix'] or 'aucun'})")
    return lot


def _verifier_liste(racine: Path) -> None:
    fichier = racine / "gel/entreprises.csv"
    lignes = list(csv.DictReader(io.StringIO(fichier.read_text(encoding="utf-8")))) if fichier.exists() else []
    if not lignes:
        raise Alerte("gel/entreprises.csv : liste d'entreprises absente ou vide")
    for colonne in ("cik", "ticker", "rang_taille"):
        if len({x[colonne] for x in lignes}) != len(lignes):
            raise Alerte(f"gel/entreprises.csv : {colonne} en double dans la liste d'entreprises")


def lire_tailles(tableau: str) -> dict[int | str, float]:
    """Valeurs en bourse du tableau du juge, par numéro SEC et par symbole. Une société peut y porter plusieurs numéros."""
    tailles = {}
    for x in csv.DictReader(io.StringIO(tableau)):
        for cle in (*map(int, x["cik"].split("|")), x["symbole"]):
            tailles[cle] = float(x["cap"])
    return tailles


def composer_liste(constituants: str, tailles: dict[int | str, float]) -> str:
    """Liste à geler, de la plus grosse valeur en bourse à la plus petite. Sans valeur connue : à la fin, par ordre alphabétique."""
    secondaires = {"GOOG", "FOX", "NWS"}  # deuxième classe d'actions d'une société déjà présente
    lignes = [(int(x["CIK"]), x["Symbol"], x["Security"]) for x in csv.DictReader(io.StringIO(constituants)) if x["Symbol"] not in secondaires]
    lignes.sort(key=lambda x: (-tailles.get(x[0], tailles.get(x[1], 0)), x[1]))
    b = io.StringIO()
    w = csv.writer(b, lineterminator="\n")
    w.writerow(["cik", "ticker", "nom", "rang_taille"])
    w.writerows([*x, rang] for rang, x in enumerate(lignes, 1))
    return b.getvalue()


def geler(racine: Path, modele: str) -> None:
    registre = racine / REGISTRE
    if registre.exists():
        raise Alerte(f"{REGISTRE} existe déjà : un gel ne se remplace pas")
    lot = _verifier_essai(racine, modele)
    _verifier_liste(racine)
    modeles = yaml.safe_load((racine / "modeles.yaml").read_text(encoding="utf-8"))
    config = {"nom": modele, **modeles[modele], "reglages": modeles["reglages"]}
    (racine / "gel/modele.yaml").write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
    contenu = {
        "gele_le": _maintenant(), "modele": modele, "lot": lot,
        "regles": {f: _empreinte(racine / f) for f in sorted(_regles(racine))},
        "code": {f: _empreinte(racine / f) for f in CODE},
    }
    registre.write_text(json.dumps(contenu, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _registre(racine: Path) -> dict:
    return json.loads((racine / REGISTRE).read_text(encoding="utf-8"))


def _code_attendu(racine: Path) -> dict[str, str]:
    attendu = dict(_registre(racine)["code"])
    if (f := racine / REPARATIONS).exists():
        for ligne in f.read_text(encoding="utf-8").splitlines():
            attendu |= {nom: x["apres"] for nom, x in json.loads(ligne)["fichiers"].items()}
    return attendu


def _presente(racine: Path, nom: str) -> str | None:
    return _empreinte(racine / nom) if (racine / nom).is_file() else None


def verifier(racine: Path) -> list[str]:
    """Écarts avec le gel. Rien avant le gel."""
    if not (racine / REGISTRE).exists():
        return []
    regles, ecarts = _registre(racine)["regles"], []
    ecarts += [f"règle ajoutée : {f}" for f in sorted(_regles(racine) - regles.keys())]
    for f, valeur in regles.items():
        actuelle = _presente(racine, f)
        if actuelle != valeur:
            ecarts.append(f"règle {'absente' if actuelle is None else 'modifiée'} : {f}")
    ecarts += [f"code modifié sans réparation : {f}" for f, valeur in _code_attendu(racine).items() if _presente(racine, f) != valeur]
    return ecarts


def _rejouer_le_lot(racine: Path, contact: str, telecharger: Callable) -> int:
    g = _registre(racine)
    dossier = racine / f"essais/lot-{g['lot']}"
    textes = {x.communique.cik: extraction.texte(telecharger(x.communique.url, contact)) for x in lire_tirage(dossier / "tirage.csv")}
    lectures = [Lecture.depuis_ligne(x) for x in (dossier / f"lectures-{g['modele']}.jsonl").read_text(encoding="utf-8").splitlines()]
    for x in lectures:
        if ecart := rejouer(x, textes[x.communique.cik]):
            raise Alerte(f"réparation refusée, {ecart} pour {x.communique.ticker} : ce serait une nouvelle stratégie")
    return len(lectures)


def reparer(racine: Path, fichiers: list[str], motif: str, contact: str, telecharger: Callable = recuperer) -> None:
    """Accepter un changement de code qui ne change aucune note. À lancer avec le code déjà modifié."""
    if interdits := sorted(set(fichiers) - set(CODE)):
        raise Alerte(f"règle gelée, un changement crée une nouvelle stratégie : {', '.join(interdits)}")
    attendu = _code_attendu(racine)
    autres = [e for e in verifier(racine) if not any(e.endswith(f" : {f}") for f in fichiers)]
    if autres:
        raise Alerte(f"d'autres écarts restent à expliquer : {', '.join(autres)}")
    n = _rejouer_le_lot(racine, contact, telecharger)
    ligne = {"date": _maintenant(), "motif": motif, "lectures_rejouees": n,
             "fichiers": {f: {"avant": attendu[f], "apres": _empreinte(racine / f)} for f in fichiers}}
    with open(racine / REPARATIONS, "a", encoding="utf-8") as f:
        f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
