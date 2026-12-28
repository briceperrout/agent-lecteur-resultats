"""Les jours de décision : classement, positions, retard. Tout se recalcule depuis les lectures archivées."""

import csv
import hashlib
import io
import json
from collections.abc import Callable
from datetime import date, datetime, time

from lecteur import sec
from lecteur.cadre import Cadre, Saison
from lecteur.consigne import CRITERES
from lecteur.lecture import Lecture
from lecteur.registre import ajouter, decision_attendue, dossier_de, etat, lignes, verifier_le_secret
from lecteur.sec import NEW_YORK

SANS_ATTENDRE = time(10)  # dès cette heure, on décide avec ce qui est lu
COLONNES = ("rang", "cik", "ticker", "total", *CRITERES, "accession", "depose_le", "empreinte")
ENTETE = "date_decision,ticker,poids"


def _total(x: Lecture) -> float:
    return round(x.total, 2)


def classer(notees: dict[int, Lecture], rangs: dict[int, int]) -> list[Lecture]:
    """Du meilleur total au plus bas, arrondi au centième. À égalité, la plus grosse valeur en bourse d'abord."""
    return sorted(notees.values(), key=lambda x: (-_total(x), rangs[x.communique.cik]))


def quand(s: Saison, maintenant: datetime, restants: int, limite: time) -> date | str:
    """Jour de la clôture où la décision s'applique, « attendre » ou « manquee »."""
    local = maintenant.astimezone(NEW_YORK)
    if local.date() < s.decision or (local.date() == s.decision and restants and local.time() < SANS_ATTENDRE):
        return "attendre"
    for jour in (s.decision, s.lendemain):
        if local < datetime.combine(jour, limite, NEW_YORK):
            return jour
    return "manquee"


def _notes(classement: list[Lecture]) -> str:
    b = io.StringIO()
    w = csv.writer(b, lineterminator="\n")
    w.writerow(COLONNES)
    for rang, x in enumerate(classement, 1):
        c, notes = x.communique, {n.critere: n.note for n in x.notes}
        w.writerow([rang, c.cik, c.ticker, f"{_total(x):.2f}", *(notes[k] for k in CRITERES), c.accession, c.depose_le.isoformat(), x.empreinte])
    return b.getvalue()


def composer(c: Cadre, s: Saison, execution: date | None, cotee: Callable[[Lecture], bool]) -> dict:
    """Résultat complet d'une décision, sans rien écrire. `execution` absente : décision manquée."""
    e = etat(c, s)
    with open(c.liste, encoding="utf-8", newline="") as f:
        rangs = {int(x["cik"]): int(x["rang_taille"]) for x in csv.DictReader(f)}
    classement = classer(e.notees, rangs)
    retenues, sorties, premiere = [], [], s == c.saisons[0]
    if execution and len(classement) >= c.minimum:
        for x in classement:
            if len(retenues) == c.nombre:
                break
            (retenues if cotee(x) else sorties).append(x.communique.ticker)
    nom = "manquee" if not execution else "positions" if retenues else "sp500" if premiere else "conservees"
    poids = [(t, 1 / c.nombre) for t in retenues] or ([("SP500", 1.0)] if premiere else [])
    jour = execution or s.lendemain
    return {
        "etat": nom, "notees": len(e.notees), "ecartees": len(e.refus), "sorties": sorties, "notes": _notes(classement),
        "positions": [f"{jour},{t},{p:.2f}" for t, p in poids],
    }


def _empreinte(texte: str) -> str:
    return hashlib.sha256(texte.encode()).hexdigest()


def decider(c: Cadre, maintenant: datetime, contact: str, cotee: Callable[[int, str], bool] | None = None) -> dict | None:
    """Publier la décision attendue, s'il y en a une et si son heure est venue. Relancer ne change rien."""
    cotee = cotee or sec.cotee
    jour = maintenant.astimezone(NEW_YORK).date()
    if (s := decision_attendue(c, jour)) is None:
        return None
    journal = [json.loads(x) for x in lignes(c.dossier / "journal.jsonl")[-1:]]
    restants = journal[0]["restants"] if journal and journal[0]["date"] == jour.isoformat() else 1  # sans recherche ce jour, on ne sait pas
    if (moment := quand(s, maintenant, restants, c.heure_limite)) == "attendre":
        return None
    execution = None if moment == "manquee" else moment
    r = composer(c, s, execution, lambda x: cotee(x.communique.cik, contact))
    ligne = {
        "decision": s.decision.isoformat(), "execution": execution and execution.isoformat(), "publie_le": maintenant.isoformat(), "etat": r["etat"],
        "notees": r["notees"], "ecartees": r["ecartees"], "sorties": r["sorties"], "empreinte_notes": _empreinte(r["notes"]),
        "empreinte_positions": _empreinte("\n".join(r["positions"])),
    }
    fichier = c.dossier / "positions.csv"
    verifier_le_secret(r["notes"], contact)
    d = dossier_de(c, s)
    d.mkdir(parents=True, exist_ok=True)
    (d / "notes.csv").write_text(r["notes"], encoding="utf-8")
    ajouter(fichier, [*([] if fichier.exists() or not r["positions"] else [ENTETE]), *r["positions"]], contact)
    ajouter(c.dossier / "decisions.jsonl", [json.dumps(ligne, ensure_ascii=False)], contact)
    return ligne


def alerte_grave(d: dict) -> str | None:
    """Titre du ticket à ouvrir, si la décision n'est pas celle d'un jour normal."""
    if d["etat"] == "positions" and d["execution"] == d["decision"]:
        return None
    motif = {
        "positions": f"publiée en retard, appliquée à la clôture du {d['execution']}", "manquee": "manquée, rien n'a été publié à temps",
        "sp500": f"en S&P 500, seulement {d['notees']} entreprises notées", "conservees": f": positions conservées, seulement {d['notees']} entreprises notées",
    }[d["etat"]]
    return f"Décision du {d['decision']} {motif}"
