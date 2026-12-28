import json
from dataclasses import replace

import pytest

from lecteur import Alerte
from lecteur import __main__ as commandes
from lecteur import modele
from lecteur.passage import Travail, alerte_grave, enregistrer
from lecteur.registre import Arret, Refus, etat, ligne_arret, ligne_lecture, ligne_refus, lignes
from tests.saison import CONDITIONS, CONTACT, NUIT, communique, lue, projet


@pytest.fixture(autouse=True)
def conditions(monkeypatch):
    monkeypatch.setattr(modele, "conditions", lambda nom: CONDITIONS)


@pytest.fixture
def c(tmp_path):
    return projet(tmp_path)


def travail(c, *lots, refus=(), restants=0, alertes=()):
    return Travail(NUIT, c.saisons[0].decision, [[communique(i) for i in lot] for lot in lots], sum(map(len, lots)), restants, list(refus), list(alertes), True)


def sortie(tmp_path, numero, *resultats, brut=""):
    f = tmp_path / f"{numero}.jsonl"
    f.write_text("".join(('{"refus": ' + ligne_refus(x) if isinstance(x, Refus) else '{"arret": ' + ligne_arret(x) if isinstance(x, Arret) else '{"lecture": ' + ligne_lecture(x)) + "}\n" for x in resultats) + brut)
    return f


def refus_de(cik, definitif=True):
    d = communique(cik)
    return Refus(cik, d.ticker, d.accession, d.depose_le, "m", definitif)


def contenu(c):
    return {f.relative_to(c.dossier).as_posix(): f.read_text() for f in c.dossier.rglob("*") if f.is_file() and f.name != "journal.jsonl"}


def test_une_nuit_normale(c, tmp_path):
    t = travail(c, [1, 2], [3], refus=[refus_de(8, False)], restants=2, alertes=["a"])
    j = enregistrer(c, t, [sortie(tmp_path, 0, lue(1), refus_de(2)), sortie(tmp_path, 1, lue(3))], NUIT, CONTACT, "abc")
    assert j == {"date": "2027-04-21", "recherche": NUIT.isoformat(), "fin": NUIT.isoformat(), "saison": "2027-05-28", "trouves": 3, "lus": 2,
                 "refuses": 2, "arrets": [], "restants": 2, "alertes": ["a"], "version": "abc"}
    assert [json.loads(x) for x in lignes(c.dossier / "journal.jsonl")] == [j]
    e = etat(c, c.saisons[0])
    assert set(e.notees) == {1, 3} and set(e.refus) == {2, 8} and e.definitifs == {2}


def test_une_machine_perdue_ne_perd_que_sa_part(c, tmp_path):
    j = enregistrer(c, travail(c, [1, 2, 3, 4], [5, 6, 7, 8]), [sortie(tmp_path, 0, *map(lue, (1, 2, 3, 4)))], NUIT, CONTACT, "abc")
    assert (j["lus"], j["restants"]) == (4, 4)


def test_une_ligne_coupee_par_une_panne_est_seulement_a_refaire(c, tmp_path):
    f = sortie(tmp_path, 0, lue(1), brut='{"lecture": {"commu')
    j = enregistrer(c, travail(c, [1, 2]), [f], NUIT, CONTACT, "abc")
    assert (j["lus"], j["restants"]) == (1, 1)


def test_enregistrer_deux_fois_n_ajoute_que_le_journal(c, tmp_path):
    t, s = travail(c, [1, 2], refus=[refus_de(8, False)]), [sortie(tmp_path, 0, lue(1), refus_de(2))]
    enregistrer(c, t, s, NUIT, CONTACT, "abc")
    avant = contenu(c)
    enregistrer(c, t, s, NUIT, CONTACT, "abc")
    assert contenu(c) == avant and len(lignes(c.dossier / "journal.jsonl")) == 2


def test_une_nuit_sans_communique_laisse_une_trace(c):
    """C'est elle qui évite l'arrêt des tâches programmées après 60 jours sans activité."""
    j = enregistrer(c, travail(c), [], NUIT, CONTACT, "abc")
    assert (j["trouves"], j["lus"], j["restants"]) == (0, 0, 0) and contenu(c) == {}


