"""Un passage : quels communiqués restent à lire, et quelle machine lit quoi."""

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime
from pathlib import Path

from lecteur import Alerte, Panne, modele, sec
from lecteur.cadre import VEILLE, Cadre, saison_ouverte
from lecteur.lecture import Lecture
from lecteur.registre import (Refus, ajouter, decision_attendue, decisions, dossier_de, etat, ligne_lecture, ligne_refus, lignes, refus_depuis,
                              verifier_le_secret)
from lecteur.sec import NEW_YORK, Communique, PasEncore

MACHINES = 16  # sur 20 pour tout le compte : le reste est laissé au juge
PAR_MACHINE = 4
PANNES_TOLEREES = 20


@dataclass(frozen=True)
class Travail:
    saison: date | None
    lots: list[list[Communique]]  # un par machine
    trouves: int
    restants: int  # communiqués ou entreprises qui attendent un autre passage
    refus: list[Refus]
    alertes: list[str]
    utile: bool

    def en_json(self) -> str:
        return json.dumps({
            "saison": self.saison and self.saison.isoformat(), "trouves": self.trouves, "restants": self.restants, "alertes": self.alertes,
            "utile": self.utile, "refus": [json.loads(ligne_refus(r)) for r in self.refus],
            "lots": [[asdict(c) | {"depose_le": c.depose_le.isoformat()} for c in lot] for lot in self.lots],
        }, ensure_ascii=False)

    @classmethod
    def depuis_json(cls, contenu: str) -> "Travail":
        d = json.loads(contenu)
        return cls(**d | {
            "saison": d["saison"] and date.fromisoformat(d["saison"]), "refus": [refus_depuis(json.dumps(r)) for r in d["refus"]],
            "lots": [[Communique(**c | {"depose_le": datetime.fromisoformat(c["depose_le"]).astimezone(NEW_YORK)}) for c in lot] for lot in d["lots"]],
        })


def _utile(c: Cadre, jour: date) -> bool:
    """Le premier passage du jour travaille toujours. Les suivants seulement s'il reste quelque chose à faire."""
    if decision_attendue(c, jour):
        return True
    s = saison_ouverte(c, jour)
    if s is None or s.decision in decisions(c):
        return False
    du_jour = [x for x in map(json.loads, lignes(c.dossier / "journal.jsonl")) if x["date"] == jour.isoformat()]
    return not du_jour or du_jour[-1]["restants"] > 0


def chercher(c: Cadre, maintenant: datetime, contact: str, trouver: Callable | None = None) -> Travail:
    trouver = trouver or sec.dernier_communique
    jour = maintenant.astimezone(NEW_YORK).date()
    s, utile = saison_ouverte(c, jour), _utile(c, jour)
    if s is None or not utile:
        return Travail(s and s.decision, [], 0, 0, [], [], utile)
    e, fin = etat(c, s), jour - VEILLE
    nouveaux, refus, alertes, pannes = [], [], [], 0
    for x in sec.entreprises(c.liste) if s.debut_exclu < fin else []:
        if x.cik in e.definitifs:
            continue
        try:
            depot = trouver(x.cik, x.ticker, s.debut_exclu, fin, contact)
        except PasEncore:
            continue
        except Panne:
            pannes += 1
            if pannes > PANNES_TOLEREES:
                raise
            continue
        except Alerte as a:
            if a.accession is None:
                alertes.append(str(a))
            elif a.accession not in e.connus:
                refus.append(Refus(x.cik, x.ticker, a.accession, a.depose_le, str(a), definitif=False))
            continue
        if depot.accession not in e.connus:
            nouveaux.append(depot)
    if pannes:
        alertes.append(f"SEC injoignable pour {pannes} entreprise(s) : nouvel essai au prochain passage")
    nouveaux.sort(key=lambda d: (d.depose_le, d.cik))
    pris = nouveaux[:MACHINES * PAR_MACHINE]
    machines = min(MACHINES, len(pris))
    return Travail(s.decision, [pris[i::machines] for i in range(machines)], len(nouveaux), len(nouveaux) - len(pris) + pannes, refus, alertes, utile)


def _resultats(fichier: Path) -> list[Lecture | Refus]:
    """Une dernière ligne sans retour à la ligne vient d'une machine coupée en pleine écriture : elle est à refaire, pas à rejeter."""
    resultats = []
    for ligne in fichier.read_text(encoding="utf-8").split("\n")[:-1]:
        try:
            (genre, x), = json.loads(ligne).items()
            resultats.append({"lecture": Lecture.depuis_ligne, "refus": refus_depuis}[genre](json.dumps(x)))
        except (ValueError, KeyError, TypeError, AttributeError):
            raise Alerte(f"résultat illisible dans {fichier.name}") from None
    return resultats


def _controler(resultats: list[Lecture | Refus], t: Travail, conditions: str) -> None:
    demandes, vus = {c.accession: c for lot in t.lots for c in lot}, set()
    for x in resultats:
        depot = x.communique if isinstance(x, Lecture) else x
        attendu = demandes.get(depot.accession)
        if attendu is None or (attendu != depot if isinstance(x, Lecture) else (attendu.cik, attendu.depose_le) != (x.cik, x.depose_le)):
            raise Alerte(f"{depot.ticker} : ce communiqué n'était pas demandé")
        if depot.accession in vus:
            raise Alerte(f"{depot.ticker} : lu deux fois dans le même passage")
        vus.add(depot.accession)
        if isinstance(x, Lecture):
            if x.conditions != conditions:
                raise Alerte(f"{depot.ticker} : lecture faite avec d'autres réglages")
            if x.fausses:
                raise Alerte(f"{depot.ticker} : citation fausse acceptée")


def enregistrer(c: Cadre, t: Travail, sorties: list[Path], maintenant: datetime, contact: str, version: str) -> dict:
    """Tout contrôler, puis tout écrire. Un résultat douteux bloque le passage entier : rien n'est écrit."""
    if t.saison in decisions(c):  # une saison décidée ne bouge plus : ses positions doivent rester recalculables
        t = replace(t, lots=[], refus=[], restants=0, alertes=[*t.alertes, "lectures arrivées trop tard, saison déjà décidée"])
        sorties = []
    resultats = [x for f in sorted(sorties) for x in _resultats(f)]
    _controler(resultats, t, modele.conditions(c.modele))
    lectures, refus = [x for x in resultats if isinstance(x, Lecture)], [*t.refus, *(x for x in resultats if isinstance(x, Refus))]
    local = maintenant.astimezone(NEW_YORK)
    journal = {
        "date": local.date().isoformat(), "heure": local.isoformat(), "saison": t.saison and t.saison.isoformat(), "trouves": t.trouves, "lus": len(lectures),
        "refuses": len(refus), "restants": t.restants + sum(map(len, t.lots)) - len(resultats), "alertes": t.alertes, "version": version,
    }
    blocs = []
    if s := next((s for s in c.saisons if s.decision == t.saison), None):
        connus, d = etat(c, s).connus, dossier_de(c, s)
        blocs = [(d / "lectures.jsonl", [ligne_lecture(x) for x in lectures if x.communique.accession not in connus]),
                 (d / "refus.jsonl", [ligne_refus(x) for x in refus if x.accession not in connus])]
    blocs.append((c.dossier / "journal.jsonl", [json.dumps(journal, ensure_ascii=False)]))
    verifier_le_secret("\n".join(x for _, bloc in blocs for x in bloc), contact)
    for fichier, bloc in blocs:
        ajouter(fichier, bloc, contact)
    return journal
