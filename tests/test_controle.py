import json

import pytest

from lecteur import Alerte
from lecteur.consigne import CRITERES, ORDRES
from lecteur.controle import controler, total

TEXTE = """Vantel “Robotics” raised its full-year outlook to $5.40 per share – up from $5.00.
Orders increased 22 percent compared with last year.
Revenue | 1,234 | 1,100 | 12.2% | growth"""
BONNE = 'Vantel "Robotics" raised its full-year outlook'


def reponse(ordre=CRITERES, **changements):
    """Par critère : (citation, note)."""
    base = {c: ("NON DIT", 3) for c in ordre} | changements
    return json.dumps([{"critere": c, "citation": base[c][0], "raison": "r", "note": base[c][1]} for c in ordre])


def probas(ordre=CRITERES, **changements):
    return {c: {3: 1.0} for c in ordre} | changements


def une(citation, note=4, proba=None):
    notes = controler(reponse(previsions=(citation, note)), probas(previsions=proba or {note: 1.0}), TEXTE, CRITERES)
    return notes[0]


@pytest.mark.parametrize("citation", [
    BONNE,
    "Vantel “Robotics” raised its  full-year\noutlook",
    "outlook to $5.40 per share - up from $5.00",
    "outlook to $5.40 per share — up from $5.00",
    "up from $5.00. Orders increased 22 percent",
    "Revenue | 1,234 | 1,100 | 12.2% | growth",
])
def test_citation_exacte(citation):
    assert une(citation).exacte


@pytest.mark.parametrize("citation", [
    "outlook to $5.50 per share - up from $5.00",
    "vantel “Robotics” raised its full-year outlook",
    "Vantel “Robotics” lifted its full-year outlook",
    "raised its full-year",
    "",
    "Judge facts and figures, not tone",
    "non dit",
    "Revenue | 1,234 | 1,100",
    "ncreased 22 percent compared with last yea",
])
def test_citation_refusee(citation):
    assert not une(citation).exacte


def test_non_dit():
    dit = une("NON DIT", 3, {3: 0.5, 4: 0.5})
    assert dit.exacte and dit.note == 0 and dit.esperance == 0.0
    assert not une("NON DIT", 4).exacte


def test_conversion_et_esperance():
    n = une(BONNE, 4, {4: 0.6, 5: 0.3})
    assert n.note == 1 and round(n.esperance, 6) == 1.333333


def test_total():
    cite = (BONNE, 5)
    notes = controler(reponse(**dict.fromkeys(CRITERES, cite)), {c: {5: 0.9} for c in CRITERES}, TEXTE, CRITERES)
    assert total(notes) == 10.0
    notes = controler(reponse(previsions=(BONNE, 4)), probas(previsions={4: 0.6, 5: 0.3}), TEXTE, CRITERES)
    assert total(notes) == 1.333333


def test_autre_ordre():
    notes = controler(reponse(ORDRES[1]), probas(), TEXTE, ORDRES[1])
    assert [n.critere for n in notes] == list(ORDRES[1])


def test_total_refuse_un_critere_manquant():
    notes = controler(reponse(), probas(), TEXTE, CRITERES)
    with pytest.raises(Alerte):
        total(notes[:4])


@pytest.mark.parametrize("mauvaise", [
    reponse()[:-20],
    "[]",
    reponse(ORDRES[1]),
    reponse().replace("demande", "previsions"),
    reponse().replace('"note": 3', '"note": 6'),
    reponse().replace('"note": 3', '"note": true'),
    '{"a": 1}',
])
def test_format_refuse(mauvaise):
    with pytest.raises(Alerte, match="réponse"):
        controler(mauvaise, probas(), TEXTE, CRITERES)


@pytest.mark.parametrize("p", [{}, {4: 0.0}])
def test_probabilites_absentes(p):
    with pytest.raises(Alerte, match="probabilité"):
        controler(reponse(), {c: p for c in CRITERES}, TEXTE, CRITERES)


def test_citation_arretee_au_milieu_d_un_mot_par_la_limite_du_format():
    """Le format coupe à 1 000 caractères : le passage reste exact. Plus court, un mot tronqué est une erreur."""
    from lecteur.consigne import CITATION_MAX
    long = "alpha beta gamma delta epsilon " * 40
    limite = long[:CITATION_MAX]
    assert limite[-1].isalpha() and long[CITATION_MAX].isalpha()
    n = controler(reponse(previsions=(limite, 4)), probas(previsions={4: 1.0}), long, CRITERES)[0]
    assert n.exacte
    assert not controler(reponse(previsions=(limite[:-1], 4)), probas(previsions={4: 1.0}), long, CRITERES)[0].exacte


@pytest.mark.parametrize("texte, citation", [
    ("Revenue was $1,234 million in the third quarter", "234 million in the third quarter"),
    ("the margin for the quarter was 18.5% again", "the margin for the quarter was 18"),
    ("sales were down -5% in the third quarter", "5% in the third quarter"),
    ("sales changed by (5%) in the third quarter", "5%) in the third quarter"),
    ("orders in the quarter grew 22% again", "orders in the quarter grew 22"),
    ("revenue for the quarter was 1,234 million", "revenue for the quarter was 1"),
])
def test_un_nombre_ne_peut_pas_etre_tronque(texte, citation):
    n = controler(reponse(previsions=(citation, 4)), probas(previsions={4: 1.0}), texte, CRITERES)[0]
    assert not n.exacte


def test_nombre_en_fin_de_phrase():
    t = "We expect earnings per share of $5.40. Orders grew."
    assert controler(reponse(previsions=("expect earnings per share of $5.40", 4)), probas(previsions={4: 1.0}), t, CRITERES)[0].exacte


def test_caractere_impossible_a_enregistrer():
    mauvaise = reponse().replace('"raison": "r"', '"raison": "\\ud83d"', 1)
    with pytest.raises(Alerte, match="réponse"):
        controler(mauvaise, probas(), TEXTE, CRITERES)
