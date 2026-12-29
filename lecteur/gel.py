"""Gel des règles avant le départ, et réparations autorisées.

Une règle gelée ne change plus : la modifier, c'est créer une nouvelle stratégie. Le code, lui, peut être réparé si toutes
les lectures d'essai, refaites autour des réponses archivées, donnent exactement les mêmes notes.
"""

import csv
import hashlib
import io
import json
from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime, timezone
from pathlib import Path

import yaml

from lecteur import Alerte, decision, extraction, registre, temoin
from lecteur.cadre import cadre, saisons
from lecteur.essais import feuille_notee, lire_tirage, mesurer_lot
from lecteur.lecture import Lecture, rejouer
from lecteur.modele import conditions
from lecteur.sec import NEW_YORK, dernier_communique, recuperer

SPEC = "docs/superpowers/specs/2026-12-26-agent-lecteur-resultats-design.md"
REGLES = ("gel/regles.yaml", "gel/entreprises.csv", "gel/modele.yaml", "llama.yaml", "contraintes.txt", SPEC)
DOSSIER_REGLES = "consigne"
CODE = tuple(f"lecteur/{n}.py" for n in ("__init__", "sec", "extraction", "reperes", "consigne", "controle", "modele", "relecture", "lecture"))
CODE_DECISION = tuple(f"lecteur/{n}.py" for n in ("cadre", "registre", "passage", "machine", "decision", "temoin"))  # ne change aucune note : pas de nouveau lot à refaire
PARLE_AU_MODELE = {f"lecteur/{n}.py" for n in ("__init__", "modele", "lecture")}  # refaire les notes sans le modèle n'y suffit pas
REGISTRE, REPARATIONS = "gel/empreintes.json", "gel/reparations.jsonl"
ENTREPRISES_MINIMUM = 200


def _empreinte(chemin: Path) -> str:
    return hashlib.sha256(chemin.read_bytes()).hexdigest()


def _maintenant() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _consignes(racine: Path) -> set[str]:
    return {f"{DOSSIER_REGLES}/{f.name}" for f in (racine / DOSSIER_REGLES).iterdir() if not f.name.startswith(".")}


def _regles(racine: Path) -> set[str]:
    return set(REGLES) | _consignes(racine)


def etat(racine: Path) -> dict[str, str]:
    """Empreinte de tout ce qui décide d'une note. Enregistrée au tirage, comparée au moment du gel."""
    return {f: _empreinte(racine / f) for f in sorted({"modeles.yaml", "llama.yaml", "contraintes.txt", *CODE} | _consignes(racine))}


def ecrire_etat(racine: Path, dossier: Path, debut_exclu: date, fin_incluse: date) -> None:
    contenu = {"debut_exclu": debut_exclu.isoformat(), "fin_incluse": fin_incluse.isoformat(), "fichiers": etat(racine)}
    (dossier / "etat.json").write_text(json.dumps(contenu, indent=2) + "\n", encoding="utf-8")


def _pieces(racine: Path, lot: int, modele: str) -> list[str]:
    notes = feuille_notee(racine / f"essais/lot-{lot}").name
    pertinence = f"{notes.removesuffix('.csv').replace('notes_', 'pertinence_')}-{modele}.csv"
    return [f"essais/lot-{lot}/{n}" for n in ("tirage.csv", "etat.json", f"lectures-{modele}.jsonl", notes, pertinence, "mesures.json")]


def _dernier_lot(racine: Path) -> int:
    lots = [int(f.parent.name.removeprefix("lot-")) for f in racine.glob("essais/lot-*/tirage.csv")]
    if not lots:
        raise Alerte("aucune mesure : il faut un lot d'essai réussi avant le gel")
    return max(lots)


def _verifier_essai(racine: Path, modele: str) -> int:
    lot = _dernier_lot(racine)
    dossier = racine / f"essais/lot-{lot}"
    if not (dossier / "mesures.json").exists():
        raise Alerte(f"aucune mesure pour le lot {lot}")
    m = json.loads((dossier / "mesures.json").read_text(encoding="utf-8"))
    if m != mesurer_lot(dossier):
        raise Alerte(f"les mesures du lot {lot} ne correspondent plus à ses lectures : relance « mesurer »")
    if m["choix"] != modele:
        raise Alerte(f"{modele} n'est pas le modèle retenu par le lot {lot} (choix : {m['choix'] or 'aucun'})")
    avant, maintenant = json.loads((dossier / "etat.json").read_text(encoding="utf-8"))["fichiers"], etat(racine)
    if changes := sorted(f for f in avant.keys() | maintenant.keys() if avant.get(f) != maintenant.get(f)):
        raise Alerte(f"changé depuis l'essai, il faut un nouveau lot : {', '.join(changes)}")
    if m["modeles"][modele]["conditions"] != conditions(modele):
        raise Alerte("les lectures d'essai n'ont pas été faites avec les réglages à geler")
    return lot


