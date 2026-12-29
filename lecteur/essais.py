"""Essais avant le gel : tirage des communiqués, mesures de fiabilité, choix du modèle.

Les seuils ont été fixés le 26 décembre 2026, avant tout essai (partie 8 de la spec). Le soir même, après l'échec du lot 1 et
avant le lot 2, « même sens au moins 8 fois sur 10 » a été remplacé par une corrélation de classement. L'ancien compte reste affiché.
"""

import csv
import io
import random
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date, datetime
from itertools import combinations
from pathlib import Path
from statistics import mean

import pandas as pd

from lecteur import Alerte, Panne
from lecteur.consigne import CRITERES, NON_DIT, ORDRES, neutraliser
from lecteur.controle import total
from lecteur.extraction import couper, empreinte
from lecteur.extraction import texte as extraire
from lecteur.lecture import Lecture
from lecteur.relecture import choix, relire
from lecteur.sec import NEW_YORK, Communique, Entreprise, dernier_communique, entreprises, recuperer

COMMUNIQUES = 20
NOTES_DE_BRICE = 10
SEUILS = {"citations": 0.95, "stabilite": 0.8, "classement": 0.8, "pertinence": 0.9}
GRAINE = 20261226
REPETITION, GRAINE_REPETITION = 150, 20270111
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


def tirer_repetition(liste: list[Entreprise], deja: set[int]) -> list[Entreprise]:
    """Entreprises de la répétition générale. Elles ne serviront plus à un essai."""
    restantes = sorted((e for e in liste if e.cik not in deja), key=lambda e: e.cik)
    return random.Random(GRAINE_REPETITION).sample(restantes, REPETITION)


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


def classement(modele: dict[int, float], reference: dict[int, int]) -> float:
    """Corrélation de rang entre les totaux du modèle et ceux du correcteur."""
    if modele.keys() != reference.keys():
        raise Alerte("les notes du correcteur et celles du modèle ne portent pas sur les mêmes entreprises")
    a, b = pd.Series(modele).rank(), pd.Series(reference).rank()
    return float(a.corr(b)) if a.nunique() > 1 and b.nunique() > 1 else 0.0


def reussi(mesures: dict) -> bool:
    return all(mesures[m] is not None and mesures[m] >= seuil for m, seuil in SEUILS.items())


def mesurer(lectures: list[Lecture], brice: dict[int, int], pertinence: float | None) -> dict:
    officielles = {x.communique.cik: x.total for x in lectures if x.ordre == 0 and x.communique.cik in brice}
    m = {
        "citations": round(taux_citations(lectures), 4),
        "stabilite": round(stabilite(lectures), 4),
        "classement": round(classement(officielles, brice), 4),
        "pertinence": pertinence,
        "accord": accord(officielles, brice),
        "secondes": round(mean(x.secondes for x in lectures), 1),
        "coupes": len({x.communique.cik for x in lectures if x.coupe}),
        "non_dit": round(mean(n.citation.strip() == NON_DIT for x in lectures for n in x.notes), 3),
    }
    exactes = {"citations": taux_citations(lectures), "stabilite": stabilite(lectures), "classement": classement(officielles, brice), "pertinence": pertinence}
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


def composer_reglage(racine: Path, debut_exclu: date, fin_incluse: date, contact: str,
                     chercher: Callable = dernier_communique, telecharger: Callable = recuperer) -> list[Tire]:
    """Communiqués déjà vus et déjà notés par le correcteur, relus avec le code actuel. Pour la mise au point seulement."""
    vus = {}
    for f in sorted(racine.glob("essais/lot-*/notes_*.csv")):
        for x in lire_tirage(f.parent / "tirage.csv")[:NOTES_DE_BRICE]:
            c = chercher(x.communique.cik, x.communique.ticker, debut_exclu, fin_incluse, contact)
            vus[c.cik] = Tire(c, x.nom, empreinte(extraire(telecharger(c.url, contact))))
    return list(vus.values())


