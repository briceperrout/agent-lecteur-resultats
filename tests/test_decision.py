import csv
import io
import json
from datetime import date, time

import pytest

from lecteur import Alerte, Panne, sec
from lecteur import __main__ as commandes
from lecteur.decision import alerte_grave, classer, decider, quand
from lecteur.registre import Refus, ajouter, decisions, dossier_de, ligne_lecture, ligne_refus, lignes
from tests.saison import CONTACT, communique, journal, lue, ny, projet

JOUR = ny(2027, 5, 28, 7, 30)
toutes = lambda cik, ticker, contact: ticker


def tickers(x):
    return [y.communique.ticker for y in x]


def test_un_reste_infime_ne_departage_pas():
    assert tickers(classer({1: lue(1, total=5.99990, ticker="GROS"), 2: lue(2, total=5.99995, ticker="PETIT")}, {1: 1, 2: 2})) == ["GROS", "PETIT"]


def test_un_vrai_ecart_departage():
    assert tickers(classer({1: lue(1, total=1.60, ticker="GROS"), 2: lue(2, total=1.62, ticker="PETIT")}, {1: 1, 2: 2})) == ["PETIT", "GROS"]


MATIN, NUIT_J = (2027, 5, 28, 7, 17), (2027, 5, 28, 1, 17)


@pytest.mark.parametrize("maintenant, recherche, restants, attendu", [
    ((2027, 5, 27, 23, 0), (2027, 5, 27, 22, 0), 0, "attendre"),
    ((2027, 5, 28, 0, 6), (2027, 5, 27, 16, 0), 0, "attendre"),  # recherche de la veille, finie après minuit
    ((2027, 5, 28, 2, 0), NUIT_J, 0, "attendre"),  # les dépôts de la veille au soir ne sont diffusés qu'à 6 h
    ((2027, 5, 28, 7, 30), MATIN, 0, date(2027, 5, 28)),
    ((2027, 5, 28, 7, 30), MATIN, 3, "attendre"),
    ((2027, 5, 28, 9, 59), MATIN, 3, "attendre"),
    ((2027, 5, 28, 10, 0), MATIN, 3, date(2027, 5, 28)),
    ((2027, 5, 28, 10, 5), NUIT_J, 0, "attendre"),
    ((2027, 5, 28, 10, 5), None, 0, "attendre"),
    ((2027, 5, 28, 15, 29), MATIN, 3, date(2027, 5, 28)),
    ((2027, 5, 28, 15, 30), MATIN, 0, date(2027, 6, 1)),
    ((2027, 5, 28, 15, 40), MATIN, 9, "attendre"),  # la recherche du matin a laissé des lectures : un passage de plus
    ((2027, 5, 29, 2, 0), (2027, 5, 29, 1, 17), 9, date(2027, 6, 1)),  # ce passage de plus a eu lieu, attendre encore ferait tout risquer
    ((2027, 6, 1, 10, 0), MATIN, 9, date(2027, 6, 1)),
    ((2027, 6, 1, 15, 29), MATIN, 0, date(2027, 6, 1)),
    ((2027, 6, 1, 15, 30), MATIN, 0, "manquee"),
    ((2027, 7, 1, 1, 0), None, 0, "manquee"),
])
def test_quand(tmp_path, maintenant, recherche, restants, attendu):
    assert quand(projet(tmp_path).saisons[0], ny(*maintenant), recherche and ny(*recherche), restants, time(15, 30)) == attendu


@pytest.fixture
def avec_notes(tmp_path):
    """Les entreprises 1 à n, notées de plus en plus bas. Le rang de taille suit le numéro."""
    def remplir(n, saison=0, restants=0, recherche=ny(2027, 5, 28, 7, 17)):
        c = projet(tmp_path)
        for i, s in enumerate(c.saisons[:saison]):
            ajouter(c.dossier / "decisions.jsonl", [json.dumps({"decision": s.decision.isoformat(), "etat": "positions"})], CONTACT)
        s = c.saisons[saison]
        depot = s.fin_incluse.isoformat()
        ajouter(dossier_de(c, s) / "lectures.jsonl", [ligne_lecture(lue(i, depot, 9 - i / 100)) for i in range(1, n + 1)], CONTACT)
        journal(c, recherche, restants)
        return c
    return remplir


