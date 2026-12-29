import json
from dataclasses import replace
from datetime import datetime

import pytest

from lecteur import Alerte, Panne
from lecteur.consigne import CRITERES, ORDRES
from lecteur.extraction import empreinte
from lecteur.lecture import Lecture, lire, lire_officiel, rejouer
from lecteur.modele import Reponse
from lecteur.sec import NEW_YORK, Communique
from tests.relit import Confirme

C = Communique(7, "VTL", "0-26-1", datetime(2026, 11, 5, 16, 15, tzinfo=NEW_YORK), "https://www.sec.gov/x.htm")
BONNE = "Orders increased 22 percent compared with last year"
TEXTE = f"Vantel results\n{BONNE}.\n" + "\n".join(f"ligne {i} secret-du-texte" for i in range(50))


def reponse(ordre, citation=BONNE, note=5):
    contenu = [{"critere": c, "citation": "NON DIT", "raison": "r", "note": 3} for c in ordre]
    contenu[list(ordre).index("demande")] |= {"citation": citation, "note": note}
    return Reponse(json.dumps(contenu), [{x["note"]: 0.9} for x in contenu], 12.5)


class FauxServeur(Confirme):
    reglages = {"limite_texte": 10_000}

    def __init__(self, *suite):
        self.suite, self.consignes = list(suite), []

    def compter(self, t):
        return len(t.split())

    def demander(self, consigne, grammaire, brouillon):
        self.consignes.append((consigne, grammaire, brouillon))
        r = self.suite.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def test_premiere_reponse_correcte():
    s = FauxServeur(reponse(ORDRES[0]))
    r = lire_officiel(C, TEXTE, s, "qwen")
    assert len(s.consignes) == 1 and (r.ordre, r.total, r.modele, r.coupe) == (0, 2.0, "qwen", False)
    assert r.empreinte == empreinte(TEXTE) and r.communique == C


@pytest.mark.parametrize("premiere", [reponse(ORDRES[0], "Orders increased 99 percent compared with last year"), Alerte("réponse coupée avant la fin"),
                                      Reponse("[", [], 1.0)])
def test_relecture_avec_le_deuxieme_ordre(premiere):
    s = FauxServeur(premiere, reponse(ORDRES[1]))
    r = lire_officiel(C, TEXTE, s, "qwen")
    assert (r.ordre, r.total) == (1, 2.0)
    assert [n.critere for n in r.notes] == list(ORDRES[1])
    assert s.consignes[0][1] != s.consignes[1][1] and s.consignes[0][2] != s.consignes[1][2]


def test_deux_echecs():
    faux = "Orders increased 99 percent compared with last year"
    s = FauxServeur(reponse(ORDRES[0], faux), reponse(ORDRES[1], faux))
    with pytest.raises(Alerte, match="VTL : citation fausse pour demande"):
        lire_officiel(C, TEXTE, s, "qwen")
    assert s.suite == []


def test_une_panne_n_est_pas_un_echec_de_lecture():
    s = FauxServeur(Panne("serveur arrêté"), reponse(ORDRES[1]))
    with pytest.raises(Panne):
        lire_officiel(C, TEXTE, s, "qwen")
    assert len(s.suite) == 1


def test_lire_garde_une_citation_fausse_en_la_signalant():
    r = lire(C, TEXTE, FauxServeur(reponse(ORDRES[3], "Orders increased 99 percent compared with last year")), "qwen", 3)
    assert r.ordre == 3 and [n.critere for n in r.notes if not n.exacte] == ["demande"]


def test_texte_trop_long_coupe_et_signale():
    s = FauxServeur(reponse(ORDRES[0]))
    s.reglages = {"limite_texte": 20}
    r = lire(C, TEXTE, s, "qwen")
    assert r.coupe and "ligne 49" not in s.consignes[0][0]
    assert r.empreinte == empreinte(TEXTE)


def test_citation_prise_dans_la_partie_coupee_est_fausse():
    s = FauxServeur(reponse(CRITERES, "ligne 48 secret-du-texte ligne 49 secret-du-texte"))
    s.reglages = {"limite_texte": 20}
    assert not all(n.exacte for n in lire(C, TEXTE, s, "qwen").notes)


