"""Communiqués de résultats déposés à la SEC : pièce 99.1 des formulaires 8-K, rubrique 2.02."""

import csv
import html
import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from lecteur import Alerte, Panne
from lecteur.extraction import resultats_trimestriels, texte

NEW_YORK = ZoneInfo("America/New_York")
PAUSE = 0.2  # seconde entre deux requêtes, soit cinq par seconde au plus
ESSAIS = 4  # une requête, puis trois nouveaux essais
REPORT_DE_DATE = timedelta(days=5)  # la SEC date du jour ouvré suivant un dépôt fait en soirée
LISIBLES = (".htm", ".html", ".txt")


class PasEncore(Alerte):
    """Aucun dépôt de résultats dans la période : l'entreprise n'a pas encore publié."""


@dataclass(frozen=True)
class Entreprise:
    cik: int
    ticker: str
    nom: str


@dataclass(frozen=True)
class Communique:
    cik: int
    ticker: str
    accession: str
    depose_le: datetime  # heure de New York
    url: str


def entreprises(chemin: Path) -> list[Entreprise]:
    with open(chemin, encoding="utf-8", newline="") as f:
        return [Entreprise(int(x["cik"]), x["ticker"], x["nom"]) for x in csv.DictReader(f)]


def recuperer(url: str, contact: str) -> bytes:
    """Le contact ne sort que dans l'en-tête de la requête, jamais dans un message."""
    if "@" not in contact:
        raise Panne("SEC_CONTACT est vide ou n'est pas une adresse : ajoute-la dans les secrets du dépôt")
    entetes = {"User-Agent": f"agent-lecteur-resultats {contact.strip()}"}
    motif = ""
    for essai in range(ESSAIS):
        time.sleep(PAUSE if essai == 0 else 2**essai)
        try:
            r = requests.get(url, headers=entetes, timeout=60)
        except requests.RequestException as e:
            motif = type(e).__name__
            continue
        if r.status_code == 200:
            return r.content
        if r.status_code == 404:
            raise Panne(f"page absente à la SEC : {url}")  # la SEC la cite ou la citera : elle peut revenir
        motif = f"code {r.status_code}"
        if r.status_code != 429 and r.status_code < 500:
            break
    raise Panne(f"SEC injoignable ({motif}) : {url}") from None


def depots_resultats(soumissions: dict, debut_exclu: date, fin_incluse: date) -> list[str]:
    """Numéros des 8-K de résultats, du plus ancien au plus récent. L'heure exacte est vérifiée ensuite."""
    r = soumissions["filings"]["recent"]
    gardes = [
        (depot, numero)
        for numero, formulaire, rubriques, depot in zip(r["accessionNumber"], r["form"], r["items"], r["filingDate"], strict=True)
        if formulaire == "8-K" and "2.02" in rubriques.split(",")
        and debut_exclu <= date.fromisoformat(depot) <= fin_incluse + REPORT_DE_DATE
    ]
    return [numero for _, numero in sorted(gardes)]


def _balises(entete: str) -> str:
    """L'en-tête est une page HTML : ses propres liens sont retirés, les balises de la SEC restent."""
    return html.unescape(re.sub(r"</?a\b[^>]*>", "", entete, flags=re.I))


def heure_de_depot(entete: str) -> datetime:
    m = re.search(r"<ACCEPTANCE-DATETIME>\s*(\d{14})", _balises(entete))
    if not m:
        raise Alerte("heure de dépôt absente")
    return datetime.strptime(m[1], "%Y%m%d%H%M%S").replace(tzinfo=NEW_YORK)


def piece_jointe(entete: str) -> tuple[str, datetime]:
    """Nom du communiqué et heure d'acceptation, lus dans l'en-tête du dépôt."""
    heure = heure_de_depot(entete)
    pieces = [
        (t[1].strip().upper(), f[1].strip())
        for bloc in _balises(entete).split("<DOCUMENT>")[1:]
        if (t := re.search(r"<TYPE>([^\n<]+)", bloc)) and (f := re.search(r"<FILENAME>([^\n<]+)", bloc))
    ]
    lisibles = [(t, f) for t, f in pieces if t.startswith("EX-99") and f.lower().endswith(LISIBLES)]
    if not lisibles:
        raise Alerte("aucun communiqué lisible")
    fichier = next((f for t, f in lisibles if t == "EX-99.1"), lisibles[0][1])
    return fichier, heure


def dernier_communique(
    cik: int, ticker: str, debut_exclu: date, fin_incluse: date, contact: str, lire: Callable[[str, str], bytes] = recuperer
) -> Communique:
    """Dernier dépôt de la période qui contient des résultats trimestriels. Bornes en dates de New York."""
    try:
        numeros = depots_resultats(json.loads(lire(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", contact)), debut_exclu, fin_incluse)
    except (ValueError, KeyError):
        raise Alerte(f"{ticker} : liste des dépôts illisible") from None
    trouves = []
    for numero in numeros:
        dossier = f"https://www.sec.gov/Archives/edgar/data/{cik}/{numero.replace('-', '')}"
        entete = lire(f"{dossier}/{numero}-index-headers.html", contact).decode("utf-8", "replace")
        try:
            heure = heure_de_depot(entete)
        except Alerte as e:
            raise Alerte(f"{ticker} : {e} dans {numero}") from None
        if debut_exclu < heure.date() <= fin_incluse:
            trouves.append((heure, numero, dossier, entete))
    if not trouves:
        raise PasEncore(f"{ticker} : aucun communiqué de résultats du {debut_exclu} exclu au {fin_incluse}")
    motif = ""
    for heure, numero, dossier, entete in sorted(trouves, reverse=True):
        try:
            url = f"{dossier}/{piece_jointe(entete)[0]}"
            if resultats_trimestriels(texte(lire(url, contact))):
                return Communique(cik, ticker, numero, heure, url)
            erreur = "pas de résultats trimestriels"
        except Panne:
            raise
        except Alerte as e:
            erreur = str(e)
        motif = motif or f"{erreur} dans {numero}"  # celui du dernier dépôt, le plus attendu
    alerte = Alerte(f"{ticker} : {motif}")
    alerte.depose_le, alerte.accession = max(trouves)[:2]
    raise alerte


def symbole(cik: int, ticker: str, contact: str, lire: Callable[[str, str], bytes] = recuperer) -> str | None:
    """Symbole du jour, ou rien si l'action n'est plus cotée. Le formulaire 25 ne prouve rien : il sert aussi pour de simples obligations."""
    try:
        d = json.loads(lire(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", contact))
        cotes = [t for t, place in zip(d["tickers"], d["exchanges"], strict=True) if t and place]
    except (ValueError, KeyError, TypeError):
        raise Alerte(f"place boursière illisible pour {ticker}") from None
    if not cotes:
        return None
    return ticker if ticker.replace(".", "-") in {t.replace(".", "-") for t in cotes} else cotes[0]