def positions(c):
    f = c.dossier / "positions.csv"
    return f.read_text().splitlines() if f.exists() else []


def test_dix_positions_egales(avec_notes):
    c = avec_notes(300)
    d = decider(c, JOUR, CONTACT, toutes)
    assert positions(c) == ["date_decision,ticker,poids", *(f"2027-05-28,T{i},0.10" for i in range(1, 11))]
    assert (d["decision"], d["execution"], d["etat"], d["notees"], d["ecartees"], d["sorties"]) == ("2027-05-28", "2027-05-28", "positions", 300, 0, [])
    assert d["publie_le"] == JOUR.isoformat() and decisions(c)[date(2027, 5, 28)] == d
    n = list(csv.DictReader(io.StringIO((dossier_de(c, c.saisons[0]) / "notes.csv").read_text())))
    assert len(n) == 300 and (n[0]["rang"], n[0]["ticker"], n[0]["total"]) == ("1", "T1", "8.99")
    assert list(n[0]) == ["rang", "cik", "ticker", "total", "previsions", "demande", "benefice", "marges", "mauvaises_nouvelles", "accession", "depose_le", "empreinte"]


def test_une_entreprise_retiree_de_la_cote_laisse_sa_place(avec_notes):
    c = avec_notes(300)
    vus = []
    d = decider(c, JOUR, CONTACT, lambda cik, ticker, contact: vus.append(cik) or (None if cik == 3 else ticker))
    assert [x.split(",")[1] for x in positions(c)[1:]] == ["T1", "T2", *(f"T{i}" for i in range(4, 12))]
    assert d["sorties"] == ["T3"] and d["renommees"] == {} and vus == list(range(1, 12))


def test_trop_peu_de_notes(avec_notes):
    c = avec_notes(299)
    assert decider(c, JOUR, CONTACT, toutes)["etat"] == "sp500" and positions(c)[1:] == ["2027-05-28,SP500,1.00"]


def test_trop_peu_de_notes_ensuite(avec_notes):
    c = avec_notes(299, saison=1, recherche=ny(2027, 8, 31, 7, 17))
    d = decider(c, ny(2027, 8, 31, 8), CONTACT, toutes)
    assert d["etat"] == "conservees" and positions(c) == []


def test_en_retard_a_la_cloture_suivante(avec_notes):
    c = avec_notes(300)
    ajouter(dossier_de(c, c.saisons[1]) / "lectures.jsonl", [ligne_lecture(lue(400, "2027-05-28", 10.0))], CONTACT)
    d = decider(c, ny(2027, 5, 28, 15, 30), CONTACT, toutes)
    assert d["execution"] == "2027-06-01" and positions(c)[1] == "2027-06-01,T1,0.10"
    assert "T400" not in (dossier_de(c, c.saisons[0]) / "notes.csv").read_text()


@pytest.mark.parametrize("saison, maintenant, attendu", [(0, ny(2027, 6, 1, 15, 30), ["2027-06-01,SP500,1.00"]), (1, ny(2027, 9, 1, 15, 30), [])])
def test_manquee(avec_notes, saison, maintenant, attendu):
    c = avec_notes(300, saison)
    d = decider(c, maintenant, CONTACT, toutes)
    assert d["etat"] == "manquee" and positions(c)[1:] == attendu


def test_deux_fois(avec_notes):
    c = avec_notes(300)
    decider(c, JOUR, CONTACT, toutes)
    avant = {f: f.read_bytes() for f in c.dossier.rglob("*") if f.is_file()}
    assert decider(c, JOUR, CONTACT, toutes) is None
    assert {f: f.read_bytes() for f in c.dossier.rglob("*") if f.is_file()} == avant


def test_attendre(avec_notes):
    assert decider(avec_notes(300), ny(2027, 5, 27, 23), CONTACT, toutes) is None


