"""Consigne donnée au modèle et format imposé à sa réponse."""

import json
import re

import yaml

from lecteur import RACINE
from lecteur.reperes import en_parle, passages, reperes

CRITERES = ("previsions", "demande", "benefice", "marges", "mauvaises_nouvelles")
ORDRES = tuple(CRITERES[i:] + CRITERES[:i] for i in range(len(CRITERES)))  # le premier est officiel, le deuxième sert à la relecture
NON_DIT = "NON DIT"
RAISON_MAX = 300  # caractères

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
    valeurs = {"{texte}": neutraliser(texte), "{criteres}": _criteres(ordre), "{reperes}": reperes(ordre, neutraliser(texte))}
    return re.sub(r"\{texte\}|\{criteres\}|\{reperes\}", lambda m: valeurs[m[0]], modele)


def _litteral(texte: str) -> str:
    """Texte échappé une fois pour le JSON de la réponse, puis une fois pour la grammaire."""
    return json.dumps(json.dumps(texte, ensure_ascii=False)[1:-1], ensure_ascii=False)


def _regles_de_citation(ordre: tuple[str, ...], texte: str) -> list[str]:
    """Chaque critère a ses propres débuts de passage : ceux qui parlent de lui, avec leurs chiffres. La suite va mot à mot jusqu'à la fin de la ligne.

    Le modèle choisit un passage : il ne peut ni le reformuler, ni en coller deux, ni citer une ligne hors sujet. `sN` est la suite possible à partir du mot N.
    """
    mots = [(m, i == 0) for ligne in texte.split("\n") for i, m in enumerate(ligne.split())]  # (mot, début de ligne)
    regles, utiles = [], set()
    for n, critere in enumerate(ordre):
        debuts = passages(critere, texte)
        utiles |= {fin for _, fin in debuts}
        reponses = []
        if debuts:
            regles.append(f"citation{n} ::= " + " | ".join(f"{_litteral(' '.join(m for m, _ in mots[a:b]))} s{b}" for a, b in debuts))
            reponses.append(f'citation{n} "\\",\\"raison\\":\\"" raison "\\",\\"note\\":" [1-5] "}}"')
        if not en_parle(critere, texte):  # sans preuve, la note est neutre
            reponses.append(f'"{NON_DIT}\\",\\"raison\\":\\"" raison "\\",\\"note\\":3}}"')
        regles.append(f"reponse{n} ::= " + " | ".join(reponses))
    suites, suivant = [], False
    for i in range(len(mots) + 1):
        if suivant or i in utiles:
            suivant = i < len(mots) and not mots[i][1]
            suites.append(f"s{i} ::= ({_litteral(' ' + mots[i][0])} s{i + 1})?" if suivant else f's{i} ::= ""')
    return regles + suites


def grammaire(ordre: tuple[str, ...], texte: str) -> str:
    """Grammaire GBNF : les cinq critères dans l'ordre, avec une citation prise dans `texte`, une raison, puis une note de 1 à 5."""
    objets = ' ",\\n" '.join(
        f'"{{\\"critere\\":\\"{nom}\\",\\"citation\\":\\"" reponse{n}' for n, nom in enumerate(ordre)
    )
    return "\n".join([
        f'root ::= "[" {objets} "]"',
        f"raison ::= c{{0,{RAISON_MAX}}}",
        'c ::= [^"\\\\\\x00-\\x1F] | "\\\\" (["\\\\/bfnrt] | "u" [0-9a-fA-F]{4})',
        *_regles_de_citation(ordre, neutraliser(texte)),
    ]) + "\n"


def grammaire_du_brouillon(ordre: tuple[str, ...]) -> str:
    """Ce que le modèle écrit avant de répondre : pour chaque critère, les chiffres, la note et le passage. Trop court pour être coupé."""
    blocs = " ".join(f'"[{nom}]\\nfacts: " faits "\\ngrade: " [1-5] " because " motif "\\npassage: " extrait "\\n"' for nom in ordre)
    return "\n".join([f"root ::= {blocs}", "faits ::= [^\\n]{10,500}", "motif ::= [^\\n]{5,200}", "extrait ::= [^\\n]{5,250}"]) + "\n"