@pytest.mark.parametrize("resultats, brut, motif", [
    ([lue(1, conditions="d" * 64)], "", "réglages"),
    ([lue(9)], "", "pas demandé"),
    ([replace(lue(1), communique=replace(communique(1), url="https://ailleurs"))], "", "pas demandé"),
    ([refus_de(9)], "", "pas demandé"),
    ([lue(1, exacte=False)], "", "citation"),
    ([lue(1), lue(1)], "", "deux fois"),
    ([], "{}\n", "illisible"),
    ([], "pas du json\n", "illisible"),
])
def test_un_resultat_douteux_bloque_tout(c, tmp_path, resultats, brut, motif):
    with pytest.raises(Alerte, match=motif):
        enregistrer(c, travail(c, [1, 2]), [sortie(tmp_path, 0, lue(2), *resultats, brut=brut)], NUIT, CONTACT, "abc")
    assert not c.dossier.exists()


def test_le_contact_bloque_tout(c, tmp_path):
    x = lue(1)
    x = replace(x, pensee=f"écrire à {CONTACT}")
    with pytest.raises(Alerte, match="contact"):
        enregistrer(c, travail(c, [1, 2]), [sortie(tmp_path, 0, lue(2), x)], NUIT, CONTACT, "abc")
    assert not c.dossier.exists()


def test_commande(c, tmp_path, monkeypatch, capsys):
    (tmp_path / "t.json").write_text(travail(c, [1], [2]).en_json())
    (tmp_path / "sortie").mkdir()
    sortie(tmp_path / "sortie", 0, lue(1))
    monkeypatch.setattr(commandes, "RACINE", tmp_path)
    monkeypatch.setattr(commandes.gel, "verifier", lambda r: [])
    monkeypatch.setattr(commandes, "_maintenant", lambda: NUIT)
    monkeypatch.setenv("SEC_CONTACT", CONTACT)
    monkeypatch.setenv("GITHUB_SHA", "f" * 40)
    assert commandes.principal(["enregistrer", "--travail", str(tmp_path / "t.json"), "--sorties", str(tmp_path / "sortie")]) == 0
    j = json.loads(lignes(c.dossier / "journal.jsonl")[0])
    assert (j["lus"], j["restants"], j["version"]) == (1, 1, "f" * 40)


def test_une_saison_decidee_ne_recoit_plus_rien(c, tmp_path):
    from lecteur.registre import ajouter
    ajouter(c.dossier / "decisions.jsonl", [json.dumps({"decision": "2027-05-28"})], CONTACT)
    j = enregistrer(c, travail(c, [1]), [sortie(tmp_path, 0, lue(1))], NUIT, CONTACT, "abc")
    assert "saison déjà décidée" in j["alertes"][0] and (j["lus"], j["restants"]) == (0, 0) and etat(c, c.saisons[0]).notees == {}


def test_un_passage_fini_apres_minuit_garde_le_jour_de_sa_recherche(c):
    from datetime import timedelta
    j = enregistrer(c, travail(c), [], NUIT + timedelta(days=1), CONTACT, "abc")
    assert (j["date"], j["fin"][:10]) == ("2027-04-21", "2027-04-22")


def test_arrets_du_modele(c, tmp_path):
    d = communique(2)
    a = Arret(2, "T2", d.accession, NUIT.date(), "serveur arrêté")
    j = enregistrer(c, travail(c, [1, 2]), [sortie(tmp_path, 0, lue(1), a)], NUIT, CONTACT, "abc")
    assert (j["lus"], j["restants"], j["arrets"]) == (1, 1, ["T2"]) and etat(c, c.saisons[0]).arrets == {d.accession: {NUIT.date()}}
    assert alerte_grave(j) == "Le modèle s'arrête sur un communiqué : T2"
    enregistrer(c, travail(c, [1, 2]), [sortie(tmp_path, 0, a)], NUIT, CONTACT, "abc")
    assert len(lignes(c.dossier / "saisons/2027-05-28/arrets.jsonl")) == 1  # un seul par jour


@pytest.mark.parametrize("alertes, refuses, anormal", [(0, 0, False), (5, 5, False), (11, 0, True), (0, 11, True), (6, 5, True)])
def test_une_recherche_anormale_ouvre_un_ticket(alertes, refuses, anormal):
    a = alerte_grave({"alertes": ["a"] * alertes, "refuses": refuses, "arrets": []})
    assert (a is not None and "anormale" in a) is anormal


def test_un_refus_simple_puis_une_lecture_du_meme_depot(c, tmp_path):
    enregistrer(c, travail(c, [1]), [sortie(tmp_path, 0, refus_de(1, False))], NUIT, CONTACT, "abc")
    enregistrer(c, travail(c, [1]), [sortie(tmp_path, 0, lue(1))], NUIT, CONTACT, "abc")
    e = etat(c, c.saisons[0])
    assert set(e.notees) == {1} and e.refus == {}
