import json
import shutil
from dataclasses import replace

import pytest
import yaml

import lecteur
from lecteur import RACINE, Alerte, essais, gel, modele
from lecteur.lecture import Lecture
from tests import lot as faux

SPEC = "docs/superpowers/specs/2026-12-26-agent-lecteur-resultats-design.md"


@pytest.fixture(scope="module")
def modele_de_projet(tmp_path_factory):
    """Copie du dépôt, prête à être gelée : un lot 2 réussi par les deux modèles et une liste d'entreprises."""
    r = tmp_path_factory.mktemp("projet")
    produits = shutil.ignore_patterns("__pycache__", "empreintes.json", "entreprises.csv", "modele.yaml", "reparations.jsonl")
    for nom in ("consigne", "lecteur", "docs", "gel"):
        shutil.copytree(RACINE / nom, r / nom, ignore=produits)
    for nom in ("modeles.yaml", "llama.yaml", "contraintes.txt"):
        shutil.copy(RACINE / nom, r / nom)
    (r / "gel/entreprises.csv").write_text("cik,ticker,nom,rang_taille\n" + "".join(f"{i},T{i},N,{i}\n" for i in range(1, 251)))
    d, _ = faux.creer(r, 2)
    f = d / "lectures-gemma.jsonl"
    f.write_text("".join(json.dumps(json.loads(x) | {"secondes": 200.0}, ensure_ascii=False) + "\n" for x in f.read_text().splitlines()))
    gel.ecrire_etat(r, d, faux.DEBUT, faux.FIN)
    remesurer(d)
    return r


@pytest.fixture
def projet(modele_de_projet, tmp_path, monkeypatch):
    monkeypatch.setattr(gel, "_maintenant", lambda: "2027-04-09T16:00:00+00:00")
    shutil.copytree(modele_de_projet, tmp_path / "p")
    return tmp_path / "p"


def remesurer(dossier):
    (dossier / "mesures.json").write_text(json.dumps(essais.mesurer_lot(dossier)))


def changer(chemin):
    chemin.write_text(chemin.read_text() + "\n# x\n")


def reparer(racine, fichiers, telecharger=faux.telecharger, chercher=faux.chercher, relectures=None):
    return gel.reparer(racine, fichiers, "coquille", "a@b", relectures, telecharger, chercher)


def test_gel_puis_verification(projet):
    gel.geler(projet, "gemma")
    assert gel.verifier(projet) == []
    m = yaml.safe_load((projet / "gel/modele.yaml").read_text())
    assert m["nom"] == "gemma" and m["sha256"].startswith("93567e57") and m["reglages"]["seed"] == 20270112
    with pytest.raises(Alerte, match="existe déjà"):
        gel.geler(projet, "gemma")


def test_apres_le_gel_seule_la_configuration_gelee_est_lue(projet, monkeypatch):
    monkeypatch.setattr(lecteur, "RACINE", projet)
    gel.geler(projet, "gemma")
    f = projet / "modeles.yaml"
    f.write_text(f.read_text().replace("limite_texte: 8000", "limite_texte: 500").replace("temperature: 0", "temperature: 1").replace("93567e57", "00000000"))
    assert lecteur.reglages()["temperature"] == 0 and lecteur.reglages()["limite_texte"] != 500
    assert lecteur.modele_config("gemma")["sha256"].startswith("93567e57")
    with pytest.raises(Alerte, match="qwen"):
        lecteur.modele_config("qwen")


@pytest.mark.parametrize("fichier", ["gel/regles.yaml", "gel/entreprises.csv", "gel/modele.yaml", "consigne/criteres.yaml", "consigne/consigne.txt",
                                     "llama.yaml", "contraintes.txt", SPEC])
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


@pytest.mark.parametrize("nom", ["tirage.csv", "lectures-gemma.jsonl", "notes_brice.csv", "mesures.json", "etat.json", "pertinence_brice-gemma.csv"])
def test_les_pieces_de_l_essai_sont_gelees(projet, nom):
    gel.geler(projet, "gemma")
    (projet / "essais/lot-2" / nom).write_text("")
    assert gel.verifier(projet) == [f"essai modifié : essais/lot-2/{nom}"]


@pytest.mark.parametrize("fichier", ["consigne/criteres.yaml", "consigne/consigne.txt", "llama.yaml", "modeles.yaml", "contraintes.txt",
                                     "lecteur/controle.py", "lecteur/__init__.py"])
