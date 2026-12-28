"""Un passage : quels communiqués restent à lire, et quelle machine lit quoi."""

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date, datetime

from lecteur import Alerte, Panne, sec
from lecteur.cadre import VEILLE, Cadre, saison_ouverte
from lecteur.registre import Refus, decision_attendue, etat, ligne_refus, lignes, refus_depuis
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
    if saison_ouverte(c, jour) is None:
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
