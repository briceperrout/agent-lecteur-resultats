import json
from datetime import datetime
from pathlib import Path

import pytest

from lecteur import Alerte, Panne, modele, sec
from lecteur import __main__ as commandes
from lecteur.lecture import Ecartee
from lecteur.passage import Travail
from lecteur.registre import arret_depuis, refus_depuis
from tests.saison import CONTACT, NUIT, communique, lue, projet

HTML = ("<p>Vantel results</p>" + "<p>mot mot mot</p>" * 100).encode()


@pytest.fixture
def machine(tmp_path, monkeypatch):
    c = projet(tmp_path)
    f = tmp_path / "m.gguf"
    f.write_text("normal")
    monkeypatch.setenv("SEC_CONTACT", CONTACT)
    monkeypatch.setattr(commandes, "RACINE", tmp_path)
    monkeypatch.setattr(commandes.gel, "verifier", lambda r: [])
    monkeypatch.setattr(modele, "obtenir", lambda nom, dossier: f)
    monkeypatch.setattr(modele, "programme", lambda dossier: Path(__file__).parent / "faux_llama.py")
    monkeypatch.setattr(sec, "recuperer", lambda url, contact: HTML)
    heures = iter(range(0, 10**6, 5000))
    monkeypatch.setattr(commandes, "_horloge", lambda: next(heures))

    def lancer(suite, numero=0, secondes=10**6):
        t = Travail(NUIT, c.saisons[0].decision, [[communique(i) for i in range(1, 5)], [communique(9)]], 5, 0, [], [], True, 340, secondes)
        (tmp_path / "t.json").write_text(t.en_json())
        suite = iter(suite)

        def lire_officiel(depot, texte, serveur, nom, conditions):
            assert nom == "gemma" and conditions == modele.conditions("gemma")
            r = next(suite)
            if isinstance(r, Exception):
                raise r
            return r
        monkeypatch.setattr(commandes.lecture, "lire_officiel", lire_officiel)
        sortie = tmp_path / f"s/{numero}.jsonl"
        try:
            code = commandes.principal(["lire", "--travail", str(tmp_path / "t.json"), "--machine", str(numero), "--sortie", str(sortie)])
        except Panne:
            code = 1
        return code, [json.loads(x) for x in sortie.read_text().split("\n") if x]
    return lancer


def test_chaque_machine_lit_sa_part(machine):
    code, r = machine([lue(9)], numero=1)
    assert code == 0 and [x["lecture"]["communique"]["cik"] for x in r] == [9]


def test_aucune_lecture_ne_commence_apres_l_heure(machine):
    """Départ à 0, puis 5 000 s entre deux mesures : à 15 000 s, la troisième lecture attend le prochain passage."""
    code, r = machine([lue(i) for i in range(1, 5)], secondes=13_800)
    assert code == 0 and [x["lecture"]["communique"]["cik"] for x in r] == [1, 2]


def test_refus_definitif_et_simple(machine, monkeypatch):
    code, r = machine([Ecartee("T1 : citation fausse"), Alerte("T2 : illisible"), lue(3), lue(4)])
    refus = [refus_depuis(json.dumps(x["refus"])) for x in r if "refus" in x]
    assert code == 0 and [(x.cik, x.definitif, x.accession, x.motif) for x in refus] == [
        (1, True, "1-2027-04-20", "T1 : citation fausse"), (2, False, "2-2027-04-20", "T2 : illisible")]
    assert len(r) == 4


def test_texte_trop_court(machine, monkeypatch):
    monkeypatch.setattr(sec, "recuperer", lambda url, contact: b"<p>vide</p>")
    code, r = machine([], numero=1)
    assert code == 0 and r[0]["refus"]["definitif"] is False and "trop court" in r[0]["refus"]["motif"]


def test_le_modele_redemarre_apres_un_communique_qui_l_arrete(machine):
    code, r = machine([lue(1), Panne("serveur arrêté"), lue(3), lue(4)])
    assert code == 0 and [list(x)[0] for x in r] == ["lecture", "arret", "lecture", "lecture"]
    a = arret_depuis(json.dumps(r[1]["arret"]))
    assert (a.cik, a.accession, a.jour, a.motif) == (2, "2-2027-04-20", NUIT.date(), "serveur arrêté")


def test_un_modele_qui_ne_redemarre_pas_garde_ce_qui_est_lu(machine, tmp_path, monkeypatch):
    f = tmp_path / "m.gguf"

    def casser(*a):
        f.write_text("refuse de démarrer")
        return Panne("serveur arrêté")

    class Suite(list):
        def __iter__(self):
            yield lue(1)
            yield casser()
    code, r = machine(Suite())
    assert code == 1 and [list(x)[0] for x in r] == ["lecture", "arret"]


def test_une_page_de_la_sec_en_panne_attend_le_prochain_passage(machine, monkeypatch):
    def recuperer(url, contact):
        if "/2/" in url:
            raise Panne("page absente")
        return HTML
    monkeypatch.setattr(sec, "recuperer", recuperer)
    code, r = machine([lue(1), lue(3), lue(4)])
    assert code == 0 and [x["lecture"]["communique"]["cik"] for x in r] == [1, 3, 4]


def test_gel_non_respecte(machine, monkeypatch):
    monkeypatch.setattr(commandes.gel, "verifier", lambda r: ["règle modifiée : x"])
    with pytest.raises(Alerte, match="gel n'est pas respecté"):
        machine([])


def test_options_d_essai_toujours_exigees_sans_travail():
    with pytest.raises(Alerte, match="--modele et --cik"):
        commandes.principal(["lire", "--sortie", "x"])
