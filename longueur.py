import os, random, re
from datetime import date
from pathlib import Path
from lecteur import Alerte, extraction, modele, reglages, sec
contact = os.environ["SEC_CONTACT"]
liste = sec.entreprises(Path("donnees/entreprises_essai.csv")); random.Random(1).shuffle(liste)
ETATS = re.compile(r"^(?!.*\b(see|refer|table)\b).{0,90}\b(statements? of (consolidated )?(income|operations|earnings|cash flows?|comprehensive|financial)|(income|earnings) statements?|balance sheets?)\b.{0,60}$", re.I)
with modele.Serveur(Path("petit.gguf"), reglages(), modele.programme(Path("cache"))) as s:
    for e in liste[:150]:
        try:
            c = sec.dernier_communique(e.cik, e.ticker, date(2026, 8, 30), date(2026, 11, 29), contact)
            t = extraction.texte(sec.recuperer(c.url, contact))
        except Alerte as a:
            continue
        L = t.split("\n"); i = next((i for i, x in enumerate(L) if i > 5 and ETATS.search(x)), None)
        print("M", e.ticker, len(t.split()), s.compter(t), s.compter("\n".join(L[:i])) if i else -1, sep="\t", flush=True)
