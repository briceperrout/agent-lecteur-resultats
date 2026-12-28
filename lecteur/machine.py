"""La part d'une machine. Chaque résultat est écrit aussitôt : une panne ne perd que ce qui n'est pas encore lu."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import date
from pathlib import Path

from lecteur import Alerte, Panne, extraction, lecture, sec
from lecteur.registre import Arret, Refus, ligne_arret, ligne_lecture, ligne_refus
from lecteur.sec import Communique


def lire_sa_part(
    lot: list[Communique], jour: date, sortie: Path, contact: str, nom: str, conditions: str,
    ouvrir: Callable[[], AbstractContextManager], encore_le_temps: Callable[[], bool],
) -> None:
    """`ouvrir` démarre le modèle. S'il s'arrête sur un communiqué, il est redémarré pour les suivants. S'il ne redémarre pas, la panne remonte."""
    restent = list(lot)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    with open(sortie, "w", encoding="utf-8", buffering=1) as f:
        def ecrire(genre: str, ligne: str) -> None:
            f.write(f'{{"{genre}": {ligne}}}\n')

        while restent:
            with ouvrir() as serveur:
                while restent:
                    if not encore_le_temps():
                        print(f"{len(restent)} communiqué(s) laissé(s) au prochain passage", flush=True)
                        return
                    depot = restent.pop(0)
                    try:
                        texte = extraction.texte(sec.recuperer(depot.url, contact))
                    except Panne as e:
                        print(f"{depot.ticker} : {e}, à refaire", flush=True)
                        continue
                    except Alerte as e:
                        ecrire("refus", ligne_refus(Refus(depot.cik, depot.ticker, depot.accession, depot.depose_le, f"{depot.ticker} : {e}", False)))
                        continue
                    try:
                        x = lecture.lire_officiel(depot, texte, serveur, nom, conditions)
                        ecrire("lecture", ligne_lecture(x))
                        print(f"{depot.ticker} : {x.secondes} s", flush=True)
                    except Panne as e:
                        ecrire("arret", ligne_arret(Arret(depot.cik, depot.ticker, depot.accession, jour, str(e))))
                        print(f"{depot.ticker} : {e}, le modèle redémarre", flush=True)
                        break
                    except Alerte as e:
                        ecrire("refus", ligne_refus(Refus(depot.cik, depot.ticker, depot.accession, depot.depose_le, str(e), isinstance(e, lecture.Ecartee))))
                        print(f"refus : {e}", flush=True)
