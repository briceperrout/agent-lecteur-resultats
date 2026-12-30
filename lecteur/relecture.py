"""Seconde question : la citation prouve-t-elle le fait ? Sinon, le modèle choisit un autre passage, ou aucun."""

import re
from dataclasses import dataclass, replace

import yaml

from lecteur import RACINE, Alerte
from lecteur.consigne import NON_DIT
from lecteur.controle import Note, exacte
from lecteur.reperes import candidats, est_clair, raccourcir

# Mise au point du 29 décembre 2026 : sur les marges et sur les « non dit », la seconde question abîmait plus de citations qu'elle n'en corrigeait.
RELUS = ("previsions", "demande", "benefice", "mauvaises_nouvelles")
MOTIF_MAX = 160  # caractères
LIGNE = re.compile(r"\[(\w+)\] passage 1 states: (.*)\. Proof: (yes|no) -> passage (\d+)")


@dataclass(frozen=True)
class Choix:
    critere: str
    passages: tuple[str, ...]  # le premier est la citation actuelle

    @property
    def preuve_certaine(self) -> bool:
        """Un autre passage parle sans ambiguïté du critère : « non dit » serait faux. Pour la demande, un mot ne suffit pas."""
        return self.critere != "demande" and any(est_clair(self.critere, p) for p in self.passages[1:])


def choix(notes: list[Note], texte: str) -> list[Choix]:
    return [Choix(n.critere, tuple(candidats(n.critere, texte, [raccourcir(n.citation)])))
            for n in notes if n.critere in RELUS and n.citation != NON_DIT]


def consigne(notes: list[Note], demandes: list[Choix]) -> str:
    grille = yaml.safe_load((RACINE / "consigne/criteres.yaml").read_text(encoding="utf-8"))
    premieres, blocs = {n.critere: n for n in notes}, []
    for d in demandes:
        blocs.append("\n".join([f"[{d.critere}] {grille[d.critere]['titre']}. Reason given for the grade: {premieres[d.critere].raison}",
                                *(f"({i}) {p}" for i, p in enumerate(d.passages, 1))]))
    return (RACINE / "consigne/relecture.txt").read_text(encoding="utf-8").strip().replace("{questions}", "\n\n".join(blocs))


def grammaire(demandes: list[Choix]) -> str:
    """Un passage jugé probant ne peut pas être échangé : seule une réponse « no » ouvre le choix."""
    lignes = []
    for d in demandes:
        autres = " | ".join(f'"{i}"' for i in [*([] if d.preuve_certaine else [0]), *range(2, len(d.passages) + 1)])
        lignes.append(f'"[{d.critere}] passage 1 states: " motif ". Proof: " ("yes -> passage 1" | "no -> passage " ({autres})) "\\n"')
    return f"root ::= {' '.join(lignes)}\nmotif ::= [^\\n>]{{5,{MOTIF_MAX}}}\n"


def appliquer(notes: list[Note], demandes: list[Choix], reponse: str, texte: str) -> list[Note]:
    """La note ne change que dans un cas : aucun passage ne la prouve, et elle devient « non dit »."""
    trouvees = [m.groups() for m in map(LIGNE.fullmatch, reponse.strip().split("\n")) if m]
    if [t[0] for t in trouvees] != [d.critere for d in demandes]:
        raise Alerte("relecture mal formée ou incomplète")
    corrigees = {n.critere: n for n in notes}
    for d, (critere, motif, _, numero) in zip(demandes, trouvees, strict=True):
        i, n = int(numero), corrigees[critere]
        if i > len(d.passages) or not i and d.preuve_certaine:
            raise Alerte("relecture : passage inconnu")
        passage = d.passages[i - 1]
        corrigees[critere] = replace(n, citation=passage, exacte=exacte(passage, texte)) if i else replace(n, note=0, esperance=0.0, citation=NON_DIT, raison=motif)
    return [corrigees[n.critere] for n in notes]
