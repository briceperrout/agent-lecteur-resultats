"""Les jours de décision : classement, positions, retard. Tout se recalcule depuis les lectures archivées."""

import csv
import io
import json
from collections.abc import Callable
from datetime import date, datetime, time

from lecteur import Alerte, sec
from lecteur.cadre import Cadre, Saison
from lecteur.consigne import CRITERES
from lecteur.lecture import Lecture
from lecteur.registre import ajouter, decision_attendue, dossier_de, empreinte, etat, lignes, verifier_le_secret
from lecteur.sec import NEW_YORK

DIFFUSION = time(6)  # la SEC diffuse à 6 h les dépôts reçus la veille après 17 h 30
SANS_ATTENDRE = time(10)  # dès cette heure, on décide avec ce qui est lu
COLONNES = ("rang", "cik", "ticker", "total", *CRITERES, "accession", "depose_le", "empreinte")
ENTETE = "date_decision,ticker,poids"


def _total(x: Lecture) -> float:
    return round(x.total, 2)


def classer(notees: dict[int, Lecture], rangs: dict[int, int]) -> list[Lecture]:
    """Du meilleur total au plus bas, arrondi au centième. À égalité, la plus grosse valeur en bourse d'abord."""
    return sorted(notees.values(), key=lambda x: (-_total(x), rangs[x.communique.cik]))


def quand(s: Saison, maintenant: datetime, recherche: datetime | None, restants: int, limite: time) -> date | str:
    """Jour de la clôture où la décision s'applique, « attendre » ou « manquee »."""
    local = maintenant.astimezone(NEW_YORK)
    if local.date() < s.decision:
        return "attendre"
    tout_vu = recherche is not None and recherche >= datetime.combine(s.decision, DIFFUSION, NEW_YORK)
    en_retard = tout_vu and recherche >= datetime.combine(s.decision, limite, NEW_YORK)  # un passage de plus a eu lieu : ne plus attendre
    for jour in (s.decision, s.lendemain):
        if local < datetime.combine(jour, limite, NEW_YORK):
            pret = tout_vu and (not restants or en_retard or local >= datetime.combine(jour, SANS_ATTENDRE, NEW_YORK))
            return jour if pret else "attendre"
    return "manquee"


def _notes(classement: list[Lecture]) -> str:
    b = io.StringIO()
    w = csv.writer(b, lineterminator="\n")
    w.writerow(COLONNES)
    for rang, x in enumerate(classement, 1):
        c, notes = x.communique, {n.critere: n.note for n in x.notes}
        w.writerow([rang, c.cik, c.ticker, f"{_total(x):.2f}", *(notes[k] for k in CRITERES), c.accession, c.depose_le.isoformat(), x.empreinte])
    return b.getvalue()


def composer(c: Cadre, s: Saison, execution: date | None, symbole: Callable[[Lecture], str | None]) -> dict:
    """Résultat complet d'une décision, sans rien écrire. `execution` absente : décision manquée. `symbole` : celui du jour, ou rien si l'action n'est plus cotée."""
    e = etat(c, s)
    with open(c.liste, encoding="utf-8", newline="") as f:
        rangs = {int(x["cik"]): int(x["rang_taille"]) for x in csv.DictReader(f)}
    classement = classer(e.notees, rangs)
    retenues, sorties, renommees, premiere = [], [], {}, s == c.saisons[0]
    if execution and len(classement) >= c.minimum:
        for x in classement:
            if len(retenues) == c.nombre:
                break
            ancien, actuel = x.communique.ticker, symbole(x)
            if actuel is None:
                sorties.append(ancien)
                continue
            retenues.append(actuel)
            if actuel != ancien:
                renommees[ancien] = actuel
    nom = "manquee" if not execution else "positions" if retenues else "sp500" if premiere else "conservees"
    poids = [(t, 1 / c.nombre) for t in retenues] or ([("SP500", 1.0)] if premiere else [])
    jour = execution or s.lendemain
    return {
        "etat": nom, "notees": len(e.notees), "ecartees": len(e.refus), "muettes": len(rangs.keys() - e.notees.keys() - e.refus.keys()),
        "sorties": sorties, "renommees": renommees, "notes": _notes(classement), "positions": [f"{jour},{t},{p:.2f}" for t, p in poids],
    }


def decider(c: Cadre, maintenant: datetime, contact: str, symbole: Callable[[int, str, str], str | None] | None = None) -> dict | None:
    """Publier la décision attendue, s'il y en a une et si son heure est venue. Relancer ne change rien."""
    symbole = symbole or sec.symbole
    local = maintenant.astimezone(NEW_YORK)
    if (s := decision_attendue(c, local.date())) is None:
        return None
    journal = [json.loads(x) for x in lignes(c.dossier / "journal.jsonl")[-1:]]
    recherche, restants = (datetime.fromisoformat(journal[0]["recherche"]), journal[0]["restants"]) if journal else (None, 0)
    if (moment := quand(s, maintenant, recherche, restants, c.heure_limite)) == "attendre":
        return None
    execution, non_verifiees = None if moment == "manquee" else moment, []

    def du_jour(x: Lecture) -> str | None:
        ticker = x.communique.ticker
        try:
            return symbole(x.communique.cik, ticker, contact)
        except Alerte:
            if local < datetime.combine(execution, SANS_ATTENDRE, NEW_YORK):
                raise  # un autre passage suit
            non_verifiees.append(ticker)  # une seule réponse illisible ne doit pas faire manquer toute la décision
            return ticker

    r = composer(c, s, execution, du_jour)
    ligne = {
        "decision": s.decision.isoformat(), "execution": execution and execution.isoformat(), "publie_le": local.isoformat(),
        **{k: r[k] for k in ("etat", "notees", "ecartees", "muettes", "sorties", "renommees")}, "non_verifiees": non_verifiees,
        "empreinte_notes": empreinte(r["notes"]), "empreinte_positions": empreinte("\n".join(r["positions"])),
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
    motifs = {
        "manquee": ["manquée, rien n'a été publié à temps"], "sp500": [f"en S&P 500, seulement {d['notees']} entreprises notées"],
        "conservees": [f"positions conservées, seulement {d['notees']} entreprises notées"], "positions": [],
    }[d["etat"]]
    if d["execution"] and d["execution"] != d["decision"]:
        motifs.append(f"publiée en retard, appliquée à la clôture du {d['execution']}")
    motifs += [f"symbole changé, {a} devient {b}" for a, b in d["renommees"].items()]
    if d["non_verifiees"]:
        motifs.append(f"cotation non vérifiée pour {', '.join(d['non_verifiees'])}")
    return f"Décision du {d['decision']} : {' ; '.join(motifs)}" if motifs else None