def _verifier_liste(racine: Path) -> None:
    fichier = racine / "gel/entreprises.csv"
    lignes = list(csv.DictReader(io.StringIO(fichier.read_text(encoding="utf-8")))) if fichier.exists() else []
    if len(lignes) < ENTREPRISES_MINIMUM:
        raise Alerte(f"gel/entreprises.csv : {len(lignes)} entreprises, il en faut au moins {ENTREPRISES_MINIMUM}")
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


def composer_liste(constituants: str, tailles: dict[int | str, float]) -> tuple[str, list[str]]:
    """Liste à geler, de la plus grosse valeur en bourse à la plus petite, et symboles sans valeur connue.

    Ces derniers passent à la fin, par ordre alphabétique : le rang ne sert qu'à départager des totaux égaux.
    """
    secondaires = {"GOOG", "FOX", "NWS"}  # deuxième classe d'actions d'une société déjà présente
    lignes = [(int(x["CIK"]), x["Symbol"], x["Security"]) for x in csv.DictReader(io.StringIO(constituants)) if x["Symbol"] not in secondaires]
    def taille(x: tuple) -> float:
        return tailles.get(x[0], tailles.get(x[1], 0))

    lignes.sort(key=lambda x: (-taille(x), x[1]))
    b = io.StringIO()
    w = csv.writer(b, lineterminator="\n")
    w.writerow(["cik", "ticker", "nom", "rang_taille"])
    w.writerows([*x, rang] for rang, x in enumerate(lignes, 1))
    return b.getvalue(), [x[1] for x in lignes if not taille(x)]


