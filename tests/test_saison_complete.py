"""Une saison accélérée : trois passages par jour, du gel au lendemain de la décision, avec des machines et une SEC qui tombent en panne."""
import json
import random
from datetime import date, datetime, timedelta, timezone

import pytest

from lecteur import Panne, modele
from lecteur.decision import decider
from lecteur.passage import chercher, enregistrer
from lecteur.registre import decisions, dossier_de, etat, lignes
from lecteur.sec import NEW_YORK, PasEncore
from tests.saison import CONDITIONS, CONTACT, communique, lue, projet

PASSAGES = [(5, 17), (11, 17), (15, 47)]  # temps universel, comme dans nuit.yml


@pytest.mark.parametrize("graine", range(5))
def test_saison_complete(tmp_path, monkeypatch, graine):
    monkeypatch.setattr(modele, "conditions", lambda nom: CONDITIONS)
    alea, c = random.Random(graine), projet(tmp_path, 400)
    s = c.saisons[0]
    # Chaque entreprise publie entre le 8 avril et le 2 juin, avec une pointe de 60 le même jour. Une sur dix publie deux fois.
    pointe = date(2027, 4, 29)
    depots = {i: [pointe if i <= 60 else date(2027, 4, 8) + timedelta(alea.randrange(55))] for i in range(1, 401)}
    for i in range(1, 401, 10):
        depots[i].append(depots[i][0] + timedelta(3))
    note = {(i, j): float(alea.randint(-5, 9)) for i, js in depots.items() for j in js}

    def trouver(cik, ticker, debut, fin, contact):
        if alea.random() < 0.01:
            raise Panne("SEC")
        if visibles := [j for j in depots[cik] if debut < j <= fin]:
            return communique(cik, max(visibles).isoformat())
        raise PasEncore("rien")

    archives, jour, positions_a = {}, date(2027, 4, 9), None
    while jour <= date(2027, 6, 2):
        for heure in PASSAGES:
            if alea.random() < 0.15:  # GitHub saute un passage
                continue
            maintenant = datetime(jour.year, jour.month, jour.day, *heure, tzinfo=timezone.utc).astimezone(NEW_YORK)
            t = chercher(c, maintenant, CONTACT, trouver)
            if not t.utile:
                continue
            sorties = []
            for k, lot in enumerate(t.lots):
                lus = lot[:alea.randrange(len(lot) + 1)] if alea.random() < 0.1 else lot  # machine perdue en route
                f = tmp_path / f"s{k}.jsonl"
                f.write_text("".join('{"lecture": ' + lue(d.cik, d.depose_le.date().isoformat(), note[d.cik, d.depose_le.date()]).en_ligne() + "}\n" for d in lus))
                sorties.append(f)
            fin = maintenant + timedelta(hours=4 if t.lots else 0.2)
            enregistrer(c, t, sorties, fin, CONTACT, "x")
            if d := decider(c, fin, CONTACT, lambda cik, contact: True):
                positions_a = fin, d
            for chemin in c.dossier.rglob("*"):  # rien de publié ne change
                if chemin.is_file():
                    contenu = chemin.read_text()
                    assert contenu.startswith(archives.get(chemin, ""))
                    archives[chemin] = contenu
        jour += timedelta(1)

    assert positions_a and decisions(c).keys() == {s.decision}
    fin, d = positions_a
    assert d["etat"] == "positions" and date.fromisoformat(d["execution"]) in (s.decision, s.lendemain)
    assert fin < datetime.combine(date.fromisoformat(d["execution"]), c.heure_limite, NEW_YORK)
    attendus = {i: max(j for j in js if j <= s.fin_incluse) for i, js in depots.items() if any(s.debut_exclu < j <= s.fin_incluse for j in js)}
    e = etat(c, s)
    assert {i: x.communique.depose_le.date() for i, x in e.notees.items()} == {i: j for i, j in attendus.items() if i in e.notees}
    assert len(attendus) - len(e.notees) <= 3  # au pire, quelques pannes le matin même
    numeros = [json.loads(x)["communique"]["accession"] for x in lignes(dossier_de(c, s) / "lectures.jsonl")]
    assert len(numeros) == len(set(numeros))
    meilleurs = sorted(attendus.keys() & e.notees.keys(), key=lambda i: (-note[i, attendus[i]], i))[:10]
    assert [x.split(",")[1] for x in lignes(c.dossier / "positions.csv")[1:]] == [f"T{i}" for i in meilleurs]
