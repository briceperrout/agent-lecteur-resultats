import json
import shutil
from dataclasses import replace

import pytest
import yaml

from lecteur import RACINE, Alerte, essais, gel
from lecteur.extraction import empreinte
from lecteur.lecture import lire
from tests.test_lecture import TEXTE, C, FauxServeur, reponse
from tests.test_essais import mesure
from lecteur.consigne import ORDRES

HTML = "".join(f"<p>{x}</p>" for x in TEXTE.split("\n")).encode()


@pytest.fixture
def projet(tmp_path):
    """Copie du dépôt, prête à être gelée : un lot réussi et une liste de trois entreprises."""
    for nom in ("consigne", "lecteur", "docs", "gel"):
        shutil.copytree(RACINE / nom, tmp_path / nom, ignore=shutil.ignore_patterns("__pycache__", "empreintes.json", "entreprises.csv", "modele.yaml", "reparations.jsonl"))
    for nom in ("modeles.yaml", "llama.yaml", "contraintes.txt"):
        shutil.copy(RACINE / nom, tmp_path / nom)
    (tmp_path / "gel/entreprises.csv").write_text("cik,ticker,nom,rang_taille\n1,A,Aa,2\n2,B,Bb,1\n3,C,Cc,3\n")
    d = tmp_path / "essais/lot-2"
    lectures = [lire(replace(C, cik=i), TEXTE, FauxServeur(reponse(ORDRES[o])), "gemma", o) for i in (1, 2) for o in (0, 1)]
    essais.ecrire_tirage(d / "tirage.csv", [essais.Tire(replace(C, cik=i, url=f"https://x/{i}"), "N", empreinte(TEXTE)) for i in (1, 2)])
    (d / "lectures-gemma.jsonl").write_text("".join(x.en_ligne() + "\n" for x in lectures))
    ecrire_mesures(d, "gemma", gemma=mesure(0.9, 5), qwen=mesure(0.7, 5, False))
    return tmp_path


def ecrire_mesures(dossier, choix, **modeles):
    (dossier / "mesures.json").write_text(json.dumps({"lot": 2, "modeles": modeles, "choix": choix}))


def changer(chemin):
    chemin.write_text(chemin.read_text() + "\n# x\n")


def reparer(racine, fichiers, html=HTML):
    return gel.reparer(racine, fichiers, "coquille", "a@b", lambda url, contact: html)


def test_gel_puis_verification(projet):
    gel.geler(projet, "gemma")
    assert gel.verifier(projet) == []
    m = yaml.safe_load((projet / "gel/modele.yaml").read_text())
    assert m["nom"] == "gemma" and m["sha256"].startswith("93567e57") and m["reglages"]["seed"] == 20270112
    with pytest.raises(Alerte, match="existe déjà"):
        gel.geler(projet, "gemma")


@pytest.mark.parametrize("fichier", ["gel/regles.yaml", "gel/entreprises.csv", "gel/modele.yaml", "consigne/criteres.yaml", "consigne/consigne.txt",
                                     "llama.yaml", "contraintes.txt", "docs/superpowers/specs/2026-12-26-agent-lecteur-resultats-design.md"])
def test_une_regle_ne_se_change_ni_ne_se_repare(projet, fichier):
    gel.geler(projet, "gemma")
    changer(projet / fichier)
    assert gel.verifier(projet) == [f"règle modifiée : {fichier}"]
    with pytest.raises(Alerte, match="nouvelle stratégie"):
        reparer(projet, [fichier])


def test_regle_supprimee_ou_ajoutee(projet):
    gel.geler(projet, "gemma")
    (projet / "consigne/criteres.yaml").unlink()
    (projet / "consigne/autre.txt").write_text("x")
    assert gel.verifier(projet) == ["règle ajoutée : consigne/autre.txt", "règle absente : consigne/criteres.yaml"]


def test_code_change_sans_puis_avec_reparation(projet):
    gel.geler(projet, "gemma")
    changer(projet / "lecteur/extraction.py")
    assert gel.verifier(projet) == ["code modifié sans réparation : lecteur/extraction.py"]
    reparer(projet, ["lecteur/extraction.py"])
    assert gel.verifier(projet) == []
    ligne = json.loads((projet / "gel/reparations.jsonl").read_text())
    assert ligne["motif"] == "coquille" and ligne["lectures_rejouees"] == 4 and list(ligne["fichiers"]) == ["lecteur/extraction.py"]
    changer(projet / "lecteur/extraction.py")
    assert gel.verifier(projet) == ["code modifié sans réparation : lecteur/extraction.py"]