def test_gel_refuse_ce_qui_n_a_pas_ete_essaye(projet, fichier):
    changer(projet / fichier)
    with pytest.raises(Alerte, match=f"changé depuis l'essai.*{fichier}"):
        gel.geler(projet, "gemma")
    assert not (projet / "gel/empreintes.json").exists()


def test_gel_refait_les_mesures(projet):
    f = projet / "essais/lot-2/mesures.json"
    m = json.loads(f.read_text())
    m["modeles"]["gemma"]["stabilite"] = 0.99
    f.write_text(json.dumps(m))
    with pytest.raises(Alerte, match="mesures"):
        gel.geler(projet, "gemma")


def test_gel_refuse_un_modele_non_retenu(projet):
    with pytest.raises(Alerte, match="qwen"):
        gel.geler(projet, "qwen")
    d = projet / "essais/lot-2"
    for m in ("qwen", "gemma"):
        (d / f"lectures-{m}.jsonl").write_text("")
    remesurer(d)
    with pytest.raises(Alerte, match="gemma"):
        gel.geler(projet, "gemma")
    (d / "mesures.json").unlink()
    with pytest.raises(Alerte, match="aucune mesure"):
        gel.geler(projet, "gemma")


def test_un_lot_plus_recent_non_mesure_bloque_le_gel(projet):
    shutil.copytree(projet / "essais/lot-2", projet / "essais/lot-10")
    (projet / "essais/lot-10/mesures.json").unlink()
    with pytest.raises(Alerte, match="lot 10"):
        gel.geler(projet, "gemma")


def test_code_change_sans_puis_avec_reparation(projet):
    gel.geler(projet, "gemma")
    changer(projet / "lecteur/extraction.py")
    assert gel.verifier(projet) == ["code modifié sans réparation : lecteur/extraction.py"]
    reparer(projet, ["lecteur/extraction.py"])
    assert gel.verifier(projet) == []
    ligne = json.loads((projet / "gel/reparations.jsonl").read_text())
    assert ligne["motif"] == "coquille" and ligne["lectures_rejouees"] == 100 and list(ligne["fichiers"]) == ["lecteur/extraction.py"]
    changer(projet / "lecteur/extraction.py")
    assert gel.verifier(projet) == ["code modifié sans réparation : lecteur/extraction.py"]


def test_reparation_refusee_si_le_texte_change(projet):
    gel.geler(projet, "gemma")
    changer(projet / "lecteur/extraction.py")
    with pytest.raises(Alerte, match="le texte extrait a changé"):
        reparer(projet, ["lecteur/extraction.py"], telecharger=lambda u, c: faux.telecharger(u, c) + b"<p>ajout</p>")
    assert not (projet / "gel/reparations.jsonl").exists()


def test_reparation_refusee_si_un_autre_document_est_choisi(projet):
    gel.geler(projet, "gemma")
    changer(projet / "lecteur/sec.py")
    with pytest.raises(Alerte, match="le document choisi a changé"):
        reparer(projet, ["lecteur/sec.py"], chercher=lambda *a: replace(faux.chercher(*a), url="https://x/99.2"))


def test_reparation_refusee_si_un_autre_ecart_reste(projet):
    gel.geler(projet, "gemma")
    changer(projet / "lecteur/extraction.py")
    changer(projet / "lecteur/controle.py")
    with pytest.raises(Alerte, match="controle.py"):
        reparer(projet, ["lecteur/extraction.py"])


@pytest.mark.parametrize("fichier", ["lecteur/modele.py", "lecteur/lecture.py", "lecteur/__init__.py"])
def test_le_code_qui_parle_au_modele_exige_de_vraies_relectures(projet, tmp_path, fichier):
    gel.geler(projet, "gemma")
    changer(projet / fichier)
    with pytest.raises(Alerte, match="relectures"):
        reparer(projet, [fichier])
    archivees = (projet / "essais/lot-2/lectures-gemma.jsonl").read_text().splitlines(keepends=True)
    f = tmp_path / "relectures.jsonl"
    f.write_text("".join(archivees[:2]))  # deux lectures de la même entreprise
    with pytest.raises(Alerte, match="relectures"):
        reparer(projet, [fichier], relectures=f)
    fausse = replace(Lecture.depuis_ligne(archivees[5]), reponse="autre")
    f.write_text(archivees[0] + fausse.en_ligne() + "\n")
    with pytest.raises(Alerte, match="autre réponse"):
        reparer(projet, [fichier], relectures=f)
    f.write_text(archivees[0] + archivees[5].replace('"secondes": 200.0', '"secondes": 250.0'))
    reparer(projet, [fichier], relectures=f)
    assert gel.verifier(projet) == []