def composer_neuves(racine: Path, debut: int, fin: int, debut_exclu: date, fin_incluse: date, contact: str,
                    chercher: Callable = dernier_communique, telecharger: Callable = recuperer) -> list[Tire]:
    """Communiqués jamais lus, pris aux rangs [debut, fin[ de la répétition : ces entreprises sont déjà exclues des lots d'essai."""
    neuves = []
    for e in entreprises(racine / "repetition/entreprises.csv")[debut:fin]:
        try:
            c = chercher(e.cik, e.ticker, debut_exclu, fin_incluse, contact)
            neuves.append(Tire(c, e.nom, empreinte(extraire(telecharger(c.url, contact)))))
        except Panne:
            raise
        except Alerte:
            continue
    return neuves


def relire_lecture(x: Lecture, texte: str, serveur) -> dict:
    """Avant et après la seconde question. Pour un « non dit », trois passages écartés au plus : assez pour juger, jamais le texte entier."""
    donne, _ = couper(neutraliser(texte), x.donnes, len)
    notes, r = relire(x.notes, donne, serveur)
    proposes = {d.critere: d.passages for d in choix(x.notes, donne)}
    return {
        "cik": x.communique.cik, "ticker": x.communique.ticker, "avant": [asdict(n) for n in x.notes], "apres": [asdict(n) for n in notes],
        "total_avant": x.total, "total": total(notes), "proposes": {c: len(p) for c, p in proposes.items()},
        "ecartes": {n.critere: list(proposes.get(n.critere, ()))[:3] for n in notes if n.citation == NON_DIT},
        "reponse": r.texte if r else "", "secondes": r.secondes if r else 0.0,
    }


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
    fichiers = {int(f.parent.name.removeprefix("lot-")): f for f in racine.glob("essais/lot-*/tirage.csv")}
    if avant_le_lot is not None:
        if manquants := set(range(1, avant_le_lot)) - fichiers.keys():
            raise Alerte(f"le tirage du lot {min(manquants)} manque : sans lui, une entreprise déjà lue pourrait revenir")
        fichiers = {n: f for n, f in fichiers.items() if n < avant_le_lot}
    repetition = racine / "repetition/entreprises.csv"
    vus = VUS_AVANT | ({e.cik for e in entreprises(repetition)} if repetition.exists() else set())
    return vus.union(*({x.communique.cik for x in lire_tirage(f)} for f in fichiers.values()))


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
    contenu = contenu.removeprefix("\ufeff")
    tableau = csv.DictReader(io.StringIO(contenu), delimiter=";" if ";" in contenu.partition("\n")[0] else ",")
    if not {"cik", "entreprise", *CRITERES} <= set(tableau.fieldnames or ()):
        raise Alerte("la feuille n'a pas les bonnes colonnes")
    totaux = {}
    for x in tableau:
        for c in CRITERES:
            if (x[c] or "").strip() not in {"-2", "-1", "0", "1", "2", "+1", "+2"}:
                raise Alerte(f"{x['entreprise']} : note absente ou invalide pour {c}")
        totaux[int(x["cik"])] = sum(int(x[c]) for c in CRITERES)
    if len(totaux) != NOTES_DE_BRICE:
        raise Alerte(f"la feuille doit contenir {NOTES_DE_BRICE} communiqués")
    return totaux


def _lire_lectures(fichier: Path, tires: list[Tire]) -> list[Lecture]:
    lectures = [Lecture.depuis_ligne(x) for x in fichier.read_text(encoding="utf-8").split("\n") if x]
    if not lectures:
        raise Alerte("aucune lecture")
    if {x.modele for x in lectures} != {fichier.stem.removeprefix("lectures-")}:
        raise Alerte("des lectures viennent d'un autre modèle")
    if len({x.conditions for x in lectures}) != 1:
        raise Alerte("les réglages changent d'une lecture à l'autre")
    stabilite(lectures)  # vingt communiqués, cinq lectures chacun
    if {(x.communique, x.empreinte) for x in tires} != {(x.communique, x.empreinte) for x in lectures}:
        raise Alerte("les lectures ne correspondent pas au tirage")
    return lectures


def feuille_notee(dossier: Path) -> Path:
    """La feuille remplie, nommée d'après celui qui a noté : notes_brice.csv, notes_claude.csv."""
    feuilles = sorted(dossier.glob("notes_*.csv"))
    if len(feuilles) != 1:
        raise Alerte(f"il faut une seule feuille de notes dans {dossier.name}, {len(feuilles)} trouvée(s)")
    return feuilles[0]


