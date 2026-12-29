"""La seconde question : choisir le passage qui prouve le fait, ou aucun."""
import pytest

from lecteur import Alerte
from lecteur.controle import Note
from lecteur.modele import Reponse, probabilites_apres
from lecteur.relecture import appliquer, choix, consigne, grammaire, relire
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
    assert raccourcir("Up 4%. Orders rose in every region this year.") == "Up 4%. Orders rose in every region this year."  # cinq mots au moins


def test_un_critere_sans_passage_n_est_pas_redemande():
    assert [(d.critere, d.note_demandee) for d in choix(NOTES, TEXTE)] == [("demande", False), ("benefice", False), ("mauvaises_nouvelles", True)]


def test_consigne_et_format():
    d = choix(NOTES, TEXTE)
    q, g = consigne(NOTES, d), grammaire(d)
    assert f"(1) {SLOGAN}\n(2) Orders increased" in q and "First grade: 4 " in q and "Reason: Demand is strong." in q
    assert "[previsions]" not in q and "{questions}" not in q and "First answer: nothing found" in q
    assert '"[demande] passage 1 states: " motif ". Proof: " ("yes -> passage 1" | "no -> passage " ("0" | "2" | "3")) "\\n"' in g
    assert '"[mauvaises_nouvelles] best passage states: " motif " -> passage " ("0" | "1") " grade " [1-5] "\\n"' in g


def test_appliquer():
    d = choix(NOTES, TEXTE)
    r = "[demande] passage 1 states: orders up 22%. Proof: no -> passage 2\n[benefice] passage 1 states: net income up. Proof: yes -> passage 1\n[mauvaises_nouvelles] best passage states: a small charge -> passage 1 grade 2\n"
    n = {x.critere: x for x in appliquer(NOTES, d, r, [{2: 0.6, 1: 0.2, 3: 0.2}])}
    assert n["demande"] == Note("demande", 1, 0.8, "Orders increased 22 percent compared with last year.", "Demand is strong.", True)
    assert n["benefice"] == NOTES[2] and n["previsions"] == NOTES[0]
    m = n["mauvaises_nouvelles"]
    assert (m.note, m.citation, m.raison) == (-1, "Restructuring charges | 12 | 5 | 30 | 9", "a small charge") and m.esperance == pytest.approx(-1.0)


def test_aucune_preuve_devient_non_dit():
    d = choix(NOTES, TEXTE)
    r = "[demande] passage 1 states: only a slogan. Proof: no -> passage 0\n[benefice] passage 1 states: net income up. Proof: yes -> passage 1\n[mauvaises_nouvelles] best passage states: nothing real -> passage 0 grade 3\n"
    n = {x.critere: x for x in appliquer(NOTES, d, r, [{3: 1.0}])}
    assert (n["demande"].note, n["demande"].esperance, n["demande"].citation) == (0, 0.0, "NON DIT") and n["mauvaises_nouvelles"].citation == "NON DIT"


@pytest.mark.parametrize("reponse, probabilites", [
    ("[demande] passage 1 states: x y z. Proof: no -> passage 2\n", []),
    ("[benefice] passage 1 states: net income. Proof: yes -> passage 1\n[demande] passage 1 states: orders. Proof: yes -> passage 1\n[mauvaises_nouvelles] best passage states: charge -> passage 1 grade 2\n", [{2: 1.0}]),
    ("[demande] passage 1 states: orders. Proof: no -> passage 9\n[benefice] passage 1 states: net income. Proof: yes -> passage 1\n[mauvaises_nouvelles] best passage states: charge -> passage 1 grade 2\n", [{2: 1.0}]),
    ("[demande] passage 1 states: orders. Proof: yes -> passage 1\n[benefice] passage 1 states: net income. Proof: yes -> passage 1\n[mauvaises_nouvelles] best passage states: charge -> passage 1 grade 2\n", []),
])
def test_reponse_inutilisable(reponse, probabilites):
    with pytest.raises(Alerte, match="relecture"):
        appliquer(NOTES, choix(NOTES, TEXTE), reponse, probabilites)


class Serveur:
    def __init__(self, texte, probabilites):
        self.reponse, self.demandes = Reponse(texte, probabilites, 3.0), []

    def choisir(self, *question):
        self.demandes.append(question)
        return self.reponse


def test_relire():
    s = Serveur("[demande] passage 1 states: orders up. Proof: no -> passage 2\n[benefice] passage 1 states: net income up. Proof: yes -> passage 1\n[mauvaises_nouvelles] best passage states: charge -> passage 1 grade 2\n", [{2: 1.0}])
    notes, r = relire(NOTES, TEXTE, s)
    assert [n.note for n in notes] == [0, 1, 1, -1] and r is s.reponse and s.demandes[0][2] == " grade "
    muet = Serveur("", [])
    assert relire(NOTES[:1], TEXTE, muet) == (NOTES[:1], None) and muet.demandes == []


@pytest.mark.parametrize("jetons", [["-> passage 1", " grade", " ", "2", "\n"], ["-> passage 1", " grade", " 2", "\n"]])
def test_probabilite_de_la_note_apres_la_marque(jetons):
    suite = [{"token": t, "top_logprobs": [{"token": t, "logprob": -0.1}, {"token": t.replace("2", "3"), "logprob": -3.0}, {"token": "x", "logprob": -4.0}]} for t in jetons]
    (p,) = probabilites_apres(suite, " grade ")
    assert set(p) == {2, 3} and p[2] == pytest.approx(0.905, abs=0.001)


def test_relire_une_lecture_archivee():
    from tests.test_lecture import C
    from lecteur.essais import relire_lecture
    from lecteur.lecture import Lecture
    notes = [*NOTES, Note("marges", 0, 0.0, "NON DIT", "rien", True)]
    x = Lecture(C, "gemma", 0, "e", False, len(TEXTE), "c", "q", notes, 1.9, "", [], 1.0)
    s = Serveur("[demande] passage 1 states: slogans only. Proof: no -> passage 0\n[benefice] passage 1 states: net income up. Proof: yes -> passage 1\n[mauvaises_nouvelles] best passage states: charge -> passage 1 grade 2\n", [{2: 1.0}])
    d = relire_lecture(x, TEXTE, s)
    assert d["total"] == pytest.approx(0.1) and d["total_avant"] == 1.9 and d["secondes"] == 3.0
    assert d["ecartes"] == {"previsions": [], "demande": [SLOGAN, "Orders increased 22 percent compared with last year.", "Backlog reached $4 billion, up 9% this quarter."], "marges": []}
