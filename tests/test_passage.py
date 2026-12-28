import json
from datetime import date

import pytest

from lecteur import Alerte, Panne
from lecteur import __main__ as commandes
from lecteur.passage import Travail, chercher
from lecteur.registre import ajouter, dossier_de, ligne_lecture
from lecteur.sec import PasEncore
from tests.saison import CONTACT, NUIT, communique, lue, ny, projet


def nouveaux(n, jour="2027-04-20"):
    def trouver(cik, ticker, debut, fin, contact):
        if cik > n:
            raise PasEncore(f"{ticker} : rien")
        return communique(cik, jour)
    return trouver


def refuser(cik, ticker, *_):
    e = Alerte(f"{ticker} : aucun communiqué lisible dans X-{cik}")
    e.accession, e.depose_le = f"X-{cik}", ny(2027, 4, 20, 16, 5)
    raise e


def test_soixante_trois_communiques_tiennent_en_une_nuit(tmp_path):
    t = chercher(projet(tmp_path), NUIT, CONTACT, nouveaux(63))
    assert sum(map(len, t.lots)) == 63 and len(t.lots) == 16 and max(map(len, t.lots)) == 4 and t.restants == 0
    assert (t.saison, t.utile, t.trouves, t.refus, t.alertes) == (date(2027, 5, 28), True, 63, [], [])


def test_le_surplus_attend_et_les_plus_anciens_passent_d_abord(tmp_path):
    def trouver(cik, *a):
        return communique(cik, "2027-04-19" if cik > 60 else "2027-04-20") if cik <= 70 else nouveaux(0)(cik, *a)
    t = chercher(projet(tmp_path), NUIT, CONTACT, trouver)
    lus = {c.cik for lot in t.lots for c in lot}
    assert len(lus) == 64 and t.restants == 6 and set(range(61, 71)) <= lus


def test_peu_de_communiques_une_machine_chacun(tmp_path):
    assert [len(x) for x in chercher(projet(tmp_path), NUIT, CONTACT, nouveaux(3)).lots] == [1, 1, 1]


def test_relancer_ne_relit_rien(tmp_path):
    c = projet(tmp_path, 30)
    ajouter(dossier_de(c, c.saisons[0]) / "lectures.jsonl", [ligne_lecture(lue(i)) for i in range(1, 21)], CONTACT)
    t = chercher(c, NUIT, CONTACT, nouveaux(20))
    assert (t.lots, t.trouves, t.restants) == ([], 0, 0)


@pytest.mark.parametrize("maintenant, bornes", [
    (ny(2027, 5, 28, 1, 17), (date(2027, 4, 9), date(2027, 5, 27))),
    (ny(2027, 5, 29, 1, 17), (date(2027, 5, 27), date(2027, 5, 28))),
])
def test_les_depots_du_jour_sont_exclus(tmp_path, maintenant, bornes):
    demandes = []
    def trouver(cik, ticker, debut, fin, contact):
        demandes.append((debut, fin))
        raise PasEncore("rien")
    chercher(projet(tmp_path, 1), maintenant, CONTACT, trouver)
    assert demandes == [bornes]


def test_refus_une_seule_fois_par_depot(tmp_path):
    c = projet(tmp_path, 2)
    t = chercher(c, NUIT, CONTACT, refuser)
    assert [(r.cik, r.accession, r.definitif) for r in t.refus] == [(1, "X-1", False), (2, "X-2", False)] and t.lots == []
    from lecteur.registre import ligne_refus
    ajouter(dossier_de(c, c.saisons[0]) / "refus.jsonl", [ligne_refus(r) for r in t.refus], CONTACT)
    assert chercher(c, NUIT, CONTACT, refuser).refus == []


def test_alerte_sans_depot_connu(tmp_path):
    def illisible(cik, ticker, *_):
        raise Alerte(f"{ticker} : liste des dépôts illisible")
    t = chercher(projet(tmp_path, 1), NUIT, CONTACT, illisible)
    assert t.alertes == ["T1 : liste des dépôts illisible"] and t.refus == [] and t.restants == 0


