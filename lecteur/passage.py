"""Un passage : quels communiqués restent à lire, quelle machine lit quoi, puis ce qui entre dans les archives."""

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path

from lecteur import Alerte, Panne, modele, sec
from lecteur.cadre import VEILLE, Cadre, Saison, saison_ouverte
from lecteur.lecture import Lecture
from lecteur.registre import (Arret, Refus, ajouter, arret_depuis, decision_attendue, decisions, dossier_de, etat, ligne_arret, ligne_lecture,
                              ligne_refus, lignes, refus_depuis, verifier_le_secret)
from lecteur.sec import NEW_YORK, Communique, PasEncore

MACHINES = 16  # sur 20 pour tout le compte : le reste est laissé au juge
PAR_MACHINE = 4
PANNES_TOLEREES = 20
JOURS_D_ARRET = 3  # après trois jours différents, ce communiqué est refusé
MINUTES = 340  # d'une machine, au plus
SECONDES = 13_800  # aucune lecture ne commence après
LECTURE = 65  # minutes, au pire
AVANT_LA_LIMITE = timedelta(minutes=30)  # pour enregistrer et publier
MISE_EN_ROUTE = 15  # minutes, entre la recherche et la première lecture
ANORMAL = 10  # alertes et refus en un seul passage


@dataclass(frozen=True)
class Travail:
    recherche: datetime
    saison: date | None
    lots: list[list[Communique]]  # un par machine
    trouves: int
    restants: int  # communiqués ou entreprises qui attendent un autre passage
    refus: list[Refus]
    alertes: list[str]
    utile: bool
    minutes: int = MINUTES
    secondes: int = SECONDES

    def en_json(self) -> str:
        return json.dumps(asdict(self) | {
            "recherche": self.recherche.isoformat(), "saison": self.saison and self.saison.isoformat(),
            "refus": [json.loads(ligne_refus(r)) for r in self.refus],
            "lots": [[asdict(c) | {"depose_le": c.depose_le.isoformat()} for c in lot] for lot in self.lots],
        }, ensure_ascii=False)

    @classmethod
    def depuis_json(cls, contenu: str) -> "Travail":
        d = json.loads(contenu)
        return cls(**d | {
            "recherche": datetime.fromisoformat(d["recherche"]).astimezone(NEW_YORK), "saison": d["saison"] and date.fromisoformat(d["saison"]),
            "refus": [refus_depuis(json.dumps(r)) for r in d["refus"]],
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


def _duree(c: Cadre, attendue: Saison | None, local: datetime) -> tuple[int, int]:
    """Minutes données aux machines, et secondes après lesquelles aucune lecture ne commence. Une décision proche les raccourcit."""
    limites = [datetime.combine(j, c.heure_limite, NEW_YORK) for j in (attendue.decision, attendue.lendemain)] if attendue else []
    if (limite := next((x for x in limites if local < x), None)) is None:
        return MINUTES, SECONDES
    reste = int((limite - AVANT_LA_LIMITE - local) / timedelta(minutes=1)) - MISE_EN_ROUTE
    minutes = min(MINUTES, max(1, reste))
    return minutes, min(SECONDES, max(0, minutes - LECTURE) * 60)


def _saison(c: Cadre, attendue: Saison | None, local: datetime) -> Saison | None:
    """Une décision en retard garde sa saison ouverte tant qu'elle peut encore être publiée."""
    if attendue and local < datetime.combine(attendue.lendemain, c.heure_limite, NEW_YORK):
        return attendue
    return saison_ouverte(c, local.date())


def chercher(c: Cadre, maintenant: datetime, contact: str, trouver: Callable | None = None) -> Travail:
    trouver = trouver or sec.dernier_communique
    local = maintenant.astimezone(NEW_YORK)
    attendue, utile = decision_attendue(c, local.date()), _utile(c, local.date())
    s, (minutes, secondes) = _saison(c, attendue, local), _duree(c, attendue, local)
    if s is None or not utile:
        return Travail(local, s and s.decision, [], 0, 0, [], [], utile)
    e, fin = etat(c, s), min(local.date() - VEILLE, s.fin_incluse)
    nouveaux, refus, alertes, pannes = [], [], [], 0

    def refuser(x: sec.Entreprise, accession: str, depose_le: datetime, motif: str) -> None:
        if (accession, motif) not in e.refuses:
            refus.append(Refus(x.cik, x.ticker, accession, depose_le, motif, definitif=False))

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
                refuser(x, a.accession, a.depose_le, str(a))
            continue
        if depot.accession in e.connus:
            continue
        if len(e.arrets.get(depot.accession, ())) >= JOURS_D_ARRET:
            refuser(x, depot.accession, depot.depose_le, f"{x.ticker} : le modèle s'est arrêté sur ce communiqué trois jours différents")
        else:
            nouveaux.append(depot)
    en_attente = pannes + len(alertes)  # rien n'est archivé pour ces entreprises : elles seront cherchées de nouveau
    if pannes:
        alertes.append(f"SEC injoignable pour {pannes} entreprise(s) : nouvel essai au prochain passage")
    nouveaux.sort(key=lambda d: (d.depose_le, d.cik))
    pris = nouveaux[:MACHINES * PAR_MACHINE]
    machines = min(MACHINES, len(pris))
    return Travail(local, s.decision, [pris[i::machines] for i in range(machines)], len(nouveaux), len(nouveaux) - len(pris) + en_attente,
                   refus, alertes, utile, minutes, secondes)


GENRES = {"lecture": Lecture.depuis_ligne, "refus": refus_depuis, "arret": arret_depuis}


def _resultats(fichier: Path) -> list[Lecture | Refus | Arret]:
    """Une dernière ligne sans retour à la ligne vient d'une machine coupée en pleine écriture : elle est à refaire, pas à rejeter."""
    resultats = []
    for ligne in fichier.read_text(encoding="utf-8").split("\n")[:-1]:
        try:
            (genre, x), = json.loads(ligne).items()
            resultats.append(GENRES[genre](json.dumps(x)))
        except (ValueError, KeyError, TypeError, AttributeError):
            raise Alerte(f"résultat illisible dans {fichier.name}") from None
    return resultats


def _controler(resultats: list[Lecture | Refus | Arret], t: Travail, conditions: str) -> None:
    demandes, vus = {c.accession: c for lot in t.lots for c in lot}, set()
    for x in resultats:
        depot = x.communique if isinstance(x, Lecture) else x
        attendu = demandes.get(depot.accession)
        if attendu is None or (attendu != depot if isinstance(x, Lecture) else attendu.cik != x.cik):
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
    lectures, arrets = [x for x in resultats if isinstance(x, Lecture)], [x for x in resultats if isinstance(x, Arret)]
    refus = [*t.refus, *(x for x in resultats if isinstance(x, Refus))]
    journal = {  # la date est celle de la recherche : un passage fini après minuit ne vaut pas une recherche du lendemain
        "date": t.recherche.date().isoformat(), "recherche": t.recherche.isoformat(), "fin": maintenant.astimezone(NEW_YORK).isoformat(),
        "saison": t.saison and t.saison.isoformat(), "trouves": t.trouves, "lus": len(lectures), "refuses": len(refus),
        "arrets": [x.ticker for x in arrets], "restants": t.restants + sum(map(len, t.lots)) - len(resultats) + len(arrets), "alertes": t.alertes,
        "version": version,
    }
    blocs = []
    if s := next((s for s in c.saisons if s.decision == t.saison), None):
        e, d = etat(c, s), dossier_de(c, s)
        blocs = [(d / "lectures.jsonl", [ligne_lecture(x) for x in lectures if x.communique.accession not in e.connus]),
                 (d / "refus.jsonl", [ligne_refus(x) for x in refus if x.accession not in e.connus and (x.accession, x.motif) not in e.refuses]),
                 (d / "arrets.jsonl", [ligne_arret(x) for x in arrets if t.recherche.date() not in e.arrets.get(x.accession, ())])]
    blocs.append((c.dossier / "journal.jsonl", [json.dumps(journal, ensure_ascii=False)]))
    verifier_le_secret("\n".join(x for _, bloc in blocs for x in bloc), contact)
    for fichier, bloc in blocs:
        ajouter(fichier, bloc, contact)
    return journal


def alerte_grave(journal: dict) -> str | None:
    """Titre du ticket à ouvrir après un passage, s'il le mérite."""
    if len(journal["alertes"]) + journal["refuses"] > ANORMAL:
        return "Recherche anormale : trop de refus ou d'alertes en un seul passage"
    if journal["arrets"]:
        return f"Le modèle s'arrête sur un communiqué : {', '.join(sorted(journal['arrets']))}"
    return None
