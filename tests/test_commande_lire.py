from datetime import datetime
from pathlib import Path

import pytest

from lecteur import __main__ as commandes
from lecteur import Alerte, Panne, modele, sec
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


def test_lire_un_lot_verifie_l_empreinte(faux):
    from lecteur import essais, extraction
    c = sec.Communique(320193, "AAPL", "0-26-1", datetime(2026, 11, 5, tzinfo=sec.NEW_YORK), "https://x")
    essais.ecrire_tirage(faux / "tirage.csv", [essais.Tire(c, "Apple", "0" * 64)])
    sortie = faux / "l.jsonl"
    demande = ["lire", "--modele", "qwen", "--cik", "320193", "--tirage", str(faux / "tirage.csv"), "--ordres", "0", "--sortie", str(sortie)]
    commandes.principal(demande)
    assert "le texte a changé" in sortie.with_suffix(".alertes.txt").read_text()
    essais.ecrire_tirage(faux / "tirage.csv", [essais.Tire(c, "Apple", extraction.empreinte(extraction.texte(HTML)))])
    commandes.principal(demande)
    assert "réponse" in sortie.with_suffix(".alertes.txt").read_text()


def test_lire_sans_periode_ni_tirage(faux):
    with pytest.raises(Alerte, match="--debut"):
        commandes.principal(["lire", "--modele", "qwen", "--cik", "320193", "--sortie", str(faux / "l.jsonl")])


def test_lecture_officielle_refusee_si_le_gel_n_est_pas_respecte(faux, monkeypatch):
    monkeypatch.setattr(commandes.gel, "verifier", lambda racine: ["règle modifiée : x"])
    with pytest.raises(Alerte, match="gel n'est pas respecté"):
        commandes.principal(["lire", "--modele", "qwen", "--cik", "320193", "--debut", "2026-08-30", "--fin", "2026-11-29", "--sortie", str(faux / "l.jsonl")])


def test_une_panne_garde_les_lectures_deja_faites(faux, monkeypatch):
    vraie = Lecture.depuis_ligne((Path(__file__).parent / "exemples/lecture.jsonl").read_text())
    suite = [vraie, Panne("serveur arrêté")]

    def lire(*a, **k):
        r = suite.pop(0)
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(commandes.lecture, "lire", lire)
    sortie = faux / "l.jsonl"
    with pytest.raises(Panne):
        commandes.principal(["lire", "--modele", "qwen", "--cik", "320193", "--debut", "2026-08-30", "--fin", "2026-11-29", "--ordres", "0", "1", "--sortie", str(sortie)])
    assert Lecture.depuis_ligne(sortie.read_text()) == vraie