def test_quelques_pannes_attendent_beaucoup_arretent(tmp_path):
    def panne(jusqu_a):
        def trouver(cik, *a):
            if cik <= jusqu_a:
                raise Panne("SEC injoignable")
            return nouveaux(30)(cik, *a)
        return trouver
    t = chercher(projet(tmp_path, 30), NUIT, CONTACT, panne(20))
    assert t.restants == 20 and sum(map(len, t.lots)) == 10 and any("20" in a for a in t.alertes)
    with pytest.raises(Panne):
        chercher(projet(tmp_path, 30), NUIT, CONTACT, panne(21))


def test_une_entreprise_ecartee_n_est_plus_cherchee(tmp_path):
    from dataclasses import replace
    from lecteur.registre import Refus, ligne_refus
    c = projet(tmp_path, 2)
    ajouter(dossier_de(c, c.saisons[0]) / "refus.jsonl", [ligne_refus(Refus(1, "T1", "z", NUIT, "m", True))], CONTACT)
    vus = []
    chercher(c, NUIT, CONTACT, lambda cik, *a: vus.append(cik) or nouveaux(2)(cik, *a))
    assert vus == [2]


def interdit(*_):
    raise AssertionError("la SEC ne doit pas être appelée")


@pytest.mark.parametrize("ligne, maintenant, utile", [
    (None, NUIT, True),
    ({"date": "2027-04-20", "restants": 0}, NUIT, True),
    ({"date": "2027-04-21", "restants": 0}, NUIT, False),
    ({"date": "2027-04-21", "restants": 3}, NUIT, True),
    ({"date": "2027-05-28", "restants": 0}, ny(2027, 5, 28, 7, 17), True),  # décision attendue
    (None, ny(2027, 4, 9, 13), False),  # pas encore commencé
    (None, ny(2030, 4, 9, 13), False),  # terminé
])
def test_passage_utile(tmp_path, ligne, maintenant, utile):
    c = projet(tmp_path, 1)
    if ligne:
        ajouter(c.dossier / "journal.jsonl", [json.dumps(ligne)], CONTACT)
    ajouter(c.dossier / "decisions.jsonl", [json.dumps({"decision": s.decision.isoformat()}) for s in c.saisons if maintenant.year == 2030], CONTACT)
    assert chercher(c, maintenant, CONTACT, nouveaux(0) if utile else interdit).utile is utile


def test_decision_en_retard_sans_nouvelle_recherche_pour_l_ancienne_saison(tmp_path):
    """Le lendemain, la recherche porte déjà sur la saison suivante, et la décision reste attendue."""
    c = projet(tmp_path, 1)
    ajouter(c.dossier / "journal.jsonl", [json.dumps({"date": "2027-06-01", "restants": 0})], CONTACT)
    t = chercher(c, ny(2027, 6, 1, 7, 17), CONTACT, nouveaux(0))
    assert t.utile and t.saison == date(2027, 8, 31)


def test_travail_en_json(tmp_path):
    t = chercher(projet(tmp_path, 5), NUIT, CONTACT, lambda cik, *a: refuser(cik, *a) if cik == 5 else nouveaux(4)(cik, *a))
    assert t.refus and Travail.depuis_json(t.en_json()) == t


def test_commande(tmp_path, monkeypatch, capsys):
    projet(tmp_path, 3)
    monkeypatch.setattr(commandes, "RACINE", tmp_path)
    monkeypatch.setattr(commandes.gel, "verifier", lambda r: [])
    monkeypatch.setattr(commandes, "_maintenant", lambda: NUIT)
    monkeypatch.setattr(commandes.sec, "dernier_communique", nouveaux(2))
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "o"))
    monkeypatch.setenv("SEC_CONTACT", CONTACT)
    assert commandes.principal(["passage", "--sortie", str(tmp_path / "t.json")]) == 0
    assert (tmp_path / "o").read_text() == "utile=true\nmachines=[0, 1]\n"
    assert len(Travail.depuis_json((tmp_path / "t.json").read_text()).lots) == 2
    assert "exemple" not in capsys.readouterr().out


def test_une_saison_decidee_n_est_plus_completee(tmp_path):
    c = projet(tmp_path, 1)
    ajouter(c.dossier / "journal.jsonl", [json.dumps({"date": "2027-05-28", "restants": 3})], CONTACT)
    ajouter(c.dossier / "decisions.jsonl", [json.dumps({"decision": "2027-05-28"})], CONTACT)
    assert chercher(c, ny(2027, 5, 28, 13, 0), CONTACT, interdit).utile is False