def test_ligne_archivee_relue_a_l_identique_et_sans_texte_complet():
    r = lire(C, TEXTE, FauxServeur(reponse(ORDRES[0])), "qwen")
    ligne = r.en_ligne()
    assert "\n" not in ligne and "secret-du-texte" not in ligne
    assert Lecture.depuis_ligne(ligne) == r


def test_rejouer_sans_le_modele(monkeypatch):
    s = FauxServeur(reponse(ORDRES[0]))
    s.reglages = {"limite_texte": 20}
    r = Lecture.depuis_ligne(lire(C, TEXTE, s, "qwen").en_ligne())
    assert rejouer(r, TEXTE) is None
    assert rejouer(r, TEXTE + "x") == "le texte extrait a changé"
    monkeypatch.setattr("lecteur.lecture.grammaire", lambda o, t: "autre")
    assert rejouer(r, TEXTE) == "la question posée au modèle a changé"
    monkeypatch.undo()
    monkeypatch.setattr("lecteur.lecture.appliquer", lambda *a: [])
    assert rejouer(r, TEXTE) == "les notes ont changé"


def test_rejouer_compare_aussi_le_total_et_la_coupe(monkeypatch):
    s = FauxServeur(reponse(ORDRES[0]))
    s.reglages = {"limite_texte": 20}
    r = lire(C, TEXTE, s, "qwen")
    monkeypatch.setattr("lecteur.lecture.total", lambda notes: 10.0)
    assert rejouer(r, TEXTE) == "le total a changé"
    monkeypatch.undo()
    monkeypatch.setattr("lecteur.lecture.couper", lambda t, limite, compter: (t[:50], True))
    assert rejouer(r, TEXTE) == "la coupe du texte a changé"


def test_deux_echecs_ecartent_mais_pas_une_panne():
    from lecteur.lecture import Ecartee
    with pytest.raises(Ecartee, match="VTL : réponse coupée"):
        lire_officiel(C, TEXTE, FauxServeur(Alerte("réponse coupée"), Alerte("réponse coupée")), "qwen")
    with pytest.raises(Panne):
        lire_officiel(C, TEXTE, FauxServeur(Panne("serveur arrêté")), "qwen")


def test_la_seconde_question_corrige_archive_et_se_rejoue():
    texte = TEXTE + "\nBacklog reached $4 billion, up 9% this quarter."
    s = FauxServeur(reponse(ORDRES[0]))
    s.choisir = lambda q, g: ("[demande] passage 1 states: old orders. Proof: no -> passage 2\n", 30.0)
    r = lire(C, texte, s, "qwen")
    n = {x.critere: x for x in r.notes}["demande"]
    assert n.citation == "Backlog reached $4 billion, up 9% this quarter." and n.exacte and (r.total, r.secondes) == (2.0, 42.5)
    assert Lecture.depuis_ligne(r.en_ligne()) == r and rejouer(r, texte) is None
    assert rejouer(replace(r, relecture=r.relecture.replace("2\n", "0\n")), texte) == "les notes ont changé"
    assert rejouer(replace(r, question_de_relecture="x"), texte) == "la seconde question a changé"


def test_une_relecture_illisible_fait_relire_dans_l_autre_ordre():
    s = FauxServeur(reponse(ORDRES[0]), reponse(ORDRES[1]))
    suite = iter([("", 1.0), Confirme().choisir("", '"[demande] passage 1 states: "')])
    s.choisir = lambda q, g: next(suite)
    assert lire_officiel(C, TEXTE, s, "qwen").ordre == 1


def test_pas_de_seconde_question_apres_une_citation_fausse_ou_si_tout_est_non_dit():
    for r in (reponse(ORDRES[0], "Orders increased 99 percent compared with last year"), reponse(ORDRES[0], "NON DIT", 3)):
        s = FauxServeur(r)
        s.choisir = None
        assert lire(C, TEXTE, s, "qwen").relecture == ""
