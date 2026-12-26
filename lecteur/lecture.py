"""Lecture complète d'un communiqué : texte donné, question, contrôle, archive."""

import json
from dataclasses import asdict, dataclass
from datetime import datetime

from lecteur import Alerte, Panne
from lecteur.consigne import ORDRES, consigne, grammaire, neutraliser
from lecteur.controle import Note, controler, total
from lecteur.extraction import couper, empreinte
from lecteur.sec import NEW_YORK, Communique


@dataclass(frozen=True)
class Lecture:
    communique: Communique
    modele: str
    ordre: int  # rang dans ORDRES
    empreinte: str  # du texte complet, avant la coupe
    coupe: bool
    notes: list[Note]
    total: float
    reponse: str  # telle que le modèle l'a donnée
    probabilites: list[dict[int, float]]
    secondes: float

    @property
    def fausses(self) -> list[str]:
        return [n.critere for n in self.notes if not n.exacte]

    def en_ligne(self) -> str:
        d = asdict(self)
        d["communique"]["depose_le"] = self.communique.depose_le.isoformat()
        return json.dumps(d, ensure_ascii=False)

    @classmethod
    def depuis_ligne(cls, ligne: str) -> "Lecture":
        d = json.loads(ligne)
        c = d["communique"]
        c["depose_le"] = datetime.fromisoformat(c["depose_le"]).astimezone(NEW_YORK)
        d["communique"] = Communique(**c)
        d["notes"] = [Note(**n) for n in d["notes"]]
        d["probabilites"] = [{int(k): v for k, v in p.items()} for p in d["probabilites"]]
        return cls(**d)


def lire(communique: Communique, texte: str, serveur, modele: str, ordre: int = 0) -> Lecture:
    """Une seule lecture. Une citation fausse est signalée dans les notes, pas corrigée."""
    donne, coupe = couper(neutraliser(texte), serveur.reglages["limite_texte"], serveur.compter)
    criteres = ORDRES[ordre]
    r = serveur.demander(consigne(donne, criteres), grammaire(criteres))
    if len(r.probabilites) != len(criteres):
        raise Alerte("réponse incomplète : une note manque")
    notes = controler(r.texte, dict(zip(criteres, r.probabilites, strict=True)), donne, criteres)
    return Lecture(communique, modele, ordre, empreinte(texte), coupe, notes, total(notes), r.texte, r.probabilites, r.secondes)


def lire_officiel(communique: Communique, texte: str, serveur, modele: str) -> Lecture:
    """Lecture qui compte : une seule relecture, avec le deuxième ordre, puis l'entreprise est écartée."""
    motif = ""
    for ordre in (0, 1):
        try:
            lecture = lire(communique, texte, serveur, modele, ordre)
        except Panne:
            raise
        except Alerte as a:
            motif = str(a)
            continue
        if not lecture.fausses:
            return lecture
        motif = f"citation fausse pour {', '.join(lecture.fausses)}"
    raise Alerte(f"{communique.ticker} : {motif}")