COLONNES_PERTINENCE = ["cik", "entreprise", "critere", "note", "citation", "raison", "justifie"]


def _citations_a_juger(dossier: Path, modele: str) -> list[list[str]]:
    """Lecture officielle des dix communiqués du correcteur : cinquante notes, chacune avec sa citation."""
    noms = {x.communique.cik: x.nom for x in lire_tirage(dossier / "tirage.csv")[:NOTES_DE_BRICE]}
    lectures = [Lecture.depuis_ligne(x) for x in (dossier / f"lectures-{modele}.jsonl").read_text(encoding="utf-8").split("\n") if x]
    par_cik = {x.communique.cik: x for x in lectures if x.ordre == 0}
    return [[str(cik), nom, n.critere, f"{n.note:+d}", n.citation, n.raison] for cik, nom in noms.items() for n in par_cik[cik].notes]


def feuille_pertinence(dossier: Path, modele: str) -> str:
    b = io.StringIO()
    csv.writer(b, lineterminator="\n").writerows([COLONNES_PERTINENCE, *([*x, ""] for x in _citations_a_juger(dossier, modele))])
    return b.getvalue()


def _pertinence(dossier: Path, correcteur: str, modele: str) -> float | None:
    """Part des citations qui justifient leur note, d'après le correcteur. Rien tant qu'il n'a pas jugé."""
    f = dossier / f"pertinence_{correcteur}-{modele}.csv"
    if not f.exists():
        return None
    lignes = list(csv.reader(io.StringIO(f.read_text(encoding="utf-8"))))[1:]
    if [x[:-1] for x in lignes] != _citations_a_juger(dossier, modele) or not {x[-1] for x in lignes} <= {"oui", "non"}:
        raise Alerte("le jugement de pertinence est incomplet ou porte sur d'autres lectures")
    return sum(x[-1] == "oui" for x in lignes) / len(lignes)


def mesurer_lot(dossier: Path) -> dict:
    """Mesures de chaque modèle et choix. Un modèle dont les lectures sont incomplètes échoue, sans bloquer l'autre."""
    notes = feuille_notee(dossier)
    tires, brice = lire_tirage(dossier / "tirage.csv"), lire_feuille(notes.read_text(encoding="utf-8"))
    mesures = {}
    for f in sorted(dossier.glob("lectures-*.jsonl")):
        try:
            lectures = _lire_lectures(f, tires)
            m = mesurer(lectures, brice, _pertinence(dossier, notes.stem.removeprefix("notes_"), f.stem.removeprefix("lectures-"))) | {"conditions": lectures[0].conditions}
        except Alerte as a:
            m = {"reussi": False, "motif": str(a)}
        mesures[f.stem.removeprefix("lectures-")] = m
    return {"lot": int(dossier.name.removeprefix("lot-")), "seuils": SEUILS, "correcteur": notes.stem.removeprefix("notes_"), "modeles": mesures, "choix": choisir(mesures)}


def tableau(resultat: dict) -> str:
    lignes = [f"| Modèle | Citations exactes | Stabilité | Même classement que {resultat['correcteur'].capitalize()} | Citations pertinentes | Même sens, pour information | Textes coupés | Non dit | Temps moyen | Réussi |", "|---" * 10 + "|"]
    motifs = []
    for n, m in resultat["modeles"].items():
        if "motif" in m:
            lignes.append(f"| {n} |" + " – |" * 8 + " non |")
            motifs.append(f"{n}, essai non valable : {m['motif']}")
            continue
        lignes.append(
            f"| {n} | {m['citations']:.1%} | {m['stabilite']:.2f} | {m['classement']:.2f} | {'à juger' if m['pertinence'] is None else format(m['pertinence'], '.0%')} | {m['accord']} sur {NOTES_DE_BRICE} | {m['coupes']} sur {COMMUNIQUES} "
            f"| {m['non_dit']:.0%} | {m['secondes'] / 60:.0f} min | {'oui' if m['reussi'] else 'non'} |")
    return "\n".join([*lignes, "", *motifs, f"Modèle retenu : {resultat['choix'] or 'aucun'}", ""])