@pytest.mark.parametrize("liste", ["1,A,Aa,1\n1,B,Bb,2\n", "1,A,Aa,1\n2,B,Bb,1\n", "1,A,Aa,1\n", "", None])
def test_liste_invalide(projet, liste):
    f = projet / "gel/entreprises.csv"
    f.unlink() if liste is None else f.write_text("cik,ticker,nom,rang_taille\n" + liste)
    with pytest.raises(Alerte, match="entreprises"):
        gel.geler(projet, "gemma")


def test_avant_le_gel_rien_a_verifier(projet):
    assert gel.verifier(projet) == []


def test_composer_la_liste():
    constituants = "Symbol,Security,CIK\nGOOGL,Alphabet A,10\nGOOG,Alphabet C,10\nZZ,Zed,11\nBRK.B,Berkshire,0000000012\nAA,Alcoa,13\n"
    contenu, sans_taille = gel.composer_liste(constituants, {13: 5e9, 10: 3e12})
    assert contenu.splitlines() == ["cik,ticker,nom,rang_taille", "10,GOOGL,Alphabet A,1", "13,AA,Alcoa,2", "12,BRK.B,Berkshire,3", "11,ZZ,Zed,4"]
    assert sans_taille == ["BRK.B", "ZZ"]


def test_tailles_du_tableau_du_juge():
    """Une société qui a changé de numéro à la SEC en porte plusieurs, séparés par des barres."""
    assert gel.lire_tailles("symbole,cik,cap\nAAPL,320193,5e12\nAVGO,1441634|1649338,2e12\n") == {
        320193: 5e12, "AAPL": 5e12, 1441634: 2e12, 1649338: 2e12, "AVGO": 2e12}


def test_societe_reconnue_par_son_symbole_si_son_numero_a_change():
    contenu, sans = gel.composer_liste("Symbol,Security,CIK\nAA,Alcoa,1\nXOM,Exxon,2115436\n", {1: 5e9, 34088: 6e11, "XOM": 6e11})
    assert contenu.splitlines()[1] == "2115436,XOM,Exxon,1" and sans == []


def test_conditions_de_lecture(monkeypatch):
    c = modele.conditions("qwen")
    assert c == modele.conditions("qwen") and c != modele.conditions("gemma") and c != modele.conditions("qwen", "zen4")
    monkeypatch.setattr(modele, "reglages", lambda: {"temperature": 1})
    assert modele.conditions("qwen") != c


def test_regles_conformes_a_la_spec():
    r = yaml.safe_load((RACINE / "gel/regles.yaml").read_text())
    assert len(r["decisions"]) == 12 and [str(r["decisions"][i]) for i in (0, -1)] == ["2027-05-28", "2030-02-28"]
    assert (r["portefeuille"]["nombre"], r["portefeuille"]["poids"], r["minimum_notees"], r["frais"]) == (10, 0.10, 300, 0.001)
    assert r["verdicts"]["lecture_utile"]["saisons_positives"] == 9 and r["temoins"]["tirages"]["a_battre"] == 900
    assert r["communiques"]["depuis"] == "veille_de_la_decision_precedente_exclue"


def test_le_depot_respecte_son_gel():
    assert gel.verifier(RACINE) == []


def decider(projet, n=300, sortie=None):
    """Une première décision officielle, avec ses lectures archivées."""
    from lecteur.cadre import cadre
    from lecteur.decision import decider as publier
    from lecteur.registre import ajouter, dossier_de, ligne_lecture
    from tests.saison import CONTACT, journal, lue, ny
    c = cadre(projet)
    s = c.saisons[0]
    ajouter(dossier_de(c, s) / "lectures.jsonl", [ligne_lecture(lue(i, "2027-05-20", 9 - i / 100)) for i in range(1, n + 1)], CONTACT)
    journal(c, ny(2027, 5, 28, 7, 17))
    return publier(c, ny(2027, 5, 28, 11), CONTACT, lambda cik, ticker, contact: {sortie: None, 5: "NEUF"}.get(cik, ticker))