def test_il_reste_des_lectures(avec_notes):
    c = avec_notes(300, restants=2)
    assert decider(c, JOUR, CONTACT, toutes) is None and decider(c, ny(2027, 5, 28, 11, 47), CONTACT, toutes)["etat"] == "positions"


def test_sans_recherche_ce_jour_on_attend(avec_notes):
    assert decider(avec_notes(300, recherche=ny(2027, 5, 27, 12)), JOUR, CONTACT, toutes) is None


def test_ecartees_comptees(avec_notes):
    c = avec_notes(300)
    d = communique(5, "2027-05-27")
    ajouter(dossier_de(c, c.saisons[0]) / "refus.jsonl", [ligne_refus(Refus(5, "T5", "z", d.depose_le, "m", True))], CONTACT)
    x = decider(c, JOUR, CONTACT, toutes)
    assert (x["notees"], x["ecartees"], x["etat"]) == (299, 1, "sp500")


def test_une_panne_n_ecrit_rien(avec_notes):
    c = avec_notes(300)

    def panne(*_):
        raise Panne("SEC")
    with pytest.raises(Panne):
        decider(c, JOUR, CONTACT, panne)
    assert positions(c) == [] and not (dossier_de(c, c.saisons[0]) / "notes.csv").exists() and decisions(c) == {}


def reponse(tickers, places):
    return lambda url, contact: json.dumps({"tickers": tickers, "exchanges": places}).encode()


@pytest.mark.parametrize("gele, tickers, places, attendu", [
    ("T", ["T"], ["Nasdaq"], "T"), ("T", [], [], None), ("ANSS", ["ANSS"], [None], None), ("T", ["T"], [""], None),
    ("BRK.B", ["BRK-A", "BRK-B"], ["NYSE", "NYSE"], "BRK.B"), ("FB", ["META"], ["Nasdaq"], "META"), ("T", ["VIEUX", "NEUF"], [None, "NYSE"], "NEUF"),
])
def test_symbole_du_jour(gele, tickers, places, attendu):
    assert sec.symbole(7, gele, CONTACT, reponse(tickers, places)) == attendu


@pytest.mark.parametrize("corps", [b"{}", b"<html>", b'{"tickers": null, "exchanges": []}', b'{"tickers": ["A"], "exchanges": []}'])
def test_cotation_illisible(corps):
    with pytest.raises(Alerte, match="place boursière"):
        sec.symbole(7, "T", CONTACT, lambda url, contact: corps)


def test_un_symbole_change_est_publie_et_signale(avec_notes):
    c = avec_notes(300)
    d = decider(c, JOUR, CONTACT, lambda cik, ticker, contact: "META" if cik == 2 else ticker)
    assert positions(c)[2] == "2027-05-28,META,0.10" and d["renommees"] == {"T2": "META"} and "T2 devient META" in alerte_grave(d)


def test_une_cotation_illisible_ne_fait_pas_manquer_la_decision(avec_notes):
    c = avec_notes(300)

    def parfois(cik, ticker, contact):
        if cik == 4:
            raise Alerte("illisible")
        return ticker
    with pytest.raises(Alerte):
        decider(c, JOUR, CONTACT, parfois)
    assert decisions(c) == {}
    d = decider(c, ny(2027, 5, 28, 11, 47), CONTACT, parfois)
    assert len(positions(c)) == 11 and d["non_verifiees"] == ["T4"] and "T4" in alerte_grave(d)


def test_commande(avec_notes, tmp_path, monkeypatch, capsys):
    c = avec_notes(300)
    monkeypatch.setattr(commandes, "RACINE", tmp_path)
    monkeypatch.setattr(commandes.gel, "verifier", lambda r: [])
    monkeypatch.setattr(commandes, "_maintenant", lambda: JOUR)
    monkeypatch.setattr(sec, "symbole", toutes)
    monkeypatch.setenv("SEC_CONTACT", CONTACT)
    assert commandes.principal(["decider"]) == 0 and len(positions(c)) == 11
    assert commandes.principal(["decider"]) == 0 and "aucune décision" in capsys.readouterr().out
    assert len(lignes(c.dossier / "decisions.jsonl")) == 1
