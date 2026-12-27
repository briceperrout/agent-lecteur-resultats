import json
import subprocess

import pytest

from lecteur import Alerte, essais
from lecteur import __main__ as commandes
from tests import lot as faux


@pytest.fixture
def tirage():
    return essais.composer(faux.LISTE, 1, set(), None, None, "a@b", faux.chercher, faux.telecharger)[0]


def remplie(tirage, note="1"):
    lignes = essais.feuille(tirage).splitlines()
    return "\n".join([lignes[0], *(x.rstrip(",") + f",{note}" * 5 for x in lignes[1:])])


def test_feuille(tirage):
    lignes = essais.feuille(tirage).splitlines()
    assert lignes[0] == "cik,entreprise,lien,previsions,demande,benefice,marges,mauvaises_nouvelles"
    assert len(lignes) == 11
    assert [int(x.split(",")[0]) for x in lignes[1:]] == [x.communique.cik for x in tirage[:10]]
    assert lignes[1].endswith(",,,,,") and "https://x/" in lignes[1]


def test_lire_feuille(tirage):
    assert essais.lire_feuille(remplie(tirage)) == {x.communique.cik: 5 for x in tirage[:10]}
    assert set(essais.lire_feuille(remplie(tirage, "-2")).values()) == {-10}
    assert set(essais.lire_feuille(remplie(tirage, "+1")).values()) == {5}


def test_feuille_enregistree_par_un_tableur_francais(tirage):
    import csv
    import io
    b = io.StringIO()
    csv.writer(b, delimiter=";").writerows(csv.reader(io.StringIO(remplie(tirage))))
    assert essais.lire_feuille("\ufeff" + b.getvalue()) == {x.communique.cik: 5 for x in tirage[:10]}


@pytest.mark.parametrize("note", ["", "3", "-3", "1.5", "oui"])
def test_case_invalide(tirage, note):
    with pytest.raises(Alerte, match="Société, .* previsions"):
        essais.lire_feuille(remplie(tirage, note))


def test_ligne_manquante(tirage):
    with pytest.raises(Alerte, match="10 communiqués"):
        essais.lire_feuille("\n".join(remplie(tirage).splitlines()[:-1]))


def test_feuille_sans_les_bonnes_colonnes():
    with pytest.raises(Alerte, match="colonnes"):
        essais.lire_feuille("a,b\n1,2\n")


@pytest.fixture
def projet(tmp_path, monkeypatch):
    dossier, _ = faux.creer(tmp_path)
    monkeypatch.setattr(commandes, "RACINE", tmp_path)

    def enregistrer():
        for a in (["init"], ["add", "."], ["commit", "-m", "notes"]):
            subprocess.run(["git", "-C", tmp_path, "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True)
    return dossier, enregistrer


def mesurer():
    commandes.principal(["mesurer", "--lot", "1"])


def test_mesurer_refuse_des_notes_non_enregistrees(projet):
    d, enregistrer = projet
    with pytest.raises(Alerte, match="enregistre d'abord"):
        mesurer()
    enregistrer()
    (d / "notes_brice.csv").write_text((d / "notes_brice.csv").read_text() + "\n")
    with pytest.raises(Alerte, match="enregistre d'abord"):
        mesurer()


def modifier(fichier, fonction):
    lignes = [json.loads(x) for x in fichier.read_text().splitlines()]
    fichier.write_text("".join(json.dumps(x) + "\n" for x in fonction(lignes)))


def test_mesurer(projet, capsys):
    d, enregistrer = projet
    modifier(d / "lectures-gemma.jsonl", lambda l: [x | {"secondes": 200.0} for x in l])
    enregistrer()
    mesurer()
    m = json.loads((d / "mesures.json").read_text())
    assert m["choix"] == "gemma" and m["modeles"]["qwen"]["reussi"] and m["modeles"]["qwen"]["coupes"] == 20
    ecrit = (d / "mesures.md").read_text()
    assert "| gemma |" in ecrit and "Textes coupés" in ecrit and "Même classement" in ecrit and "gemma" in capsys.readouterr().out


@pytest.mark.parametrize("defaut, motif", [
    (lambda l: l[:-1], "20 communiqués lus 5 fois"),
    (lambda l: [], "aucune lecture"),
    (lambda l: [x | {"modele": "gemma"} for x in l], "autre modèle"),
    (lambda l: [l[0] | {"conditions": "x"}, *l[1:]], "réglages"),
    (lambda l: [x | {"empreinte": "0" * 64} for x in l], "ne correspondent pas au tirage"),
])
def test_un_modele_en_defaut_n_empeche_pas_de_mesurer_l_autre(projet, defaut, motif):
    d, enregistrer = projet
    modifier(d / "lectures-qwen.jsonl", defaut)
    enregistrer()
    mesurer()
    m = json.loads((d / "mesures.json").read_text())
    assert m["choix"] == "gemma" and m["modeles"]["qwen"]["reussi"] is False and motif in m["modeles"]["qwen"]["motif"]
    assert motif in (d / "mesures.md").read_text()


def test_le_correcteur_est_nomme_dans_les_mesures(projet):
    """Si quelqu'un d'autre que Brice a noté, le résultat le dit."""
    d, enregistrer = projet
    for f in [*d.glob("notes_brice.csv"), *d.glob("pertinence_brice-*.csv")]:
        f.rename(d / f.name.replace("brice", "claude"))
    enregistrer()
    mesurer()
    assert json.loads((d / "mesures.json").read_text())["correcteur"] == "claude"
    ecrit = (d / "mesures.md").read_text()
    assert "Même classement que Claude" in ecrit and "Brice" not in ecrit


def test_un_seul_correcteur_par_lot(projet):
    d, enregistrer = projet
    (d / "notes_claude.csv").write_text((d / "notes_brice.csv").read_text())
    enregistrer()
    with pytest.raises(Alerte, match="une seule feuille"):
        mesurer()


def test_feuille_de_pertinence(projet):
    """Cinquante citations : les dix communiqués du correcteur, lecture officielle seulement."""
    d, _ = projet
    lignes = essais.feuille_pertinence(d, "gemma").splitlines()
    assert lignes[0] == "cik,entreprise,critere,note,citation,raison,justifie" and len(lignes) == 51


@pytest.mark.parametrize("non, taux, reussi", [(0, 1.0, True), (5, 0.9, True), (6, 0.88, False)])
def test_pertinence(projet, non, taux, reussi):
    d, enregistrer = projet
    faux.juger(d, "gemma", non)
    enregistrer()
    mesurer()
    m = json.loads((d / "mesures.json").read_text())["modeles"]["gemma"]
    assert (m["pertinence"], m["reussi"]) == (taux, reussi)


def test_pertinence_pas_encore_jugee(projet):
    d, enregistrer = projet
    (d / "pertinence_brice-gemma.csv").unlink()
    enregistrer()
    mesurer()
    m = json.loads((d / "mesures.json").read_text())
    assert m["modeles"]["gemma"]["pertinence"] is None and m["choix"] == "qwen" and "à juger" in (d / "mesures.md").read_text()


@pytest.mark.parametrize("abime", [lambda t: t.replace(",oui", ",", 1), lambda t: "\n".join(t.splitlines()[:-1]), lambda t: t.replace("Orders increased", "Orders fell", 1)])
def test_jugement_incomplet_ou_d_une_autre_lecture(projet, abime):
    d, _ = projet
    f = d / "pertinence_brice-gemma.csv"
    f.write_text(abime(f.read_text()))
    m = essais.mesurer_lot(d)["modeles"]["gemma"]
    assert m["reussi"] is False and "pertinence" in m["motif"]
