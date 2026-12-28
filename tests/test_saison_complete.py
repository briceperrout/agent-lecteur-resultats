"""Une saison accélérée : trois passages par jour, du gel au lendemain de la décision, avec des machines et une SEC qui tombent en panne."""
import json
import random
from datetime import date, datetime, timedelta, timezone

import pytest

from lecteur import Alerte, Panne, modele
from lecteur.decision import decider
from lecteur.passage import chercher, enregistrer
from lecteur.registre import decisions, dossier_de, etat, lignes, verifier_decisions
from lecteur.sec import NEW_YORK, PasEncore
from tests.saison import CONDITIONS, CONTACT, communique, lue, projet

PASSAGES = [(5, 17), (11, 17), (15, 47)]  # temps universel, comme dans nuit.yml


@pytest.mark.parametrize("graine", range(12))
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
        # Déposés à 16 h 05, ou à 19 h pour une entreprise sur six : la SEC ne les diffuse alors que le lendemain à 6 h.
        if visibles := [j for j in depots[cik] if debut < j <= fin and (cik % 6 or instant[0] >= datetime(j.year, j.month, j.day, 6, tzinfo=NEW_YORK) + timedelta(1))]:
            d = communique(cik, max(visibles).isoformat())
            if alea.random() < 0.03:  # page illisible cette fois-ci
                a = Alerte(f"T{cik} : illisible")
                a.accession, a.depose_le = d.accession, d.depose_le
                raise a
            return d
        raise PasEncore("rien")

    archives, jour, positions_a, instant, libre = {}, date(2027, 4, 9), None, [None], datetime(2027, 4, 9, tzinfo=NEW_YORK)
    while jour <= date(2027, 6, 2):
        for heure in PASSAGES:
            if alea.random() < 0.15:  # GitHub saute un passage
                continue
            maintenant = datetime(jour.year, jour.month, jour.day, *heure, tzinfo=timezone.utc).astimezone(NEW_YORK)
            maintenant = max(maintenant, libre)  # si le passage précédent n'est pas fini, celui-ci attend son tour
            instant[0] = maintenant
            t = chercher(c, maintenant, CONTACT, trouver)
            if not t.utile:
                continue
            sorties = []
            for k, lot in enumerate(t.lots):
                lus = lot[:alea.randrange(len(lot) + 1)] if alea.random() < 0.1 else lot  # machine perdue en route
                f = tmp_path / f"s{k}.jsonl"
                f.write_text("".join('{"lecture": ' + lue(d.cik, d.depose_le.date().isoformat(), note[d.cik, d.depose_le.date()]).en_ligne() + "}\n" for d in lus))
                sorties.append(f)
            duree = min(4, t.minutes / 60) if t.lots else 0.2
            fin = maintenant + timedelta(hours=duree + (alea.randrange(1, 14) if alea.random() < 0.05 and maintenant.date() != s.decision else 0))
            enregistrer(c, t, sorties, fin, CONTACT, "x")
            libre = fin
            if d := decider(c, fin, CONTACT, lambda cik, ticker, contact: ticker):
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
    absentes = attendus.keys() - e.notees.keys()
    assert len(absentes) <= 4  # au pire, ce qui était illisible le matin même
    verifier_decisions(c)
    numeros = [json.loads(x)["communique"]["accession"] for x in lignes(dossier_de(c, s) / "lectures.jsonl")]
    assert len(numeros) == len(set(numeros))
    meilleurs = sorted(attendus.keys() & e.notees.keys(), key=lambda i: (-note[i, attendus[i]], i))[:10]
    assert [x.split(",")[1] for x in lignes(c.dossier / "positions.csv")[1:]] == [f"T{i}" for i in meilleurs]
