"""Consigne donnée au modèle et format imposé à sa réponse."""

import re

import yaml

from lecteur import RACINE

CRITERES = ("previsions", "demande", "benefice", "marges", "mauvaises_nouvelles")
ORDRES = tuple(CRITERES[i:] + CRITERES[:i] for i in range(len(CRITERES)))  # le premier est officiel, le deuxième sert à la relecture
NON_DIT = "NON DIT"
CITATION_MAX, RAISON_MAX = 1000, 300  # caractères

DEBUT_DE_BLOC = re.compile(r"<(?=\s*/?\s*release)", re.I)
BALISE = re.compile(r"<([/|A-Za-z_][^<>\n]{0,80})>")


def neutraliser(texte: str) -> str:
    """Les balises du communiqué deviennent du texte ordinaire : elles ne peuvent ni fermer le bloc, ni imiter un message."""
    return DEBUT_DE_BLOC.sub("[", BALISE.sub(r"[\1]", texte))


def _criteres(ordre: tuple[str, ...]) -> str:
    grille = yaml.safe_load((RACINE / "consigne/criteres.yaml").read_text(encoding="utf-8"))
    blocs = []
    for nom in ordre:
        c = grille[nom]
        blocs.append("\n".join([f"[{nom}] {c['titre']}. {c['regle']}", *(f"  {n} = {c[n]}" for n in range(1, 6))]))
    return "\n\n".join(blocs)


def consigne(texte: str, ordre: tuple[str, ...]) -> str:
    modele = (RACINE / "consigne/consigne.txt").read_text(encoding="utf-8").strip()
    valeurs = {"{texte}": neutraliser(texte), "{criteres}": _criteres(ordre)}
    return re.sub(r"\{texte\}|\{criteres\}", lambda m: valeurs[m[0]], modele)


def grammaire(ordre: tuple[str, ...]) -> str:
    """Grammaire GBNF : les cinq critères dans l'ordre, avec citation, raison, puis note de 1 à 5."""
    objets = ' ",\\n" '.join(
        f'"{{\\"critere\\":\\"{nom}\\",\\"citation\\":\\"" citation "\\",\\"raison\\":\\"" raison "\\",\\"note\\":" [1-5] "}}"' for nom in ordre
    )
    return "\n".join([
        f'root ::= "[" {objets} "]"',
        f"citation ::= c{{0,{CITATION_MAX}}}",
        f"raison ::= c{{0,{RAISON_MAX}}}",
        'c ::= [^"\\\\\\x00-\\x1F] | "\\\\" (["\\\\/bfnrt] | "u" [0-9a-fA-F]{4})',
    ]) + "\n"
