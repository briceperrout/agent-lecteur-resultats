"""Pour chaque critère, seuls les passages qui parlent de lui peuvent être cités."""
import csv

import pytest

from lecteur.consigne import CRITERES
from lecteur.modele import RACINE
from lecteur.reperes import en_parle, passages, reperes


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
    # Mise au point 7 : erreurs restantes.
    ("previsions", "In addition, for 2026, Acme continues to expect the following:"),
    ("previsions", "The Company updated its fiscal year 2026 financial guidance. Details are summarized as follows:"),
    ("previsions", "Metric | FY 2027 Guidance as of August 6, 2026 | FY 2027 Guidance as of October 29, 2026 | Change"),
    ("benefice", "Acme today reported net income of $262 million, or $2.93 per share, and net income of $272 million, or $3.04 per share, excluding special items."),
    ("mauvaises_nouvelles", "Impairment of assets held for sale | — | — | 311 | 15"),
    ("mauvaises_nouvelles", "Restructuring and other costs | - | 12 | 3 | 15"),
    ("demande", "Announced the new Inline Security Service, delivering guardrails to its customers through a cloud-delivered service"),
    ("demande", "We just delivered our sixth quarter of positive comp sales and customers responded with strong growth in every region"),
    ("demande", "Includes a pre-tax charge of $16 million for the impairment of our bag business and higher volumes sold to customers"),
    # Mise au point 8 : erreurs sur les communiqués jamais lus.
    ("previsions", "Acme will host a live webcast of its quarterly earnings call to discuss its results, business outlook and other matters today at 8:00 a.m. ET."),
    ("demande", "Acme is a public utility engaged in the sale of natural gas to approximately 1.4 million customers throughout Michigan"),
    ("demande", "The breadth of our portfolio positions us to capitalize on the consumer demand for flavor in every sip and bite"),
    ("demande", "Acme continues to win new contract awards that align with its strengths in the Core. Notable highlights include the following:"),
    ("demande", "The Best Mobile Networks in America 2026. Coverage award based on 5G coverage. Reprinted with permission."),
    ("demande", "Demand deposits - interest-bearing | 63.7 | 62.4 | 46.0 | 1.3 | 2 | 17.7 | 39"),
    ("demande", "The Company will host a webcast today to discuss third quarter earnings and market conditions as well as the full-year outlook"),
    ("demande", "We consider these non-GAAP financial measures useful, and customers may see higher volumes in our recurring core business operating results"),
    ("benefice", "The company expects 2026 operating earnings of $3.45 to $3.69 per share and reaffirms existing operating earnings guidance."),
    ("benefice", "Income attributable to noncontrolling interest reflects elimination of the 25% minority interest and 3 other items"),
    ("benefice", "Tax 1 | Net Earnings | Pre-Tax Earnings | Tax 1 | Net Earnings"),
    ("marges", "Services and other gross margin | 70 | to | 100 | —"),
    ("marges", "Operating earnings (non-GAAP) for the three months were $1.1 billion ($1.28 per share), compared to $921 million ($1.06 per share)"),
    ("marges", "Packaging Solutions (PS) business segment operating profit (loss) was $427 million compared with $204 million in the second quarter"),
    ("mauvaises_nouvelles", "Litigation (recoveries)/charges, net | (47) | — Operating earnings | 753"),
    ("mauvaises_nouvelles", "1 Adjusted financial results are non-GAAP financial measures that exclude certain items, which include restructuring and severance costs"),
    ("mauvaises_nouvelles", "the effect of amortization or impairment of purchased intangibles on the combined ratio."),
    ("mauvaises_nouvelles", "contract termination fees, and costs to move operations from one location to another."),
    ("mauvaises_nouvelles", "2026 and 2025 represent estimated amounts due to our former parent, including those related to a tax litigation in Germany."),
    # Mise au point 9 : erreurs sur vingt autres communiqués jamais lus.
    ("previsions", "the expiration of EPTCs and tariffs, attain expected levels of patient volumes and revenues and service mix, and control the costs, (4)"),
    ("demande", "With strong performance across multiple businesses and a robust pipeline of innovation, we are well-positioned to deliver growth."),
    ("demande", "I remain confident in our strategy, fueled by our differentiated portfolio and strong pipeline of meaningful innovation."),
    ("demande", "About Acme. Acme is the global leader in connectivity. We build networks to support exponential growth in bandwidth demand."),
    ("demande", "Signed an exploration agreement with Libya’s National Oil Corporation in the Sirte Basin, advancing its growth strategy"),
    ("demande", "We have elected the practical expedient to not disclose remaining performance obligations for contracts with original terms of twelve months"),
    ("marges", "Reported segment margin | 24.3% | 24.9% | total"),
    # Mise au point 11.
    ("mauvaises_nouvelles", "The Board of Directors has declared a quarterly cash dividend of $1.10 per share, to be paid to shareholders who reached agreement"),
    # Mise au point 12.
    ("mauvaises_nouvelles", "Acquisition and integration costs | 0.00 | 0.00 | total | per share"),
    ("mauvaises_nouvelles", "Accumulated depletion, depreciation, amortization and impairment | (33,000) | (27,782) | total"),
    ("mauvaises_nouvelles", "Finally, $6 million of restructuring payments were reflected in other payments for the nine month period ended September 30, 2026."),
    ("previsions", "Decreases 2026 Adjusted Operating Expense Guidance to $830 to $845 million from $838 to $853 million"),
    ("previsions", "improved full-year cost guidance to $925 and $1,520 per ounce, respectively"),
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
    ("demande", "driven by continued global demand for our sleep solutions"),
    ("demande", "welcoming 2.6 million new customers in the quarter, of which a third were young"),
    ("demande", "Total corrugated products shipments were up 10.6% per day compared to last year"),
    ("demande", "During the quarter, signed leases for 580,000 square feet of comparable retail space"),
    ("mauvaises_nouvelles", "Restructuring costs | 184 | - | 184 | 12 | -"),
    ("previsions", "Net income per diluted share guidance | $4.23 to $4.27 | $4.22 to $4.30"),
    # Mise au point 8 : à garder.
    ("demande", "Warm weather in the quarter was holding back consumer demand in several regions."),
    ("demande", "with accelerating AI demand complemented by solid growth in automotive"),
    ("demande", "Announces contract awards worth $2 billion with a national operator"),
    ("mauvaises_nouvelles", "1 Reflect a noncash impairment charge of approximately $43.1 million related to a decision to cease operations"),
    ("mauvaises_nouvelles", "Acquisition-related expenses | 117 | 152 | — | total"),
    ("mauvaises_nouvelles", "Merger and integration | 55 | 69 | — | total"),
    ("mauvaises_nouvelles", "During the quarter we recognized goodwill and other asset impairment charges related to our business in China."),
    ("benefice", "Net income attributable to SLB of $735 million decreased 6% sequentially and 1% year on year"),
    # Mise au point 9 : à garder ou à trouver.
    ("demande", "all-time record net new ARR and our all-time record pipeline entering the fourth quarter"),
    ("demande", "Medical membership of approximately 44.9 million decreased by 487 thousand compared to the prior year"),
    ("demande", "Rated issuance volume was down 2% with lower leveraged finance issuance in the quarter"),
    ("demande", "ARR increased 8% year-over-year to $3.7 billion in the quarter"),
    ("demande", "End market conditions continuing to improve, and customers are ordering again"),
    ("marges", "Earnings increased primarily due to higher margins on refined product sales in the United States"),
    ("marges", "Operating margin of 14.8% increased 640 basis points and segment margin of 21.3% expanded 370 basis points"),
    ("mauvaises_nouvelles", "Net income was negatively impacted by $53 million from Loss on debt extinguishment"),
    ("mauvaises_nouvelles", "resulting in an unfavorable impact on income before income taxes of approximately $400 million"),
    # Mise au point 11.
    ("mauvaises_nouvelles", "Operating income included $14.4 million of transaction expenses related to the proposed merger"),
    ("mauvaises_nouvelles", "Lower profit due to unfavorable profit adjustments of $45 million on two programs"),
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
    """Sur les lots 2 et 3, la règle écarte plus de la moitié des citations non pertinentes et garde presque toutes les bonnes.

    Les trois bonnes perdues : un coût des ventes sans marge, un litige de l'an dernier, un titre de prévisions absent de la citation."""
    gardees = {"oui": [0, 0], "non": [0, 0]}
    for lot in (2, 3):
        with open(RACINE / f"essais/lot-{lot}/pertinence_claude-gemma.csv", encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                if r["citation"] != "NON DIT":
                    texte = ("Guidance\n" if r["critere"] == "previsions" else "") + r["citation"]
                    gardees[r["justifie"]][0] += bool(passages(r["critere"], texte))
                    gardees[r["justifie"]][1] += 1
    (bonnes, total_bonnes), (mauvaises, total_mauvaises) = gardees["oui"], gardees["non"]
    assert bonnes >= 55 and mauvaises / total_mauvaises <= 0.5, gardees


def test_une_phrase_exclue_ne_masque_pas_sa_voisine():
    texte = "Comp sales were up 2% this quarter. Warm weather was holding back consumer demand in several regions."
    assert cites("demande", texte) == ["Warm weather was holding back consumer demand"]
    assert en_parle("demande", texte)
    assert cites("benefice", "The company reaffirms its guidance for the year. Net income was $5 million compared to $4 million last year.")


def test_les_facteurs_de_risque_excluent_toute_la_ligne():
    assert cites("demande", "This release contains forward-looking statements. Lower demand for our products may hurt our results.") == []


def test_tous_les_criteres_ont_une_regle():
    for c in CRITERES:
        assert passages(c, "rien ici\nqui parle de quoi que ce soit") == []


def test_une_rangee_trop_courte_se_complete_avec_la_suite():
    texte = "Operating margin | 32.0% | 33.4%\nOther income was small\nMargin | 3%"
    assert cites("marges", texte) == ["Operating margin | 32.0% | 33.4% Other"]  # la dernière ligne n'a pas de suite


def test_le_tableau_des_flux_de_tresorerie_couvre_neuf_mois():
    texte = "Net income | $1,776.3 | $1,347.4\nAdjustments to reconcile net income to net cash provided by operating activities:\nDepreciation | 1 | 2"
    assert cites("benefice", texte) == []


def test_le_sujet_reste_pres_du_debut():
    texte = "Net sales decreased slightly, " + "with many words here, " * 20 + "and operating margin was 7% this quarter."
    assert cites("marges", texte)[0].startswith("with many") and all(len(x.split()) <= 40 for x in cites("marges", texte))


@pytest.mark.parametrize("critere, ligne, oblige", [
    ("demande", "Backlog increased 7% year over year to $19 billion this quarter.", True),
    ("demande", "KEYTRUDA grew 10% on higher global demand in most regions.", True),
    ("demande", "During the quarter, signed leases for 580,000 square feet of comparable retail space", True),
    ("demande", "welcoming 2.6 million new customers in the quarter, of which a third were young", False),
    ("mauvaises_nouvelles", "Restructuring and others | 12 | 0.07 | 16 | 0.09", True),
    ("mauvaises_nouvelles", "Goodwill impairment | — | 12 | 3 | 4", False),
    ("mauvaises_nouvelles", "Non-GAAP results exclude restructuring charges and litigation costs of any kind.", False),
    ("marges", "Operating margin | 32.0% | 33.4% | (140) bps", False),
    ("mauvaises_nouvelles", "Acquisition-related expenses | 117 | 152 | — | total", True),
    ("mauvaises_nouvelles", "Pension settlement charge | 187 | — | — | total", True),
    # Mise au point 11.
    ("mauvaises_nouvelles", "Operating income included $14.4 million of transaction expenses related to the proposed merger", True),
    ("mauvaises_nouvelles", "Lower profit due to unfavorable profit adjustments of $45 million on two programs", True),
    ("previsions", "Acme raises its full-year outlook after a record quarter for sales", True),
    ("previsions", "The company sees a sound outlook for sales of $4 billion next year", False),
    # Mise au point 9.
    ("mauvaises_nouvelles", "Restructuring charges and other initiative expenses (3) | 9 | 1 | 12 | 4", True),
    ("mauvaises_nouvelles", "Net income was negatively impacted by $53 million from Loss on debt extinguishment", True),
    ("mauvaises_nouvelles", "resulting in an unfavorable impact on income before income taxes of approximately $400 million", True),
    ("demande", "Medical membership of approximately 44.9 million decreased by 487 thousand compared to the prior year", True),
    ("demande", "ARR increased 8% year-over-year to $3.7 billion in the quarter", True),
    ("marges", "Earnings increased primarily due to higher margins on refined product sales in the United States", True),
])
def test_non_dit_interdit_quand_le_communique_en_parle_clairement(critere, ligne, oblige):
    assert en_parle(critere, ligne) is oblige
