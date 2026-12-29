"""Seconde question : pour chaque critère, le modèle choisit le passage qui prouve le fait, ou aucun."""

import re
from dataclasses import dataclass, replace

import yaml

from lecteur import RACINE, Alerte
from lecteur.consigne import NON_DIT
from lecteur.controle import NEUTRE, Note, esperance
from lecteur.modele import Reponse
from lecteur.reperes import candidats, raccourcir

MARQUE = " grade "  # précède la note dans la réponse
MOTIF_MAX = 160  # caractères
LIGNE = re.compile(r"\[(\w+)\] (?:passage 1|best passage) states: (.*?)(?:\. Proof: (?:yes|no))? -> passage (\d+)(?: grade ([1-5]))?")


@dataclass(frozen=True)
class Choix:
    """Ce qui est demandé pour un critère."""
    critere: str
    passages: tuple[str, ...]
    note_demandee: bool  # la première réponse était « non dit » : un passage trouvé doit être noté


def choix(notes: list[Note], texte: str) -> list[Choix]:
    """Un critère sans aucun passage possible reste « non dit » : il n'est pas redemandé."""
    demandes = []
    for n in notes:
        premiere = [] if n.citation == NON_DIT else [raccourcir(n.citation)]
        if passages := candidats(n.critere, texte, premiere):
            demandes.append(Choix(n.critere, tuple(passages), n.citation == NON_DIT))
    return demandes


def consigne(notes: list[Note], demandes: list[Choix]) -> str:
    grille = yaml.safe_load((RACINE / "consigne/criteres.yaml").read_text(encoding="utf-8"))
    premieres, blocs = {n.critere: n for n in notes}, []
    for d in demandes:
        n, c = premieres[d.critere], grille[d.critere]
        if d.note_demandee:
            debut = [f"[{d.critere}] {c['titre']}. First answer: nothing found. If a passage is proof, choose it and grade it. Scale:", *(f"  {k} = {c[k]}" for k in range(1, 6))]
        else:
            debut = [f"[{d.critere}] {c['titre']}. First grade: {n.note + NEUTRE} on a scale from 1 (very bad) to 5 (very good). Reason: {n.raison}"]
        blocs.append("\n".join([*debut, *(f"({i}) {p}" for i, p in enumerate(d.passages, 1))]))
    return (RACINE / "consigne/relecture.txt").read_text(encoding="utf-8").strip().replace("{questions}", "\n\n".join(blocs))


def _choix_de(numeros: range | list[int]) -> str:
    return "(" + " | ".join(f'"{i}"' for i in numeros) + ")"


def grammaire(demandes: list[Choix]) -> str:
    """Un passage déjà jugé probant ne peut pas être échangé : seule une réponse « no » ouvre le choix."""
    lignes = []
    for d in demandes:
        n = len(d.passages)
        if d.note_demandee:
            lignes.append(f'"[{d.critere}] best passage states: " motif " -> passage " {_choix_de(range(n + 1))} "{MARQUE}" [1-5] "\\n"')
        else:
            autres = _choix_de([0, *range(2, n + 1)])
            lignes.append(f'"[{d.critere}] passage 1 states: " motif ". Proof: " ("yes -> passage 1" | "no -> passage " {autres}) "\\n"')
    return f"root ::= {' '.join(lignes)}\nmotif ::= [^\\n>]{{5,{MOTIF_MAX}}}\n"


def relire(notes: list[Note], texte: str, serveur) -> tuple[list[Note], Reponse | None]:
    """`texte` est celui que le modèle a reçu."""
    if not (demandes := choix(notes, texte)):
        return notes, None
    r = serveur.choisir(consigne(notes, demandes), grammaire(demandes), MARQUE)
    return appliquer(notes, demandes, r.texte, r.probabilites), r


def appliquer(notes: list[Note], demandes: list[Choix], reponse: str, probabilites: list[dict[int, float]]) -> list[Note]:
    """La première note reste, sauf dans deux cas : aucune preuve, ou une preuve trouvée après un « non dit »."""
    trouvees = [m.groups() for m in map(LIGNE.fullmatch, reponse.strip().split("\n")) if m]
    if [t[0] for t in trouvees] != [d.critere for d in demandes] or len(probabilites) != sum(d.note_demandee for d in demandes):
        raise Alerte("relecture mal formée ou incomplète")
    corrigees, suite = {n.critere: n for n in notes}, iter(probabilites)
    for d, (critere, motif, numero, note) in zip(demandes, trouvees, strict=True):
        p, n = next(suite) if d.note_demandee else None, corrigees[critere]
        if int(numero) > len(d.passages):
            raise Alerte("relecture : passage inconnu")
        if int(numero) == 0:
            corrigees[critere] = replace(n, note=0, esperance=0.0, citation=NON_DIT, raison=motif, exacte=True)
            continue
        n = replace(n, citation=d.passages[int(numero) - 1])
        corrigees[critere] = replace(n, note=int(note) - NEUTRE, esperance=esperance(critere, p), raison=motif) if d.note_demandee else n
    return [corrigees[n.critere] for n in notes]
