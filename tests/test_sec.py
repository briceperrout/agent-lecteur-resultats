from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
import requests

from lecteur import RACINE, Alerte, Panne, sec

NY = ZoneInfo("America/New_York")
CONTACT = "personne@exemple.test"


def soumissions(*depots):
    """Un dépôt : (numéro, formulaire, rubriques, date de dépôt)."""
    champs = ("accessionNumber", "form", "items", "filingDate")
    return {"filings": {"recent": {c: [d[i] for d in depots] for i, c in enumerate(champs)}}}


def entete(heure, *pieces, echappe=True):
    """Une pièce : (type, nom du fichier)."""
    t = f"<ACCEPTANCE-DATETIME>{heure}\n<TYPE>8-K\n<ITEMS>2.02\n"
    for type_, fichier in pieces:
        t += f"<DOCUMENT>\n<TYPE>{type_}\n<SEQUENCE>1\n<FILENAME>{fichier}\n<DESCRIPTION>X\n</DOCUMENT>\n"
    return "<HTML><PRE>" + (t.replace("<", "&lt;").replace(">", "&gt;") if echappe else t) + "</PRE></HTML>"


def test_seuls_les_8k_de_resultats_sont_gardes_du_plus_ancien_au_plus_recent():
    s = soumissions(
        ("0-26-5", "8-K", "2.02,9.01", "2026-11-05"),
        ("0-26-4", "8-K/A", "2.02", "2026-11-04"),
        ("0-26-3", "8-K", "7.01,9.01", "2026-11-03"),
        ("0-26-2", "10-Q", "", "2026-11-02"),
        ("0-26-1", "8-K", "2.02", "2026-10-20"),
    )
    assert sec.depots_resultats(s, date(2026, 8, 30), date(2026, 11, 29)) == ["0-26-1", "0-26-5"]


def test_un_depot_date_du_lendemain_reste_candidat():
    """Après 17 h 30, la SEC date le dépôt du jour ouvré suivant : l'heure exacte tranche ensuite."""
    s = soumissions(("0-26-1", "8-K", "2.02", "2026-11-30"))
    assert sec.depots_resultats(s, date(2026, 8, 30), date(2026, 11, 29)) == ["0-26-1"]


def test_piece_99_1_preferee():
    e = entete("20261105161502", ("8-K", "a.htm"), ("EX-99.2", "b.htm"), ("EX-99.1", "c.htm"))
    assert sec.piece_jointe(e) == ("c.htm", datetime(2026, 11, 5, 16, 15, 2, tzinfo=NY))


def test_entete_non_echappe_et_nom_dans_un_lien():
    e = entete("20261105161502", ("EX-99.1", '<a href="c.htm">c.htm</a>'), echappe=False)
    assert sec.piece_jointe(e)[0] == "c.htm"


def test_premiere_piece_99_lisible_a_defaut():
    e = entete("20261105161502", ("8-K", "a.htm"), ("EX-99.1", "b.pdf"), ("EX-99.3", "c.txt"), ("EX-99.4", "d.htm"))
    assert sec.piece_jointe(e)[0] == "c.txt"


@pytest.mark.parametrize("pieces", [[("8-K", "a.htm")], [("EX-99.1", "b.pdf")], [("EX-10.1", "b.htm")]])
def test_aucune_piece_lisible(pieces):
    with pytest.raises(Alerte, match="aucun communiqué lisible"):
        sec.piece_jointe(entete("20261105161502", *pieces))


RESULTATS = "<p>Net income for the three months ended September 30, 2026 was $5 million.</p><p>" + "mot " * 200 + "</p>"
PRESENTATION = "<p>Q4 2026 Earnings Per Share $2.70 - $3.00 vs. PY. Long-term growth model.</p><p>" + "mot " * 200 + "</p>"


