"""La seconde question : choisir le passage qui prouve le fait, ou aucun."""
import pytest

from lecteur import Alerte
from lecteur.controle import Note
from lecteur.relecture import appliquer, choix, consigne, grammaire
from lecteur.reperes import candidats, raccourcir

TEXTE = "\n".join([
    "Orders increased 22 percent compared with last year. The U.S. business was calm this quarter.",
    "Backlog reached $4 billion, up 9% this quarter.",
    "Net income | $120 | $100 | total",
    "Restructuring charges | 12 | 5 | 30 | 9",
    "Capital spending rose on new plants this year",
])
SLOGAN = "We are well positioned to win more customers in this strong market"
NOTES = [
    Note("previsions", 0, 0.0, "NON DIT", "rien", True),
    Note("demande", 1, 0.8, SLOGAN, "Demand is strong.", True),
    Note("benefice", 1, 1.1, "Net income | $120 | $100 | total", "Profit up.", True),
    Note("marges", 1, 1.0, "Operating margin | 12% | 10% | total", "Up.", True),
    Note("mauvaises_nouvelles", 0, 0.0, "NON DIT", "rien", True),
]


def test_candidats_par_phrase_et_par_rangee():
    assert candidats("demande", TEXTE) == ["Orders increased 22 percent compared with last year.", "Backlog reached $4 billion, up 9% this quarter."]
    assert candidats("mauvaises_nouvelles", TEXTE) == ["Restructuring charges | 12 | 5 | 30 | 9"]
    assert candidats("previsions", TEXTE) == []


def test_la_premiere_citation_est_toujours_proposee_sans_doublon():
    assert candidats("demande", TEXTE, [SLOGAN])[0] == SLOGAN
    assert len(candidats("demande", TEXTE, ["Orders increased 22 percent compared with last year."])) == 2


def test_au_plus_douze_candidats_les_plus_clairs_d_abord():
    texte = "\n".join(f"A legal matter number {i} was settled this year" for i in range(30)) + "\nImpairment of goodwill | 44 | 3 | total"
    c = candidats("mauvaises_nouvelles", texte)
    assert len(c) == 12 and "Impairment of goodwill | 44 | 3 | total" in c


def test_un_long_passage_est_coupe_a_la_phrase():
    assert raccourcir("Orders rose 4% at our U.S. plants this year. " + "Other words follow here. " * 30) == "Orders rose 4% at our U.S. plants this year."
    assert len(raccourcir("mot " * 90).split()) == 40
    assert raccourcir("Net income | $ | 4. | — | 5 | 6 words here now. Then more words follow here.") == "Net income | $ | 4. | — | 5 | 6 words here now."
    assert raccourcir("Up 4%. Orders rose in every region this year.") == "Up 4%. Orders rose in every region this year."  # cinq mots au moins


def test_ni_les_marges_ni_les_non_dit_ne_sont_relus():
    assert [d.critere for d in choix(NOTES, TEXTE)] == ["demande", "benefice"]


def test_consigne_et_format():
    d = choix(NOTES, TEXTE)
    q, g = consigne(NOTES, d), grammaire(d)
    assert f"Reason given for the grade: Demand is strong.\n(1) {SLOGAN}\n(2) Orders increased" in q and "{questions}" not in q and "[marges]" not in q
    assert '"[demande] passage 1 states: " motif ". Proof: " ("yes -> passage 1" | "no -> passage " ("0" | "2" | "3")) "\\n"' in g


BONNE = "[benefice] passage 1 states: net income up. Proof: yes -> passage 1\n"


def test_un_autre_passage_garde_la_note():
    n = {x.critere: x for x in appliquer(NOTES, choix(NOTES, TEXTE), "[demande] passage 1 states: a slogan. Proof: no -> passage 2\n" + BONNE, TEXTE)}
    assert n["demande"] == Note("demande", 1, 0.8, "Orders increased 22 percent compared with last year.", "Demand is strong.", True)
    assert [n[x.critere] for x in NOTES if x.critere != "demande"] == [x for x in NOTES if x.critere != "demande"]


def test_aucune_preuve_devient_non_dit():
    n = appliquer(NOTES, choix(NOTES, TEXTE), "[demande] passage 1 states: a slogan. Proof: no -> passage 0\n" + BONNE, TEXTE)
    assert n[1] == Note("demande", 0, 0.0, "NON DIT", "a slogan", True)


def test_un_passage_absent_du_texte_est_signale():
    n = appliquer(NOTES, choix(NOTES, TEXTE), "[demande] passage 1 states: a slogan. Proof: yes -> passage 1\n" + BONNE, TEXTE)
    assert not n[1].exacte  # le slogan n'est pas dans TEXTE


@pytest.mark.parametrize("reponse", ["", BONNE, BONNE + "[demande] passage 1 states: orders up. Proof: yes -> passage 1\n",
                                     "[demande] passage 1 states: orders up. Proof: no -> passage 9\n" + BONNE])
def test_reponse_inutilisable(reponse):
    with pytest.raises(Alerte, match="relecture"):
        appliquer(NOTES, choix(NOTES, TEXTE), reponse, TEXTE)


def test_non_dit_interdit_si_un_autre_passage_est_clair():
    dividende = "Our partners agreed to end a contract this year"
    notes = [Note("mauvaises_nouvelles", -1, -0.8, dividende, "r", True)]
    d = choix(notes, TEXTE)
    assert d[0].passages[1] == "Restructuring charges | 12 | 5 | 30 | 9" and d[0].preuve_certaine
    assert '("yes -> passage 1" | "no -> passage " ("2"))' in grammaire(d)
    with pytest.raises(Alerte, match="relecture"):
        appliquer(notes, d, "[mauvaises_nouvelles] passage 1 states: an old contract. Proof: no -> passage 0\n", TEXTE)
    seule = choix([Note("mauvaises_nouvelles", -1, -0.8, "Restructuring charges | 12 | 5 | 30 | 9", "r", True)], TEXTE)
    assert not seule[0].preuve_certaine  # la citation déjà refusée ne compte pas
    assert not any(x.preuve_certaine for x in choix(NOTES, TEXTE))  # un mot comme « demand » ne suffit pas
