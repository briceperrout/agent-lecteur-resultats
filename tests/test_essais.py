from dataclasses import replace
from pathlib import Path

import pytest

from lecteur import Alerte, essais
from lecteur.lecture import Lecture

BASE = Lecture.depuis_ligne((Path(__file__).parent / "exemples/lecture.jsonl").read_text())


def lecture(cik, ordre, total, fausse=False, secondes=100.0):
    notes = [replace(n, exacte=not (fausse and n.critere == "demande")) for n in BASE.notes]
    return replace(BASE, communique=replace(BASE.communique, cik=cik), ordre=ordre, total=float(total), notes=notes, secondes=secondes)


def lot(total=lambda cik, ordre: cik, **k):
    return [lecture(c, o, total(c, o), **k) for c in range(1, 21) for o in range(5)]


def test_tirage_reproductible_et_sans_reprise():
    ciks = list(range(1000, 1500))
    un = essais.tirer(ciks, 1, set())
    assert un == essais.tirer(list(reversed(ciks)), 1, set()) and len(set(un)) == 20
    deux = essais.tirer(ciks, 2, set(un))
    assert not set(un) & set(deux) and len(deux) == 20
    assert essais.tirer(ciks, 1, set(), 25)[:20] == un


def test_tirage_impossible():
    with pytest.raises(Alerte):
        essais.tirer(list(range(10)), 1, set())


def test_taux_de_citations_exactes():
    """Chaque lecture a une seule citation : les « NON DIT » ne comptent pas."""
    l = [lecture(1, 0, 1)] * 19 + [lecture(1, 0, 1, fausse=True)]
    assert essais.taux_citations(l) == 0.95
    with pytest.raises(Alerte):
        essais.taux_citations([])


def test_non_dit_avec_une_autre_note_compte_comme_faux():
    notes = [replace(n, citation="NON DIT", exacte=False) if n.critere == "demande" else n for n in BASE.notes]
    assert essais.taux_citations([replace(BASE, notes=notes)]) == 0.0


def test_stabilite():
    assert essais.stabilite(lot()) == pytest.approx(1.0)
    assert essais.stabilite(lot(lambda c, o: c if o else 21 - c)) == pytest.approx((6 * 1 + 4 * -1) / 10)
    assert essais.stabilite(lot(lambda c, o: c if o else 3)) == pytest.approx(0.6)


@pytest.mark.parametrize("lectures", [lot()[:-1], lot()[:95], lot() + [lecture(1, 0, 1)]])
def test_stabilite_refuse_un_lot_incomplet(lectures):
    with pytest.raises(Alerte, match="20 communiqués lus 5 fois"):
        essais.stabilite(lectures)


@pytest.mark.parametrize("modele, brice, meme", [
    (1.2, 3, True), (1.0, 0, True), (1.1, 1, False), (-1.2, -4, True), (-1.0, 0, True), (-1.5, 2, False), (0.0, -1, True)])
def test_meme_sens(modele, brice, meme):
    assert essais.accord({1: modele}, {1: brice}) == int(meme)


def test_accord_exige_les_memes_entreprises():
    with pytest.raises(Alerte):
        essais.accord({1: 1.0}, {2: 1})


def test_mesurer():
    brice = {c: c for c in range(1, 11)}
    m = essais.mesurer(lot(secondes=360.0), brice, 0.98)
    assert m == {"citations": 1.0, "stabilite": 1.0, "classement": 1.0, "pertinence": 0.98, "accord": 10, "secondes": 360.0, "coupes": 0, "non_dit": 0.8, "reussi": True}
    assert not essais.mesurer(lot(fausse=True), brice, 0.98)["reussi"]


@pytest.mark.parametrize("citations, stabilite, classement, pertinence, reussi", [
    (0.95, 0.8, 0.8, 0.9, True), (0.9499, 0.9, 1.0, 1.0, False), (1.0, 0.7999, 1.0, 1.0, False), (1.0, 1.0, 0.7999, 1.0, False),
    (1.0, 1.0, 1.0, 0.8999, False), (1.0, 1.0, 1.0, None, False)])
def test_seuils(citations, stabilite, classement, pertinence, reussi):
    m = {"citations": citations, "stabilite": stabilite, "classement": classement, "pertinence": pertinence, "accord": 0}
    assert essais.reussi(m) is reussi


def test_classement():
    ref = {1: -3, 2: 0, 3: 0, 4: 5}
    assert essais.classement({1: -1.0, 2: 0.2, 3: 0.2, 4: 9.0}, ref) == pytest.approx(1.0)
    assert essais.classement({1: 9.0, 2: 0.2, 3: 0.2, 4: -1.0}, ref) == pytest.approx(-1.0)
    assert essais.classement({1: 1.0, 2: 1.0, 3: 1.0, 4: 1.0}, ref) == 0.0
    with pytest.raises(Alerte):
        essais.classement({1: 1.0}, ref)


def mesure(stabilite, secondes, reussi=True):
    return {"stabilite": stabilite, "secondes": secondes, "reussi": reussi}


def test_choix_du_modele():
    assert essais.choisir({"a": mesure(0.9, 5), "b": mesure(0.95, 9)}) == "b"
    assert essais.choisir({"a": mesure(0.9, 5), "b": mesure(0.95, 9, False)}) == "a"
    assert essais.choisir({"a": mesure(0.9, 5), "b": mesure(0.9, 3)}) == "b"
    assert essais.choisir({"a": mesure(0.9, 5, False)}) is None


def test_un_lot_exige_tous_les_precedents(tmp_path):
    with pytest.raises(Alerte, match="lot 1"):
        essais.deja_vus(tmp_path, avant_le_lot=2)
