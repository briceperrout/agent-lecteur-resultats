"""Un lot d'essai complet et cohérent, sans réseau ni modèle."""
import json
from datetime import date

from lecteur import essais, modele
from lecteur.consigne import ORDRES
from lecteur.extraction import texte
from lecteur.lecture import lire
from lecteur.modele import Reponse
from lecteur.sec import Communique, Entreprise
from datetime import datetime
from tests.relit import Confirme
from lecteur.sec import NEW_YORK

BONNE = "Orders increased 22 percent compared with last year"
DEBUT, FIN = date(2026, 8, 30), date(2026, 11, 29)
LISTE = [Entreprise(i, f"T{i}", f"Société, {i}") for i in range(1, 101)]


def page(cik):
    return (f"<p>Vantel results {cik}</p><p>{BONNE}.</p>" + "".join(f"<p>ligne {i} secret-du-texte</p>" for i in range(100))).encode()


def chercher(cik, ticker, *_):
    return Communique(cik, ticker, f"0-26-{cik}", datetime(2026, 11, 5, 16, 15, tzinfo=NEW_YORK), f"https://x/{cik}")


def telecharger(url, contact):
    return page(int(url.rsplit("/", 1)[1]))


class Serveur(Confirme):
    """Note croissante avec le rang de l'entreprise dans le lot, donc des classements identiques d'une lecture à l'autre."""
    reglages = {"limite_texte": 100}

    def __init__(self, rangs):
        self.rangs, self.cik, self.ordre = rangs, None, None

    def compter(self, t):
        return len(t.split())

    def demander(self, *_):
        p = (self.rangs[self.cik] + 1) / 21
        contenu = [{"critere": c, "citation": BONNE, "raison": "r", "note": 5 if p > 0.5 else 1} for c in ORDRES[self.ordre]]
        return Reponse(json.dumps(contenu), [{1: 1 - p, 5: p}] * 5, 300.0)


def juger(dossier, modele, non=0):
    """Jugement de pertinence rempli : tout justifie la note, sauf les `non` premières lignes."""
    lignes = essais.feuille_pertinence(dossier, modele).splitlines()
    (dossier / f"pertinence_brice-{modele}.csv").write_text(
        "\n".join([lignes[0], *(x + ("non" if i < non else "oui") for i, x in enumerate(lignes[1:]))]) + "\n", encoding="utf-8")


def creer(racine, lot=1, modeles=("qwen", "gemma")):
    dossier = racine / f"essais/lot-{lot}"
    tires, _ = essais.composer(LISTE, lot, set(), DEBUT, FIN, "a@b", chercher, telecharger)
    essais.ecrire_tirage(dossier / "tirage.csv", tires)
    s = Serveur({x.communique.cik: i for i, x in enumerate(tires)})
    for m in modeles:
        lignes = []
        for x in tires:
            for o in range(5):
                s.cik, s.ordre = x.communique.cik, o
                lignes.append(lire(x.communique, texte(page(s.cik)), s, m, o, modele.conditions(m)).en_ligne() + "\n")
        (dossier / f"lectures-{m}.jsonl").write_text("".join(lignes), encoding="utf-8")
    lignes = essais.feuille(tires).splitlines()  # dans les dix premiers rangs, le total du modèle monte de -9 à 0 : le correcteur aussi
    notes = []
    for i, x in enumerate(lignes[1:]):
        reste, cinq = 9 - i, []
        for _ in range(5):
            cinq.append(-min(2, reste))
            reste += cinq[-1]
        notes.append(x.rstrip(",") + "".join(f",{n}" for n in cinq))
    (dossier / "notes_brice.csv").write_text("\n".join([lignes[0], *notes]) + "\n", encoding="utf-8")
    for m in modeles:
        juger(dossier, m)
    return dossier, tires
