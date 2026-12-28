import json
from datetime import date, time
from pathlib import Path

import pytest
import yaml

from lecteur import RACINE, Alerte
from lecteur.cadre import cadre, saison_ouverte

REPETITION = {"modele": "gemma", "depuis": date(2027, 1, 10), "decisions": [date(2027, 2, 26)], "lendemains": [date(2027, 3, 1)],
              "portefeuille": {"nombre": 10}, "minimum_notees": 90, "decision_manquee": {"heure_limite": "15:30"}}


def geler_a_blanc(racine: Path, regles: str | None = None, gele_le="2027-04-10T01:30:00+00:00"):
    """1 h 30 en temps universel le 10 avril : encore le 9 avril à New York."""
    (racine / "gel").mkdir(exist_ok=True)
    (racine / "gel/regles.yaml").write_text(regles or (RACINE / "gel/regles.yaml").read_text())
    (racine / "gel/modele.yaml").write_text("nom: gemma\nreglages: {}\n")
    (racine / "gel/empreintes.json").write_text(json.dumps({"gele_le": gele_le}))


@pytest.fixture
def cadre_officiel(tmp_path):
    geler_a_blanc(tmp_path)
    return cadre(tmp_path)


def test_bornes_des_saisons(cadre_officiel):
    s1, s2 = cadre_officiel.saisons[:2]
    assert (s1.debut_exclu, s1.fin_incluse) == (date(2027, 4, 9), date(2027, 5, 27))
    assert (s2.debut_exclu, s2.fin_incluse) == (date(2027, 5, 27), date(2027, 8, 30))
    assert len(cadre_officiel.saisons) == 12 and cadre_officiel.saisons[-1].decision == date(2030, 2, 28)


@pytest.mark.parametrize("jour, decision", [
    (date(2027, 4, 10), date(2027, 5, 28)),
    (date(2027, 5, 28), date(2027, 5, 28)),
    (date(2027, 5, 29), date(2027, 8, 31)),
])
def test_saison_ouverte(cadre_officiel, jour, decision):
    assert saison_ouverte(cadre_officiel, jour).decision == decision


def test_rien_n_est_ouvert_avant_le_depart_ni_apres_la_derniere_decision(cadre_officiel):
    assert saison_ouverte(cadre_officiel, date(2027, 4, 9)) is None  # aucune journée complète depuis le gel
    assert saison_ouverte(cadre_officiel, date(2030, 3, 1)) is None


def test_choix_du_cadre(tmp_path):
    assert cadre(tmp_path) is None
    (tmp_path / "repetition").mkdir()
    (tmp_path / "repetition/regles.yaml").write_text(yaml.safe_dump(REPETITION))
    c = cadre(tmp_path)
    assert (c.officiel, c.dossier, c.liste) == (False, tmp_path / "repetition", tmp_path / "repetition/entreprises.csv")
    assert (c.modele, c.nombre, c.minimum, c.heure_limite) == ("gemma", 10, 90, time(15, 30))
    assert c.saisons[0].debut_exclu == date(2027, 1, 10)
    geler_a_blanc(tmp_path)
    c = cadre(tmp_path)
    assert (c.officiel, c.dossier, c.liste) == (True, tmp_path / "resultats", tmp_path / "gel/entreprises.csv")
    assert (c.modele, c.nombre, c.minimum, c.heure_limite) == ("gemma", 10, 300, time(15, 30))


@pytest.mark.parametrize("lendemains", [[], [date(2027, 2, 26)], [date(2027, 3, 1), date(2027, 3, 2)]])
def test_dates_incoherentes(tmp_path, lendemains):
    (tmp_path / "repetition").mkdir()
    (tmp_path / "repetition/regles.yaml").write_text(yaml.safe_dump(REPETITION | {"lendemains": lendemains}))
    with pytest.raises(Alerte, match="lendemain"):
        cadre(tmp_path)


def test_les_dates_gelees_sont_des_jours_de_bourse():
    r = yaml.safe_load((RACINE / "gel/regles.yaml").read_text())
    for d, l in zip(r["decisions"], r["lendemains"], strict=True):
        assert d.weekday() < 5 and l.weekday() < 5 and 1 <= (l - d).days <= 4 and l.month != d.month
    assert r["fin"] == date(2030, 5, 31)
