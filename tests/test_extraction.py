import pytest

from lecteur import RACINE, Alerte
from lecteur.extraction import couper, empreinte, resultats_trimestriels, texte

EXEMPLE = (RACINE / "tests/exemples/communique.html").read_text(encoding="utf-8").replace("FILLER", "word " * 150)


@pytest.fixture
def lignes():
    return texte(EXEMPLE.encode()).split("\n")


def test_un_paragraphe_par_ligne_et_mots_recolles(lignes):
    assert lignes[0] == "Vantel Robotics Reports Third Quarter Results"
    assert "Revenue was $1,234 million, compared with $1,100 million a year ago." in lignes
    assert "Orders grew 22 percent." in lignes


def test_une_ligne_de_tableau_par_ligne(lignes):
    assert "Revenue | $1,234 | 1,100" in lignes
    assert "Operating margin | 18.0% | 17.2%" in lignes


def test_ce_que_le_lecteur_ne_voit_pas_disparait(lignes):
    tout = "\n".join(lignes)
    assert not any(x in tout for x in ("secret", "color", "Hidden", "EX-99.1"))
    assert "" not in lignes


@pytest.mark.parametrize("style", ["display: none", "DISPLAY:NONE;color:red", "visibility:hidden"])
def test_styles_caches(style):
    t = texte(f'<p>{"mot " * 200}</p><div style="{style}">cache</div><ix:header>xbrl</ix:header>'.encode())
    assert "cache" not in t and "xbrl" not in t


def test_tableaux_imbriques_sans_doublon():
    t = texte(f'<table><tr><td><table><tr><td>Sales</td><td>5</td></tr></table></td></tr></table><p>{"mot " * 200}</p>'.encode())
    assert t.count("Sales") == 1


def test_texte_brut():
    t = texte(("VANTEL RESULTS\n\n  Revenue   was 5\n" + "mot " * 200).encode())
    assert t.startswith("VANTEL RESULTS\nRevenue was 5\n")


def test_encodages_et_empreinte_stable():
    html = f'<p>Société “forte” — {"mot " * 200}</p>'
    utf8, cp1252 = texte(html.encode()), texte(html.encode("cp1252"))
    assert utf8 == cp1252 and "Société “forte” —" in utf8
    assert empreinte(utf8) == empreinte(cp1252) and len(empreinte(utf8)) == 64


@pytest.mark.parametrize("html", ["", "<p></p>", '<img src="a.jpg">' + "<p>mot</p>" * 100])
def test_texte_presque_vide(html):
    with pytest.raises(Alerte, match="texte trop court"):
        texte(html.encode())


def mots(t):
    return len(t.split())


def test_couper():
    t = "a b c\nd e\nf g h"
    assert couper(t, 8, mots) == (t, False)
    assert couper(t, 7, mots) == ("a b c\nd e", True)
    assert couper(t, 5, mots) == ("a b c\nd e", True)
    with pytest.raises(Alerte, match="première ligne"):
        couper(t, 2, mots)


def test_enveloppe_de_la_sec_retiree():
    brut = f"<DOCUMENT>\n<TYPE>EX-99.1\n<SEQUENCE>2\n<FILENAME>x.htm\n<TEXT>\n<html><body><p>Titre</p><p>{'mot ' * 200}</p></body></html>\n</TEXT>\n</DOCUMENT>"
    assert texte(brut.encode()).startswith("Titre\nmot")


def test_cellule_de_mise_en_page_garde_ses_paragraphes():
    t = texte(f"<table><tr><td><p>Titre</p><p>{'mot ' * 200}</p><p>Fin</p></td></tr></table>".encode())
    assert t.split("\n")[0] == "Titre" and t.split("\n")[-1] == "Fin"


def test_elements_caches_imbriques():
    t = texte(f'<div style="display:none"><p style="display:none">cache</p></div><p>{"mot " * 200}</p>'.encode())
    assert "cache" not in t


def test_page_trop_imbriquee():
    with pytest.raises(Alerte, match="mal formé"):
        texte(("<div>" * 5000 + "mot " * 200 + "</div>" * 5000).encode())


@pytest.mark.parametrize("cellules, ligne", [
    (["Operating income (loss)", "$", "128", "7.2", "%"], "Operating income (loss) | $128 | 7.2%"),
    (["Net loss", "$", "(33", ")", "(5.1", ")%"], "Net loss | $(33) | (5.1)%"),
    (["Costs", "$", "$", "(", "4", ")"], "Costs | $$(4)"),
    (["•", "Cash from operations of $5 million"], "Cash from operations of $5 million"),
    (["Merger costs", "—", "184"], "Merger costs | — | 184"),
])
def test_rangee_de_tableau_lisible(cellules, ligne):
    """La SEC met souvent « $ », « ) » et « % » dans leur propre case : le modèle les recopie mal."""
    rangee = "".join(f"<td>{c}</td>" for c in cellules)
    assert texte(f"<table><tr>{rangee}</tr></table><p>{'mot ' * 200}</p>".encode()).split("\n")[0] == ligne


@pytest.mark.parametrize("appel", ["<sup>1</sup>", "<sup>(b)</sup>", "<sup>(1),(2)</sup>", "<sup>*</sup>"])
def test_appels_de_note_retires(appel):
    assert "margin grew" in texte(f"<p>margin{appel} grew</p><p>{'mot ' * 200}</p>".encode())


def test_un_exposant_qui_a_du_sens_reste():
    assert "the 3rd quarter" in texte(f"<p>the 3<sup>rd</sup> quarter</p><p>{'mot ' * 200}</p>".encode())


def test_puce_de_liste_retiree():
    assert texte(f"<p>• Orders grew</p><p>{'mot ' * 200}</p>".encode()).startswith("Orders grew")


@pytest.mark.parametrize("phrase, oui", [
    ("Net income for the three months ended September 30, 2026", True),
    ("Net earnings | Thirteen Weeks Ended | October 31, 2026", True),
    ("Quarter Ended September 30, 2026 | Net loss", True),
    ("Diluted EPS for the third quarter was $2.10", True),
    ("Q4 2026 Earnings Per Share $2.70 - $3.00 vs. PY", False),
    ("Monthly sales for the four weeks ended November 1 rose 3%", False),
    ("Management will speak in the third quarter", False),
])
def test_resultats_trimestriels(phrase, oui):
    assert resultats_trimestriels(phrase) is oui
