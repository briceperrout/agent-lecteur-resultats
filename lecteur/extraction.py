"""Du communiqué HTML au texte donné au modèle. Ces règles sont gelées : elles décident de ce que le modèle voit."""

import hashlib
import re
from collections.abc import Callable

from bs4 import BeautifulSoup, NavigableString, Tag

from lecteur import Alerte

MOTS_MINIMUM = 150
MOTS_CELLULE = 60  # au-delà, la cellule sert à la mise en page : ses paragraphes restent séparés
BLOCS = {"address", "article", "blockquote", "body", "center", "dd", "div", "dl", "dt", "footer", "h1", "h2", "h3", "h4", "h5", "h6",
         "header", "hr", "li", "ol", "p", "pre", "section", "table", "tbody", "tfoot", "thead", "title", "tr", "ul"}
INVISIBLES = ["script", "style", "head", "noscript", "ix:header"]
CACHE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.I)
_APPEL = r"[(\[]?(?:\d\d?|[A-Za-z]|[*†‡§]+)[)\]]?"
APPEL_DE_NOTE = re.compile(rf"\s*{_APPEL}(?:(?:\s*,\s*|(?<=[)\]])\s*){_APPEL})*\s*")  # 1, (b), (1),(2) ou *, mais pas « rd »
PUCES = "•●▪■◦‣·"
TRIMESTRE = re.compile(
    r"\b(three|twelve|thirteen|fourteen|sixteen|seventeen|3|12|13|14|16|17)[- ](months?|weeks?)([- ]period)?[- ]end(ed|ing)\b"
    r"|\bquarter(s|ly period)?[- ]end(ed|ing)\b|\b(first|second|third|fourth)([- ]fiscal)?[- ]quarter\b", re.I)
RESULTAT = re.compile(r"\bnet (income|earnings|loss|\(loss\))|\bearnings per\b|\bEPS\b", re.I)
SAUT, CELLULE = "\x00", "\x01"


def _decoder(contenu: bytes) -> str:
    try:
        return contenu.decode("utf-8")
    except UnicodeDecodeError:
        return contenu.decode("cp1252", "replace")


def _parcourir(noeud: Tag, dans_cellule: bool, morceaux: list[str]) -> None:
    for enfant in noeud.children:
        if isinstance(enfant, NavigableString):
            if type(enfant) is NavigableString:  # ni commentaire, ni déclaration
                morceaux.append(str(enfant))
        elif enfant.name == "br":
            morceaux.append(" " if dans_cellule else SAUT)
        elif enfant.name in ("td", "th"):
            morceaux.append(CELLULE)
            mise_en_page = enfant.find("table") is not None or len(enfant.get_text(" ").split()) > MOTS_CELLULE
            _parcourir(enfant, not mise_en_page, morceaux)
            morceaux.append(CELLULE)
        else:
            separateur = (" " if dans_cellule else SAUT) if enfant.name in BLOCS else ""
            morceaux.append(separateur)
            _parcourir(enfant, dans_cellule, morceaux)
            morceaux.append(separateur)


def _brut(source: str) -> str:
    page = BeautifulSoup(source, "lxml")
    appels = [s for s in page.find_all("sup") if APPEL_DE_NOTE.fullmatch(s.get_text())]
    for balise in page.find_all(INVISIBLES) + page.find_all(style=CACHE) + appels:
        balise.decompose()
    morceaux: list[str] = []
    _parcourir(page, False, morceaux)
    return "".join(morceaux)


def _ligne(brute: str) -> str:
    """Les symboles que la SEC met dans leur propre case rejoignent leur nombre : « $ », « 128 », « 7.2 », « % »."""
    ligne: list[str] = []
    for c in (re.sub(r"\s+", " ", x).strip() for x in brute.split(CELLULE)):
        c = c if ligne else c.lstrip(PUCES + " ")
        if not c or c in PUCES:
            continue
        if ligne and (re.fullmatch(r"[)%]+", c) or re.search(r"(^|[$€£(])[$€£(]$", ligne[-1])):
            ligne[-1] += c
        else:
            ligne.append(c)
    return " | ".join(ligne)


def texte(contenu: bytes) -> str:
    """Un paragraphe ou une rangée de tableau par ligne."""
    source = _decoder(contenu).replace(SAUT, "").replace(CELLULE, "")
    if enveloppe := re.search(r"<DOCUMENT>.*?<TEXT>(.*?)(</TEXT>|\Z)", source, re.S | re.I):
        source = enveloppe[1]
    if re.search(r"<(html|body|p|div|table|font|br|img)\b", source, re.I):
        try:
            brut = _brut(source)
        except RecursionError:
            raise Alerte("communiqué mal formé : page trop imbriquée") from None
    else:
        brut = source.replace("\n", SAUT)
    lignes = [ligne for brute in brut.split(SAUT) if (ligne := _ligne(brute))]
    if sum(len(ligne.split()) for ligne in lignes) < MOTS_MINIMUM:
        raise Alerte("texte trop court : communiqué vide, en images ou mal formé")
    return "\n".join(lignes)


def resultats_trimestriels(texte: str) -> bool:
    """Un vrai communiqué de résultats parle d'un trimestre et d'un bénéfice. Une présentation ou des ventes du mois, non."""
    return bool(TRIMESTRE.search(texte) and RESULTAT.search(texte))


def empreinte(texte: str) -> str:
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()


def couper(texte: str, limite: int, compter: Callable[[str], int]) -> tuple[str, bool]:
    """Garder le début du texte, en lignes entières, sans dépasser `limite`. Vrai si le texte est coupé."""
    if compter(texte) <= limite:
        return texte, False
    lignes = texte.split("\n")
    bas, haut = 0, len(lignes) - 1  # nombre de lignes gardées
    while bas < haut:
        milieu = (bas + haut + 1) // 2
        if compter("\n".join(lignes[:milieu])) <= limite:
            bas = milieu
        else:
            haut = milieu - 1
    if bas == 0:
        raise Alerte("la première ligne dépasse à elle seule la limite de lecture")
    return "\n".join(lignes[:bas]), True
