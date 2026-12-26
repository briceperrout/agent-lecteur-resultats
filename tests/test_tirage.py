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
