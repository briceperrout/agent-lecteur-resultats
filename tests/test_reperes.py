"""Pour chaque critère, seuls les passages qui parlent de lui peuvent être cités."""
import csv

import pytest

from lecteur.consigne import CRITERES
from lecteur.modele import RACINE
from lecteur.reperes import passages, reperes


def cites(critere, texte):
    """Débuts de passage autorisés, sous forme de texte."""
    mots = [m for l in texte.split("\n") for m in l.split()]
    return [" ".join(mots[a:b]) for a, b in passages(critere, texte)]


@pytest.mark.parametrize("critere, ligne", [
    ("previsions", "Full Year 2026 Guidance | Revised Guidance | Prior Guidance"),  # en-tête : une année n'est pas un chiffre
    ("previsions", "2026 Guidance Production | Q4 2026 | Full Year 2026"),
    ("demande", "Acme’s sales for the third quarter were $9,404 million, up 9% versus prior year"),
    ("demande", "Our strong business momentum gives us the confidence to raise our full-year view."),
    ("benefice", "Net income | $1,776.3 | $1,347.4 Adjustments to reconcile net income to net cash provided by operating activities:"),
    ("benefice", "Net income from continuing operations—as reported | 160.8 | 128.6 | 145.1 | approx | $171"),
    ("benefice", "As Reported Operating margin also reflects the year-over-year decrease in restructuring charges of $45 million."),
    ("benefice", "Net income for the first nine months of 2026 was $736 million compared to $3,010 million"),
    ("marges", "Adjusted EBITDA (a) | $1,143 | $1,328 | $(185)"),
    ("marges", "Earnings (Loss) from Continuing Operations | $(1,097) | $(426) | $(12)"),
    ("marges", "Operating income as a percentage of sales (operating margin) of approximately 11.1% (previously 11.2%)"),
    ("mauvaises_nouvelles", "Closed the previously announced divestiture of the software business this quarter."),
])
def test_passages_refuses(critere, ligne):
    assert cites(critere, ligne) == []


@pytest.mark.parametrize("critere, ligne", [
    ("previsions", "The company now expects sales of $92.5 billion, previously $92.0 billion"),
    ("previsions", "allowing us to raise our 2026 billings guidance for the third time this year"),
    ("previsions", "As a result, the company is withdrawing its full year outlook for the time being"),
    ("demande", "Orders | $2,339 | $1,533 | $8,126 | $5,452 | total"),
    ("demande", "reflecting broad-based demand across our entire portfolio"),
    ("benefice", "Net income | $262.3 | $226.9 | $625.3 | $672.3"),
    ("benefice", "Net income was $1.2 billion and $736 million for the three and nine months ended September 30, 2026"),
    ("marges", "Operating margin | 32.0% | 33.4% | (140) bps"),
    ("marges", "Income from operations | 385.3 | 324.5 | total"),
    ("mauvaises_nouvelles", "Restructuring and others | 12 | 0.07 | 16 | 0.09"),
])
def test_passages_acceptes(critere, ligne):
    assert ligne in cites(critere, ligne) or cites(critere, ligne) and ligne.startswith(cites(critere, ligne)[0])


def test_le_debut_impose_contient_le_sujet_et_les_chiffres():
    ligne = "In a quarter marked by many changes, operating margin rose to 22.5% from 16.7% a year earlier, thanks to scale."
    assert cites("marges", ligne) == [
        "In a quarter marked by many changes, operating margin rose to 22.5%", "operating margin rose to 22.5%"]


def test_une_ligne_de_tableau_sous_un_titre_de_previsions():
    texte = "Outlook for 2026\n | New | Previous\nTotal | 21% - 22% | 20% - 22%\nOther words without figures at all"
    assert cites("previsions", texte) == ["Total | 21% - 22% | 20% - 22%"]


def test_reperes_pour_la_consigne():
    texte = "Acme reports results\nBacklog rose 12% to $4.5 billion this year.\nNet income | $120 | $100 | total\nBacklog rose 12% to $4.5 billion this year."
    r = reperes(("demande", "benefice", "marges"), texte)
    assert r == ("[demande]\n- Backlog rose 12% to $4.5 billion this year.\n[benefice]\n- Net income | $120 | $100 | total\n[marges]\n- none found")
    long = "\n".join(f"Orders rose {i}% against last year, a very good sign." for i in range(3, 40))
    assert reperes(("demande",), long).count("\n") == 8 and max(map(len, reperes(("demande",), "Orders rose 4% " + "x " * 900).split("\n"))) <= 310


def test_les_citations_deja_jugees():
    """Sur les lots 2 et 3, la règle écarte plus de la moitié des citations non pertinentes et garde presque toutes les bonnes."""
    gardees = {"oui": [0, 0], "non": [0, 0]}
    for lot in (2, 3):
        with open(RACINE / f"essais/lot-{lot}/pertinence_claude-gemma.csv", encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                if r["citation"] != "NON DIT":
                    texte = ("Guidance\n" if r["critere"] == "previsions" else "") + r["citation"]
                    gardees[r["justifie"]][0] += bool(passages(r["critere"], texte))
                    gardees[r["justifie"]][1] += 1
    (bonnes, total_bonnes), (mauvaises, total_mauvaises) = gardees["oui"], gardees["non"]
    assert bonnes / total_bonnes >= 0.95 and mauvaises / total_mauvaises <= 0.5, gardees


def test_tous_les_criteres_ont_une_regle():
    for c in CRITERES:
        assert passages(c, "rien ici\nqui parle de quoi que ce soit") == []


def test_une_rangee_trop_courte_se_complete_avec_la_suite():
    texte = "Operating margin | 32.0% | 33.4%\nOther income was small\nMargin | 3%"
    assert cites("marges", texte) == ["Operating margin | 32.0% | 33.4% Other"]  # la dernière ligne n'a pas de suite
