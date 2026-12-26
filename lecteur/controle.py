"""Contrôle d'une réponse : format, citations présentes dans le texte, conversion des notes."""

import json
import re
from dataclasses import dataclass

from lecteur import Alerte
from lecteur.consigne import CITATION_MAX, CRITERES, NON_DIT

MOTS_MINIMUM = 5
NEUTRE = 3  # note interne de 1 à 5 qui vaut 0 dans la grille
EQUIVALENTS = str.maketrans(
    dict.fromkeys("“”„‟«»‘’‚‛`´′″\"'", '"') | dict.fromkeys("‐‑‒–—―−", "-") | {"\u200b": "", "\ufeff": "", "\u00ad": ""}
)


@dataclass(frozen=True)
class Note:
    critere: str
    note: int  # de -2 à +2
    esperance: float  # moyenne des notes possibles, pondérée par leur probabilité
    citation: str
    raison: str
    exacte: bool


def _normaliser(texte: str) -> str:
    """Seuls les espaces, les guillemets et les tirets peuvent différer."""
    return re.sub(r"\s+", " ", texte.translate(EQUIVALENTS)).strip()


def _presente(citation: str, texte_normalise: str) -> bool:
    c = _normaliser(citation)
    if len([m for m in c.split() if re.search(r"\w", m)]) < MOTS_MINIMUM:
        return False
    debut = r"(?<!\w)" if re.match(r"\w", c) else ""
    if re.match(r"\d", c):
        debut += r"(?<!\d[.,])(?<![$€£(-])"  # ni « 234 » dans « 1,234 », ni « 5 % » dans « -5 % »
    arretee = len(citation) >= CITATION_MAX  # le format a coupé la citation : son dernier mot peut être incomplet
    fin = r"(?!\w)" if re.search(r"\w$", c) and not arretee else ""
    if re.search(r"\d$", c) and not arretee:
        fin += r"(?![.,]\d|\s?%)"
    return re.search(debut + re.escape(c) + fin, texte_normalise) is not None


def _esperance(critere: str, probabilites: dict[int, float]) -> float:
    masse = sum(probabilites.values())
    if masse <= 0:
        raise Alerte(f"probabilité absente pour {critere}")
    return sum((n - NEUTRE) * p for n, p in probabilites.items()) / masse


def _lire(reponse: str, ordre: tuple[str, ...]) -> list[dict]:
    try:
        lignes = json.loads(reponse)
        if [x["critere"] for x in lignes] != list(ordre):
            raise ValueError
        if not all(type(x["note"]) is int and 1 <= x["note"] <= 5 and isinstance(x["citation"], str) for x in lignes):
            raise ValueError
        json.dumps(lignes, ensure_ascii=False).encode("utf-8")  # caractère isolé, impossible à enregistrer
    except (ValueError, KeyError, TypeError):
        raise Alerte("réponse mal formée ou incomplète") from None
    return lignes


def controler(reponse: str, probabilites: dict[str, dict[int, float]], texte: str, ordre: tuple[str, ...]) -> list[Note]:
    """`texte` est exactement celui que le modèle a reçu. Une citation fausse est signalée, pas corrigée."""
    source, notes = _normaliser(texte), []
    for x in _lire(reponse, ordre):
        critere, citation, note = x["critere"], x["citation"], x["note"]
        esperance = _esperance(critere, probabilites.get(critere, {}))
        if citation.strip() == NON_DIT:
            exacte, esperance = note == NEUTRE, 0.0
        else:
            exacte = _presente(citation, source)
        notes.append(Note(critere, note - NEUTRE, esperance, citation, str(x.get("raison", "")), exacte))
    return notes


def total(notes: list[Note]) -> float:
    if sorted(n.critere for n in notes) != sorted(CRITERES):
        raise Alerte("total impossible : il manque un critère")
    return round(sum(n.esperance for n in notes), 6)
