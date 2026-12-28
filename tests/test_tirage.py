from dataclasses import replace
from datetime import datetime

import pytest

from lecteur import Alerte, Panne, essais
from lecteur.extraction import empreinte, texte
from lecteur.sec import NEW_YORK, Communique, Entreprise

LISTE = [Entreprise(i, f"T{i}", f"Société, {i}") for i in range(1, 101)]
HTML = b"<p>" + b"mot " * 200 + b"</p>"


def chercher(cik, ticker, *_):
    return Communique(cik, ticker, f"0-26-{cik}", datetime(2026, 11, 5, 16, 15, tzinfo=NEW_YORK), f"https://x/{cik}")


def test_lot_complet():
    lot, remplaces = essais.composer(LISTE, 1, set(), None, None, "a@b", chercher, lambda u, c: HTML)
    assert [x.communique.cik for x in lot] == essais.tirer([e.cik for e in LISTE], 1, set())
    assert remplaces == [] and lot[0].empreinte == empreinte(texte(HTML)) and lot[0].nom.startswith("Société, ")


def test_une_entreprise_sans_communique_est_remplacee_par_la_suivante():
    ordre = essais.tirer([e.cik for e in LISTE], 1, set(), 22)

    def parfois(cik, *a):
        if cik == ordre[0]:
            raise Alerte("T : aucun communiqué lisible")
        return chercher(cik, *a)

    lot, remplaces = essais.composer(LISTE, 1, set(), None, None, "a@b", parfois, lambda u, c: b"" if u.endswith(f"/{ordre[1]}") else HTML)
    assert [x.communique.cik for x in lot] == ordre[2:22]
    assert len(remplaces) == 2 and "aucun communiqué" in remplaces[0] and "trop court" in remplaces[1]


def test_une_panne_arrete_le_tirage():
    def panne(*_):
        raise Panne("SEC")
    with pytest.raises(Panne):
        essais.composer(LISTE, 1, set(), None, None, "a@b", panne, lambda u, c: HTML)


def test_tirage_enregistre_et_relu(tmp_path):
    lot, _ = essais.composer(LISTE, 1, set(), None, None, "a@b", chercher, lambda u, c: HTML)
    f = tmp_path / "essais/lot-1/tirage.csv"
    essais.ecrire_tirage(f, lot)
    assert essais.lire_tirage(f) == lot
    assert essais.deja_vus(tmp_path) == essais.VUS_AVANT | {x.communique.cik for x in lot}
    assert essais.deja_vus(tmp_path, avant_le_lot=1) == essais.VUS_AVANT
    assert essais.deja_vus(tmp_path, avant_le_lot=2) == essais.deja_vus(tmp_path)


def test_reglage_relit_seulement_les_communiques_deja_notes(tmp_path):
    lots = {n: essais.composer(LISTE, n, set() if n == 1 else {1}, None, None, "a@b", chercher, lambda u, c: HTML)[0] for n in (1, 2)}
    for n, lot in lots.items():
        essais.ecrire_tirage(tmp_path / f"essais/lot-{n}/tirage.csv", lot)
        (tmp_path / f"essais/lot-{n}/notes_claude.csv").write_text("x")
    essais.ecrire_tirage(tmp_path / "essais/lot-3/tirage.csv", lots[1])  # pas encore noté
    r = essais.composer_reglage(tmp_path, None, None, "a@b", chercher, lambda u, c: HTML)
    assert [x.communique.cik for x in r] == list(dict.fromkeys(x.communique.cik for n in (1, 2) for x in lots[n][:10]))


def test_repetition_reproductible_et_sans_entreprise_deja_vue():
    liste = [Entreprise(i, f"T{i}", f"N{i}") for i in range(1, 501)]
    deja = set(range(1, 63))
    a = essais.tirer_repetition(liste, deja)
    assert a == essais.tirer_repetition(liste[::-1], deja) and len(a) == len(set(a)) == 150 and not {e.cik for e in a} & deja


def test_la_repetition_est_exclue_des_lots_suivants(tmp_path):
    assert essais.deja_vus(tmp_path) == essais.VUS_AVANT
    (tmp_path / "repetition").mkdir()
    (tmp_path / "repetition/entreprises.csv").write_text("cik,ticker,nom,rang_taille\n77,A,N,1\n88,B,N,2\n")
    assert essais.deja_vus(tmp_path, avant_le_lot=1) == essais.VUS_AVANT | {77, 88}


def test_le_fichier_de_repetition_est_bien_celui_du_tirage():
    import yaml
    from lecteur.modele import RACINE
    from lecteur.sec import entreprises
    lots = set().union(*({x.communique.cik for x in essais.lire_tirage(RACINE / f"essais/lot-{n}/tirage.csv")} for n in (1, 2, 3)))
    attendu = essais.tirer_repetition(entreprises(RACINE / "donnees/entreprises_essai.csv"), lots | essais.VUS_AVANT)
    assert entreprises(RACINE / "repetition/entreprises.csv") == attendu
    r = yaml.safe_load((RACINE / "repetition/regles.yaml").read_text())
    assert [str(r["decisions"][0]), str(r["lendemains"][0]), str(r["depuis"])] == ["2027-02-26", "2027-03-01", "2027-01-10"]
    assert (r["portefeuille"]["nombre"], r["minimum_notees"], r["modele"]) == (10, 90, "gemma")


def test_communiques_neufs_pris_dans_la_repetition(tmp_path):
    """Pour un contrôle honnête pendant la mise au point, sans toucher aux entreprises du futur lot 4."""
    from datetime import date
    (tmp_path / "repetition").mkdir()
    (tmp_path / "repetition/entreprises.csv").write_text("cik,ticker,nom,rang_taille\n" + "".join(f"{i},T{i},N{i},{i}\n" for i in range(1, 7)))

    def sans_la_3(cik, ticker, *a):
        if cik == 3:
            raise Alerte("pas de communiqué")
        return chercher(cik, ticker)
    neuves = essais.composer_neuves(tmp_path, 1, 5, date(2026, 8, 30), date(2026, 11, 29), "a@b", sans_la_3, lambda u, c: HTML)
    assert [x.communique.cik for x in neuves] == [2, 4, 5]
