from datetime import datetime
from pathlib import Path

import pytest

from lecteur import __main__ as commandes
from lecteur import modele, sec
from lecteur.lecture import Lecture

HTML = ("<p>Vantel results</p>" + "<p>mot mot mot</p>" * 100).encode()


@pytest.fixture
def faux(monkeypatch, tmp_path):
    f = tmp_path / "m.gguf"
    f.write_text("normal")
    monkeypatch.setenv("SEC_CONTACT", "personne@exemple.test")
    monkeypatch.setattr(modele, "obtenir", lambda nom, dossier: f)
    monkeypatch.setattr(modele, "programme", lambda dossier, processeur: Path(__file__).parent / "faux_llama.py")
    monkeypatch.setattr(sec, "dernier_communique", lambda cik, ticker, *a: sec.Communique(
        cik, ticker, "0-26-1", datetime(2026, 11, 5, tzinfo=sec.NEW_YORK), "https://x"))
    monkeypatch.setattr(sec, "recuperer", lambda url, contact: HTML)
    return tmp_path


def test_une_reponse_rejetee_n_arrete_pas_les_suivantes(faux, capsys):
    """Le faux modèle répond toujours le même texte, sans les bons critères : chaque lecture est rejetée et signalée."""
    sortie = faux / "lectures.jsonl"
    code = commandes.principal(["lire", "--modele", "qwen", "--cik", "320193", "18230", "--debut", "2026-08-30", "--fin", "2026-11-29",
                                "--ordres", "0", "1", "--sortie", str(sortie)])
    lignes = sortie.with_suffix(".alertes.txt").read_text().splitlines()
    assert code == 0 and len(lignes) == 4 and lignes[0].startswith("AAPL ordre 1 : réponse")
    assert sortie.read_text() == ""
    assert "personne" not in capsys.readouterr().out


def test_lectures_enregistrees(faux, monkeypatch):
    vraie = Lecture.depuis_ligne((Path(__file__).parent / "exemples/lecture.jsonl").read_text())
    monkeypatch.setattr(commandes.lecture, "lire_officiel", lambda *a: vraie)
    sortie = faux / "lectures.jsonl"
    commandes.principal(["lire", "--modele", "qwen", "--cik", "320193", "--debut", "2026-08-30", "--fin", "2026-11-29", "--sortie", str(sortie)])
    assert Lecture.depuis_ligne(sortie.read_text()) == vraie