def faux_reseau(depots, pages=None):
    """depots : numéro -> (date de dépôt, heure d'acceptation, pièces). pages : contenu des pièces, par nom de fichier."""
    lignes = [(n, "8-K", "2.02", d[0]) for n, d in depots.items()]

    def lire(url, contact):
        import json
        if "submissions" in url:
            assert url.endswith("CIK0000320193.json")
            return json.dumps(soumissions(*lignes)).encode()
        for n, (_, heure, pieces) in depots.items():
            if url == f"https://www.sec.gov/Archives/edgar/data/320193/{n.replace('-', '')}/{n}-index-headers.html":
                return entete(heure, *pieces).encode()
        return (pages or {}).get(url.rsplit("/", 1)[1], RESULTATS).encode()

    return lire


def dernier(depots, pages=None):
    return sec.dernier_communique(320193, "AAPL", date(2026, 8, 30), date(2026, 11, 29), CONTACT, lire=faux_reseau(depots, pages))


def test_le_dernier_depot_de_la_periode_est_pris():
    c = dernier({
        "0-26-1": ("2026-10-01", "20261001160000", [("EX-99.1", "un.htm")]),
        "0-26-2": ("2026-11-05", "20261105161502", [("EX-99.1", "deux.htm")]),
    })
    assert (c.accession, c.ticker, c.cik) == ("0-26-2", "AAPL", 320193)
    assert c.url == "https://www.sec.gov/Archives/edgar/data/320193/0262/deux.htm"
    assert c.depose_le == datetime(2026, 11, 5, 16, 15, 2, tzinfo=NY)


def test_bornes_de_la_periode():
    piece = [("EX-99.1", "x.htm")]
    tard = {"0-26-1": ("2026-11-30", "20261129235000", piece)}
    assert dernier(tard).accession == "0-26-1"
    avec_trop_tard = {"0-26-1": ("2026-11-05", "20261105080000", piece), "0-26-2": ("2026-11-30", "20261130070000", piece)}
    assert dernier(avec_trop_tard).accession == "0-26-1"
    with pytest.raises(Alerte, match="AAPL : aucun communiqué de résultats"):
        dernier({"0-26-1": ("2026-08-30", "20260830160000", piece)})


def test_alerte_qui_nomme_l_entreprise_et_le_depot():
    with pytest.raises(Alerte, match="AAPL : aucun communiqué lisible dans 0-26-1"):
        dernier({"0-26-1": ("2026-11-05", "20261105161502", [("EX-99.1", "x.pdf")])})


def test_entreprise_inconnue_de_la_sec():
    with pytest.raises(Alerte, match="AAPL : liste des dépôts illisible"):
        sec.dernier_communique(320193, "AAPL", date(2026, 8, 30), date(2026, 11, 29), CONTACT, lire=lambda u, c: b"<html>")


class Reponse:
    def __init__(self, code, contenu=b"ok"):
        self.status_code, self.content = code, contenu


@pytest.fixture
def reseau(monkeypatch):
    appels, suite = [], []

    def get(url, headers, timeout):
        appels.append(headers["User-Agent"])
        r = suite.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(sec.requests, "get", get)
    monkeypatch.setattr(sec.time, "sleep", lambda s: None)
    return appels, suite


def test_trois_nouveaux_essais_puis_reussite(reseau):
    appels, suite = reseau
    suite += [Reponse(429), Reponse(503), requests.ConnectionError("coupé"), Reponse(200, b"bon")]
    assert sec.recuperer("https://www.sec.gov/x", CONTACT) == b"bon"
    assert len(appels) == 4 and CONTACT in appels[0]


@pytest.mark.parametrize("reponses", [[Reponse(503)] * 4, [Reponse(403)], [requests.ConnectionError(CONTACT)] * 4])
def test_le_message_d_erreur_ne_montre_pas_le_contact(reseau, reponses):
    reseau[1].extend(reponses)
    with pytest.raises(Alerte) as e:
        sec.recuperer("https://www.sec.gov/x", CONTACT)
    assert "personne" not in str(e.value) and e.value.__cause__ is None and e.value.__suppress_context__


@pytest.mark.parametrize("contact", ["", "  ", "sans arobase"])
def test_contact_absent(reseau, contact):
    with pytest.raises(Panne, match="SEC_CONTACT"):
        sec.recuperer("https://www.sec.gov/x", contact)
    assert reseau[0] == []


