from datetime import datetime

from lecteur import Alerte, reconnaissance, sec


def test_bilan_compte_les_trouves_et_les_motifs():
    liste = [sec.Entreprise(i, t, t) for i, t in enumerate(["AAA", "BBB", "CCC", "DDD"], 1)]

    def chercher(cik, ticker, *_):
        if ticker == "AAA":
            return sec.Communique(cik, ticker, "0-26-1", datetime(2026, 11, 5, tzinfo=sec.NEW_YORK), "https://x")
        raise Alerte(f"{ticker} : aucun communiqué lisible dans 0-26-{cik}" if ticker == "BBB" else f"{ticker} : SEC injoignable")

    trouves, alertes = reconnaissance.parcourir(liste, None, None, "a@b", chercher)
    assert [c.ticker for c in trouves] == ["AAA"]
    assert alertes == ["BBB : aucun communiqué lisible dans 0-26-2", "CCC : SEC injoignable", "DDD : SEC injoignable"]
    assert reconnaissance.bilan(trouves, alertes).splitlines()[0] == "1 communiqué trouvé sur 4, 3 alertes"
