"""Consigne donnée au modèle et format imposé à sa réponse."""

import json
import re

import yaml

from lecteur import RACINE

CRITERES = ("previsions", "demande", "benefice", "marges", "mauvaises_nouvelles")
ORDRES = tuple(CRITERES[i:] + CRITERES[:i] for i in range(len(CRITERES)))  # le premier est officiel, le deuxième sert à la relecture
NON_DIT = "NON DIT"
MOTS_MINIMUM = 5  # par citation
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
    valeurs = {"{texte}": neutraliser(texte), "{criteres}": _criteres(ordre)}
    return re.sub(r"\{texte\}|\{criteres\}", lambda m: valeurs[m[0]], modele)


def _litteral(texte: str) -> str:
    """Texte échappé une fois pour le JSON de la réponse, puis une fois pour la grammaire."""
    return json.dumps(json.dumps(texte, ensure_ascii=False)[1:-1], ensure_ascii=False)


def _regles_de_citation(texte: str) -> list[str]:
    """Une citation commence à n'importe quel mot, compte au moins cinq mots et suit le texte mot à mot jusqu'à la fin de la ligne.

    Le modèle choisit un passage : il ne peut ni le reformuler, ni en coller deux. `sN` est la suite possible à partir du mot N.
    """
    mots = [(m, i == 0) for ligne in texte.split("\n") for i, m in enumerate(ligne.split())]  # (mot, début de ligne)
    debuts, fin, compte = [], 0, 0
    for i, (mot, _) in enumerate(mots):
        while compte < MOTS_MINIMUM and fin < len(mots):
            compte += bool(re.search(r"\w", mots[fin][0]))
            fin += 1
        if compte < MOTS_MINIMUM:
            break
        if re.search(r"\w", mot):
            debuts.append(f"{_litteral(' '.join(m for m, _ in mots[i:fin]))} s{fin}")
            compte -= 1
    if not debuts:
        return [f'citation ::= "{NON_DIT}"']
    suites = [f's{i} ::= ""' if debut else f"s{i} ::= ({_litteral(' ' + mot)} s{i + 1})?" for i, (mot, debut) in enumerate(mots)]
    return [f'citation ::= "{NON_DIT}" | passage', f"passage ::= {' | '.join(debuts)}", *suites, f's{len(mots)} ::= ""']


def grammaire(ordre: tuple[str, ...], texte: str) -> str:
    """Grammaire GBNF : les cinq critères dans l'ordre, avec une citation prise dans `texte`, une raison, puis une note de 1 à 5."""
    objets = ' ",\\n" '.join(
        f'"{{\\"critere\\":\\"{nom}\\",\\"citation\\":\\"" citation "\\",\\"raison\\":\\"" raison "\\",\\"note\\":" [1-5] "}}"' for nom in ordre
    )
    return "\n".join([
        f'root ::= "[" {objets} "]"',
        f"raison ::= c{{0,{RAISON_MAX}}}",
        'c ::= [^"\\\\\\x00-\\x1F] | "\\\\" (["\\\\/bfnrt] | "u" [0-9a-fA-F]{4})',
        *_regles_de_citation(neutraliser(texte)),
    ]) + "\n"


def grammaire_du_brouillon(ordre: tuple[str, ...]) -> str:
    """Ce que le modèle écrit avant de répondre : pour chaque critère, les chiffres, la note et le passage. Trop court pour être coupé."""
    blocs = " ".join(f'"[{nom}]\\nfacts: " faits "\\ngrade: " [1-5] " because " motif "\\npassage: " extrait "\\n"' for nom in ordre)
    return "\n".join([f"root ::= {blocs}", "faits ::= [^\\n]{10,500}", "motif ::= [^\\n]{5,200}", "extrait ::= [^\\n]{5,250}"]) + "\n"
