import pytest

from lecteur import Alerte
from lecteur.registre import Refus, ajouter, ecarts_d_ajout, etat, ligne_lecture, ligne_refus
from tests.saison import CONTACT, communique, lue, projet


def refusee(cik, jour, definitif):
    c = communique(cik, jour)
    return Refus(cik, c.ticker, c.accession, c.depose_le, "motif", definitif)


@pytest.fixture
def saison_avec(tmp_path):
    c = projet(tmp_path)
    s = c.saisons[0]

    def remplir(*resultats):
        d = c.dossier / "saisons" / s.decision.isoformat()
        for x in resultats:
            refus = isinstance(x, Refus)
            ajouter(d / ("refus.jsonl" if refus else "lectures.jsonl"), [ligne_refus(x) if refus else ligne_lecture(x)], CONTACT)
        return etat(c, s)
    return remplir


def test_saison_vide(saison_avec):
    e = saison_avec()
    assert (e.notees, e.refus, e.connus, e.definitifs) == ({}, {}, set(), set())


def test_le_dernier_communique_compte(saison_avec):
    e = saison_avec(lue(7, "2027-05-10", -1.0), lue(7, "2027-04-20", 3.0))  # même enregistrés dans le désordre
    assert e.notees[7].total == -1 and e.connus == {"7-2027-05-10", "7-2027-04-20"}


def test_un_dernier_communique_refuse_retire_l_ancienne_note(saison_avec):
    e = saison_avec(lue(7, "2027-04-20", 3.0), refusee(7, "2027-05-10", False))
    assert 7 not in e.notees and 7 in e.refus and 7 not in e.definitifs


def test_un_communique_plus_recent_remplace_un_refus_simple(saison_avec):
    e = saison_avec(refusee(7, "2027-04-20", False), lue(7, "2027-05-10", 3.0))
    assert e.notees[7].total == 3 and 7 not in e.refus


def test_deux_lectures_fausses_ecartent_pour_toute_la_saison(saison_avec):
    e = saison_avec(refusee(7, "2027-04-20", True), lue(7, "2027-05-10", 3.0))
    assert 7 not in e.notees and 7 in e.refus and e.definitifs == {7}


@pytest.mark.parametrize("texte", [CONTACT, CONTACT.upper(), "a personne@exemple.test b"])
def test_le_contact_ne_s_ecrit_jamais(tmp_path, texte):
    f = tmp_path / "a/b.jsonl"
    with pytest.raises(Alerte) as e:
        ajouter(f, ["bon", texte], f" {CONTACT}\n")
    assert not f.exists() and "exemple" not in str(e.value).lower()


def test_ajout_seul(tmp_path):
    assert not ecarts_d_ajout("a\n", "a\nb\n") and not ecarts_d_ajout("", "a\n") and ecarts_d_ajout("a\n", "b\n") and ecarts_d_ajout("a\nb\n", "a\n")
    f = tmp_path / "x"
    ajouter(f, ["a"], CONTACT)
    ajouter(f, [], CONTACT)
    ajouter(f, ["é"], CONTACT)
    assert f.read_text(encoding="utf-8") == "a\né\n"


def test_un_separateur_rare_dans_une_citation_ne_coupe_pas_la_ligne(saison_avec):
    from dataclasses import replace
    x = lue(7)
    x = replace(x, notes=[replace(n, citation="Orders\u2028rose\x85 22 percent compared") for n in x.notes])
    assert saison_avec(x).notees[7] == x


def test_un_depot_refuse_puis_enfin_lu(saison_avec):
    r = refusee(7, "2027-04-20", False)
    e = saison_avec(r)
    assert e.connus == set() and e.refuses == {(r.accession, "motif")}
    assert saison_avec(lue(7, "2027-04-20", 3.0)).notees[7].total == 3  # même dépôt : la lecture l'emporte


def test_une_decision_publiee_reste_verifiable(tmp_path):
    from lecteur.decision import decider
    from lecteur.registre import dossier_de, ligne_lecture, verifier_decisions
    from tests.saison import journal, ny
    c = projet(tmp_path)
    s = c.saisons[0]
    ajouter(dossier_de(c, s) / "lectures.jsonl", [ligne_lecture(lue(i, "2027-05-20", 9 - i / 100)) for i in range(1, 301)], CONTACT)
    journal(c, ny(2027, 5, 28, 7, 17))
    decider(c, ny(2027, 5, 28, 8), CONTACT, lambda cik, ticker, contact: ticker)
    verifier_decisions(c)
    for f, ancien, nouveau in ((dossier_de(c, s) / "notes.csv", "8.98", "8.97"), (c.dossier / "positions.csv", "T2,", "T12,")):
        avant = f.read_text()
        f.write_text(avant.replace(ancien, nouveau, 1))
        with pytest.raises(Alerte, match="2027-05-28"):
            verifier_decisions(c)
        f.write_text(avant)