def test_reparation_refusee_si_le_resultat_change(projet):
    gel.geler(projet, "gemma")
    changer(projet / "lecteur/extraction.py")
    with pytest.raises(Alerte, match="le texte extrait a changé"):
        reparer(projet, ["lecteur/extraction.py"], HTML + b"<p>un ajout</p>")
    assert not (projet / "gel/reparations.jsonl").exists()


def test_reparation_refusee_si_un_autre_ecart_reste(projet):
    gel.geler(projet, "gemma")
    changer(projet / "lecteur/extraction.py")
    changer(projet / "lecteur/controle.py")
    with pytest.raises(Alerte, match="controle.py"):
        reparer(projet, ["lecteur/extraction.py"])


def test_gel_refuse_sans_essai_reussi(projet):
    d = projet / "essais/lot-2"
    with pytest.raises(Alerte, match="qwen"):
        gel.geler(projet, "qwen")
    ecrire_mesures(d, None, gemma=mesure(0.7, 5, False))
    with pytest.raises(Alerte, match="gemma"):
        gel.geler(projet, "gemma")
    (d / "mesures.json").unlink()
    with pytest.raises(Alerte, match="aucune mesure"):
        gel.geler(projet, "gemma")
    assert not (projet / "gel/empreintes.json").exists()


def test_un_lot_plus_recent_non_mesure_bloque_le_gel(projet):
    shutil.copytree(projet / "essais/lot-2", projet / "essais/lot-10")
    (projet / "essais/lot-10/mesures.json").unlink()
    with pytest.raises(Alerte, match="lot 10"):
        gel.geler(projet, "gemma")


@pytest.mark.parametrize("liste", ["cik,ticker,nom,rang_taille\n1,A,Aa,1\n1,B,Bb,2\n", "cik,ticker,nom,rang_taille\n1,A,Aa,1\n2,B,Bb,1\n", "cik,ticker,nom,rang_taille\n", None])
def test_liste_invalide(projet, liste):
    f = projet / "gel/entreprises.csv"
    f.unlink() if liste is None else f.write_text(liste)
    with pytest.raises(Alerte, match="entreprises"):
        gel.geler(projet, "gemma")


def test_avant_le_gel_rien_a_verifier(projet):
    assert gel.verifier(projet) == []


def test_composer_la_liste():
    constituants = "Symbol,Security,CIK\nGOOGL,Alphabet A,10\nGOOG,Alphabet C,10\nZZ,Zed,11\nBRK.B,Berkshire,0000000012\nAA,Alcoa,13\n"
    lignes = gel.composer_liste(constituants, {13: 5e9, 10: 3e12}).splitlines()
    assert lignes == ["cik,ticker,nom,rang_taille", "10,GOOGL,Alphabet A,1", "13,AA,Alcoa,2", "12,BRK.B,Berkshire,3", "11,ZZ,Zed,4"]


def test_regles_conformes_a_la_spec():
    r = yaml.safe_load((RACINE / "gel/regles.yaml").read_text())
    assert len(r["decisions"]) == 12 and str(r["decisions"][0]) == "2027-02-26"
    assert (r["portefeuille"]["nombre"], r["portefeuille"]["poids"], r["minimum_notees"], r["frais"]) == (10, 0.10, 300, 0.001)
    assert r["verdicts"]["lecture_utile"]["saisons_positives"] == 9 and r["temoins"]["tirages"]["a_battre"] == 900


def test_le_depot_respecte_son_gel():
    assert gel.verifier(RACINE) == []


def test_tailles_du_tableau_du_juge():
    """Une société qui a changé de numéro à la SEC en porte plusieurs, séparés par des barres."""
    assert gel.lire_tailles("symbole,cik,cap\nAAPL,320193,5e12\nAVGO,1441634|1649338|1730168,2e12\n") == {
        320193: 5e12, "AAPL": 5e12, 1441634: 2e12, 1649338: 2e12, 1730168: 2e12, "AVGO": 2e12}


def test_societe_reconnue_par_son_symbole_si_son_numero_a_change():
    lignes = gel.composer_liste("Symbol,Security,CIK\nAA,Alcoa,1\nXOM,Exxon,2115436\n", {1: 5e9, 34088: 6e11, "XOM": 6e11}).splitlines()
    assert lignes[1] == "2115436,XOM,Exxon,1"
