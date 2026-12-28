"""Lecture complète d'un communiqué : texte donné, question, contrôle, archive."""

import json
from dataclasses import asdict, dataclass
from datetime import datetime

from lecteur import Alerte, Panne
from lecteur.consigne import ORDRES, consigne, grammaire, grammaire_du_brouillon, neutraliser
from lecteur.controle import Note, controler, total
from lecteur.extraction import couper, empreinte
from lecteur.sec import NEW_YORK, Communique


class Ecartee(Alerte):
    """Deux lectures inutilisables : l'entreprise est écartée pour la saison."""


@dataclass(frozen=True)
class Lecture:
    communique: Communique
    modele: str
    ordre: int  # rang dans ORDRES
    empreinte: str  # du texte complet, avant la coupe
    coupe: bool
    donnes: int  # caractères donnés au modèle
    conditions: str  # empreinte du modèle, des réglages et du programme
    question: str  # empreinte de la consigne et du format, tels qu'envoyés
    notes: list[Note]
    total: float
    reponse: str  # telle que le modèle l'a donnée
    probabilites: list[dict[int, float]]
    secondes: float
    pensee: str = ""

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


def lire(communique: Communique, texte: str, serveur, modele: str, ordre: int = 0, conditions: str = "") -> Lecture:
    """Une seule lecture. Une citation fausse est signalée dans les notes, pas corrigée."""
    donne, coupe = couper(neutraliser(texte), serveur.reglages["limite_texte"], serveur.compter)
    criteres = ORDRES[ordre]
    question = consigne(donne, criteres), grammaire(criteres, donne), grammaire_du_brouillon(criteres)
    r = serveur.demander(*question)
    if len(r.probabilites) != len(criteres):
        raise Alerte("réponse incomplète : une note manque")
    notes = controler(r.texte, dict(zip(criteres, r.probabilites, strict=True)), donne, criteres)
    return Lecture(communique, modele, ordre, empreinte(texte), coupe, len(donne), conditions, empreinte("".join(question)),
                   notes, total(notes), r.texte, r.probabilites, r.secondes, r.pensee)


def rejouer(lecture: Lecture, texte: str) -> str | None:
    """Refaire, sans le modèle, tout ce qui entoure sa réponse archivée. Renvoie l'écart trouvé, ou rien."""
    if empreinte(texte) != lecture.empreinte:
        return "le texte extrait a changé"
    # La limite en jetons demande le modèle. En caractères, la même coupe doit retomber sur la même longueur.
    donne, coupe = couper(neutraliser(texte), lecture.donnes, len)
    if len(donne) != lecture.donnes or coupe != lecture.coupe:
        return "la coupe du texte a changé"
    criteres = ORDRES[lecture.ordre]
    if empreinte(consigne(donne, criteres) + grammaire(criteres, donne) + grammaire_du_brouillon(criteres)) != lecture.question:
        return "la question posée au modèle a changé"
    notes = controler(lecture.reponse, dict(zip(criteres, lecture.probabilites, strict=True)), donne, criteres)
    if notes != lecture.notes:
        return "les notes ont changé"
    if total(notes) != lecture.total:
        return "le total a changé"
    return None


def lire_officiel(communique: Communique, texte: str, serveur, modele: str, conditions: str = "") -> Lecture:
    """Lecture qui compte : une seule relecture, avec le deuxième ordre, puis l'entreprise est écartée."""
    motif = ""
    for ordre in (0, 1):
        try:
            lecture = lire(communique, texte, serveur, modele, ordre, conditions)
        except Panne:
            raise
        except Alerte as a:
            motif = str(a)
            continue
        if not lecture.fausses:
            return lecture
        motif = f"citation fausse pour {', '.join(lecture.fausses)}"
    raise Ecartee(f"{communique.ticker} : {motif}")