def geler(racine: Path, modele: str) -> None:
    fichier = racine / REGISTRE
    if fichier.exists():
        raise Alerte(f"{REGISTRE} existe déjà : un gel ne se remplace pas")
    lot = _verifier_essai(racine, modele)
    _verifier_liste(racine)
    gele_le, regles = _maintenant(), yaml.safe_load((racine / "gel/regles.yaml").read_text(encoding="utf-8"))
    saisons(regles["decisions"], regles["lendemains"], datetime.fromisoformat(gele_le).astimezone(NEW_YORK).date())
    modeles = yaml.safe_load((racine / "modeles.yaml").read_text(encoding="utf-8"))
    config = {"nom": modele, **modeles[modele], "reglages": modeles["reglages"]}
    (racine / "gel/modele.yaml").write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
    contenu = {
        "gele_le": gele_le, "modele": modele, "lot": lot, "temoin": temoin.jouer(regles),
        "regles": {f: _empreinte(racine / f) for f in sorted(_regles(racine))},
        "code": {f: _empreinte(racine / f) for f in CODE + CODE_DECISION},
        "essai": {f: _empreinte(racine / f) for f in _pieces(racine, lot, modele)},
    }
    fichier.write_text(json.dumps(contenu, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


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
    registre = _registre(racine)
    regles, ecarts = registre["regles"], []
    ecarts += [f"règle ajoutée : {f}" for f in sorted(_regles(racine) - regles.keys())]
    for f, valeur in regles.items():
        actuelle = _presente(racine, f)
        if actuelle != valeur:
            ecarts.append(f"règle {'absente' if actuelle is None else 'modifiée'} : {f}")
    ecarts += [f"essai modifié : {f}" for f, valeur in registre["essai"].items() if _presente(racine, f) != valeur]
    ecarts += [f"code modifié sans réparation : {f}" for f, valeur in _code_attendu(racine).items() if _presente(racine, f) != valeur]
    return ecarts


def _refus(ecart: str, ticker: str) -> Alerte:
    return Alerte(f"réparation refusée, {ecart} pour {ticker} : ce serait une nouvelle stratégie")


def _lectures(fichier: Path) -> list[Lecture]:
    return [Lecture.depuis_ligne(x) for x in fichier.read_text(encoding="utf-8").split("\n") if x]


def _rejouer_le_lot(racine: Path, lectures: list[Lecture], contact: str, telecharger: Callable, chercher: Callable) -> None:
    """Refaire le choix du document, l'extraction, la question et les notes des cent lectures d'essai."""
    dossier = racine / f"essais/lot-{_registre(racine)['lot']}"
    periode = json.loads((dossier / "etat.json").read_text(encoding="utf-8"))
    debut, fin = date.fromisoformat(periode["debut_exclu"]), date.fromisoformat(periode["fin_incluse"])
    textes = {}
    for x in lire_tirage(dossier / "tirage.csv"):
        c = x.communique
        if chercher(c.cik, c.ticker, debut, fin, contact) != c:
            raise _refus("le document choisi a changé", c.ticker)
        textes[c.cik] = extraction.texte(telecharger(c.url, contact))
    for x in lectures:
        if ecart := rejouer(x, textes[x.communique.cik]):
            raise _refus(ecart, x.communique.ticker)


def _comparer_les_relectures(archivees: list[Lecture], fichier: Path | None) -> None:
    """Le code qui parle au modèle doit obtenir de lui exactement les mêmes réponses."""
    nouvelles = _lectures(fichier) if fichier else []
    if len({x.communique.cik for x in nouvelles}) < 2:
        raise Alerte("ce fichier parle au modèle : il faut de vraies relectures d'au moins deux communiqués du lot gelé (--relectures)")
    par_cle = {(x.communique, x.ordre): replace(x, secondes=0) for x in archivees}
    for x in nouvelles:
        if par_cle.get((x.communique, x.ordre)) != replace(x, secondes=0):
            raise _refus("autre réponse ou autres réglages", x.communique.ticker)


def _symbole_archive(d: dict, ticker: str) -> str | None:
    return None if ticker in d["sorties"] else d["renommees"].get(ticker, ticker)


def _recalculer_les_decisions(racine: Path) -> int:
    """Refaire chaque décision publiée depuis les lectures archivées. Les places boursières sont celles constatées ce jour-là."""
    if temoin.jouer(yaml.safe_load((racine / "gel/regles.yaml").read_text(encoding="utf-8"))) != _registre(racine)["temoin"]:
        raise _refus("autre comportement", "le cas témoin")
    c = cadre(racine)
    faites, publiees = registre.decisions(c), registre.lignes(c.dossier / "positions.csv")[1:]
    refaites = []
    for s in c.saisons:
        if (d := faites.get(s.decision)) is None:
            continue
        execution = d["execution"] and date.fromisoformat(d["execution"])
        r = decision.composer(c, s, execution, lambda x: _symbole_archive(d, x.communique.ticker))
        if r["notes"] != (registre.dossier_de(c, s) / "notes.csv").read_text(encoding="utf-8"):
            raise _refus("notes différentes", f"la décision du {s.decision}")
        if any(r[k] != d[k] for k in ("etat", "notees", "ecartees", "muettes", "sorties", "renommees")):
            raise _refus("résultat différent", f"la décision du {s.decision}")
        refaites += r["positions"]
    if refaites != publiees:
        raise _refus("positions différentes", "une décision publiée")
    return len(faites)


def reparer(
    racine: Path, fichiers: list[str], motif: str, contact: str, relectures: Path | None = None,
    telecharger: Callable = recuperer, chercher: Callable = dernier_communique,
) -> None:
    """Accepter un changement de code qui ne change aucune note. À lancer avec le code déjà modifié."""
    if interdits := sorted(set(fichiers) - set(CODE + CODE_DECISION)):
        raise Alerte(f"règle gelée, un changement crée une nouvelle stratégie : {', '.join(interdits)}")
    gele, attendu = _registre(racine), _code_attendu(racine)
    autres = [e for e in verifier(racine) if not any(e.endswith(f" : {f}") for f in fichiers)]
    if autres:
        raise Alerte(f"d'autres écarts restent à expliquer : {', '.join(autres)}")
    lectures = []
    if set(CODE) & set(fichiers):
        lectures = _lectures(racine / f"essais/lot-{gele['lot']}/lectures-{gele['modele']}.jsonl")
        if PARLE_AU_MODELE & set(fichiers):
            _comparer_les_relectures(lectures, relectures)
        _rejouer_le_lot(racine, lectures, contact, telecharger, chercher)
    decisions = _recalculer_les_decisions(racine)
    ligne = {"date": _maintenant(), "motif": motif, "lectures_rejouees": len(lectures), "decisions_recalculees": decisions,
             "fichiers": {f: {"avant": attendu[f], "apres": _empreinte(racine / f)} for f in fichiers}}
    with open(racine / REPARATIONS, "a", encoding="utf-8") as f:
        f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