def test_liste_d_essai():
    liste = sec.entreprises(RACINE / "donnees/entreprises_essai.csv")
    assert len(liste) == 500 == len({e.cik for e in liste})
    assert {"GOOGL", "FOXA", "NWSA"} <= {e.ticker for e in liste}


def test_vrai_entete():
    e = (RACINE / "tests/exemples/sec/AAPL-entete.html").read_text(encoding="utf-8")
    assert sec.piece_jointe(e) == ("a8-kex991q4202609262026.htm", datetime(2026, 11, 2, 16, 30, 23, tzinfo=NY))


def test_page_absente_ou_refus_passager(reseau):
    """Dans les deux cas, la même demande peut réussir plus tard."""
    reseau[1].extend([Reponse(404)])
    with pytest.raises(Panne, match="page absente"):
        sec.recuperer("https://www.sec.gov/x", CONTACT)
    reseau[1].extend([Reponse(403)])
    with pytest.raises(Panne):
        sec.recuperer("https://www.sec.gov/x", CONTACT)


def test_une_presentation_deposee_apres_les_resultats_est_ignoree():
    """Cas réel d'Expeditors : une présentation aux investisseurs, déposée plus tard sous la même rubrique 2.02."""
    depots = {
        "0-26-1": ("2026-11-03", "20261103083000", [("EX-99.1", "resultats.htm")]),
        "0-26-2": ("2026-11-18", "20261118083000", [("EX-99.1", "presentation.htm")]),
    }
    assert dernier(depots, {"presentation.htm": PRESENTATION}).accession == "0-26-1"
    assert dernier(depots, {"presentation.htm": "<img>"}).accession == "0-26-1"


def test_un_dernier_depot_sans_piece_lisible_laisse_la_place_au_precedent():
    assert dernier({
        "0-26-1": ("2026-11-03", "20261103083000", [("EX-99.1", "resultats.htm")]),
        "0-26-2": ("2026-11-18", "20261118083000", [("EX-99.1", "x.pdf")]),
    }).accession == "0-26-1"


def test_aucun_resultat_trimestriel():
    with pytest.raises(Alerte, match="AAPL : pas de résultats trimestriels dans 0-26-1"):
        dernier({"0-26-1": ("2026-11-05", "20261105161502", [("EX-99.1", "p.htm")])}, {"p.htm": PRESENTATION})


def faux_site(s, entetes, textes):
    def lire(url, contact):
        if "submissions" in url:
            import json
            return json.dumps(s).encode()
        return (entetes if url.endswith("-index-headers.html") else textes)[url.split("/")[-2]]
    return lire


def test_rien_encore_n_est_pas_un_refus():
    with pytest.raises(sec.PasEncore):
        sec.dernier_communique(1, "T", date(2026, 8, 30), date(2026, 11, 29), CONTACT, faux_site(soumissions(), {}, {}))


def test_un_refus_porte_le_numero_du_dernier_depot():
    s = soumissions(("0-26-1", "8-K", "2.02", "2026-10-20"), ("0-26-2", "8-K", "2.02", "2026-11-05"))
    e = {f"026{n}": entete(h, ("EX-10.1", "a.htm")).encode() for n, h in ((1, "20261020161500"), (2, "20261105161500"))}
    with pytest.raises(Alerte, match="0-26-2") as a:
        sec.dernier_communique(1, "T", date(2026, 8, 30), date(2026, 11, 29), CONTACT, faux_site(s, e, {}))
    assert not isinstance(a.value, sec.PasEncore)
    assert (a.value.accession, a.value.depose_le) == ("0-26-2", datetime(2026, 11, 5, 16, 15, tzinfo=NY))


def test_une_page_absente_est_une_panne_passagere(monkeypatch):
    """Vu une seule fois, un 404 ne doit pas écarter l'entreprise : la page peut revenir."""
    monkeypatch.setattr(sec.requests, "get", lambda *a, **k: type("R", (), {"status_code": 404})())
    monkeypatch.setattr(sec.time, "sleep", lambda s: None)
    with pytest.raises(Panne, match="page absente"):
        sec.recuperer("https://x", CONTACT)