@pytest.fixture
def gele(projet):
    f = projet / "gel/entreprises.csv"
    f.write_text("cik,ticker,nom,rang_taille\n" + "".join(f"{i},T{i},N,{i}\n" for i in range(1, 351)))
    gel.geler(projet, "gemma")
    return projet


@pytest.mark.parametrize("fichier", ["lecteur/cadre.py", "lecteur/registre.py", "lecteur/passage.py", "lecteur/machine.py", "lecteur/decision.py", "lecteur/temoin.py"])
def test_le_code_de_decision_est_gele(gele, fichier):
    changer(gele / fichier)
    assert gel.verifier(gele) == [f"code modifié sans réparation : {fichier}"]


def test_le_code_de_decision_peut_changer_avant_le_gel_sans_nouveau_lot(projet):
    changer(projet / "lecteur/decision.py")
    gel.geler(projet, "gemma")
    assert gel.verifier(projet) == []


def interdit(*_):
    raise AssertionError("la SEC n'a pas à être appelée")


def test_reparer_la_decision_recalcule_les_positions_publiees(gele):
    assert decider(gele, sortie=3)["sorties"] == ["T3"]
    changer(gele / "lecteur/decision.py")
    reparer(gele, ["lecteur/decision.py"], interdit, interdit)
    ligne = json.loads((gele / "gel/reparations.jsonl").read_text())
    assert gel.verifier(gele) == [] and (ligne["lectures_rejouees"], ligne["decisions_recalculees"]) == (0, 1)


@pytest.mark.parametrize("fichier, ancien, nouveau, motif", [
    ("positions.csv", "T2,0.10", "T12,0.10", "positions"),
    ("saisons/2027-05-28/notes.csv", "8.98", "8.97", "notes"),
])
def test_reparation_refusee_si_une_decision_change(gele, fichier, ancien, nouveau, motif):
    decider(gele)
    f = gele / "resultats" / fichier
    assert ancien in f.read_text()
    f.write_text(f.read_text().replace(ancien, nouveau, 1))
    changer(gele / "lecteur/registre.py")
    with pytest.raises(Alerte, match=f"{motif}.*nouvelle stratégie"):
        reparer(gele, ["lecteur/registre.py"], interdit, interdit)


def test_reparation_refusee_si_le_classement_change(gele, monkeypatch):
    decider(gele)
    monkeypatch.setattr(gel.decision, "classer", lambda notees, rangs: sorted(notees.values(), key=lambda x: x.total))
    changer(gele / "lecteur/decision.py")
    with pytest.raises(Alerte, match="nouvelle stratégie"):
        reparer(gele, ["lecteur/decision.py"], interdit, interdit)


def test_gel_refuse_apres_la_premiere_decision(projet, monkeypatch):
    monkeypatch.setattr(gel, "_maintenant", lambda: "2027-05-28T12:00:00+00:00")
    with pytest.raises(Alerte, match="après le départ"):
        gel.geler(projet, "gemma")
    assert not (projet / "gel/empreintes.json").exists()


def test_gel_refuse_douze_decisions_sans_lendemain(projet):
    f = projet / "gel/regles.yaml"
    f.write_text(f.read_text().replace("2029-12-03, 2030-03-01]", "2029-12-03]"))
    with pytest.raises(Alerte, match="lendemain"):
        gel.geler(projet, "gemma")


@pytest.mark.parametrize("module, nom, faux", [
    ("decision", "classer", lambda notees, rangs: sorted(notees.values(), key=lambda x: x.total)),
    ("decision", "SANS_ATTENDRE", __import__("datetime").time(8)),
    ("passage", "PAR_MACHINE", 1),
])
def test_avant_la_premiere_decision_le_cas_temoin_garde_le_comportement(gele, monkeypatch, module, nom, faux):
    monkeypatch.setattr(__import__(f"lecteur.{module}", fromlist=["x"]), nom, faux)
    changer(gele / f"lecteur/{module}.py")
    with pytest.raises(Alerte, match="cas témoin.*nouvelle stratégie"):
        reparer(gele, [f"lecteur/{module}.py"], interdit, interdit)
