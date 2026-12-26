import json
import subprocess
from dataclasses import replace

import pytest

from lecteur import Alerte, essais
from lecteur import __main__ as commandes
from tests.test_essais import BASE, lot
from tests.test_tirage import HTML, LISTE, chercher


@pytest.fixture
def tirage():
    return essais.composer(LISTE, 1, set(), None, None, "a@b", chercher, lambda u, c: HTML)[0]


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


@pytest.mark.parametrize("note", ["", "3", "-3", "1.5", "oui"])
def test_case_invalide(tirage, note):
    with pytest.raises(Alerte, match="Société, .* previsions"):
        essais.lire_feuille(remplie(tirage, note))


def test_ligne_manquante(tirage):
    with pytest.raises(Alerte, match="10 communiqués"):
        essais.lire_feuille("\n".join(remplie(tirage).splitlines()[:-1]))


@pytest.fixture
def projet(tmp_path, tirage, monkeypatch):
    """Un dépôt avec un lot de 20 communiqués, lus par deux modèles, dont les 10 premiers sont notés par Brice."""
    tirage = [replace(x, empreinte=BASE.empreinte, communique=replace(x.communique, cik=i)) for i, x in enumerate(tirage, 1)]
    d = tmp_path / "essais/lot-1"
    essais.ecrire_tirage(d / "tirage.csv", tirage)
    for m, secondes in (("qwen", 300.0), ("gemma", 200.0)):
        (d / f"lectures-{m}.jsonl").write_text("".join(x.en_ligne() + "\n" for x in lot(secondes=secondes)))
    lignes = essais.feuille(tirage).splitlines()
    (d / "notes_brice.csv").write_text("\n".join([lignes[0], *(x.rstrip(",") + (",0,0,0,0,1" if i < 2 else ",1,1,1,1,1") for i, x in enumerate(lignes[1:]))]))
    monkeypatch.setattr(commandes, "RACINE", tmp_path)

    def git(*a):
        subprocess.run(["git", "-C", tmp_path, "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True)
    git("init")
    return d, git


def test_mesurer_refuse_des_notes_non_enregistrees(projet):
    d, git = projet
    with pytest.raises(Alerte, match="enregistre d'abord"):
        commandes.principal(["mesurer", "--lot", "1"])
    git("add", ".")
    git("commit", "-m", "notes")
    (d / "notes_brice.csv").write_text((d / "notes_brice.csv").read_text() + "\n")
    with pytest.raises(Alerte, match="enregistre d'abord"):
        commandes.principal(["mesurer", "--lot", "1"])


def test_mesurer(projet, capsys):
    d, git = projet
    git("add", ".")
    git("commit", "-m", "notes")
    commandes.principal(["mesurer", "--lot", "1"])
    m = json.loads((d / "mesures.json").read_text())
    assert m["choix"] == "gemma" and m["modeles"]["qwen"]["secondes"] == 300.0 and m["modeles"]["qwen"]["accord"] == 9
    assert "| gemma |" in (d / "mesures.md").read_text() and "gemma" in capsys.readouterr().out


def test_mesurer_refuse_des_lectures_d_un_autre_lot(projet):
    d, git = projet
    f = d / "tirage.csv"
    f.write_text(f.read_text().replace("\n20,", "\n99,"))
    git("add", ".")
    git("commit", "-m", "notes")
    with pytest.raises(Alerte, match="ne correspondent pas au tirage"):
        commandes.principal(["mesurer", "--lot", "1"])
