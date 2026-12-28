"""Archives d'une saison, en ajout seul : lectures, refus, journal. L'état d'une saison se recalcule toujours depuis ces lignes."""

import json
import subprocess
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path

from lecteur import Alerte
from lecteur.cadre import Cadre, Saison
from lecteur.lecture import Lecture
from lecteur.sec import NEW_YORK


@dataclass(frozen=True)
class Refus:
    cik: int
    ticker: str
    accession: str
    depose_le: datetime
    motif: str
    definitif: bool  # deux lectures fausses : l'entreprise est écartée pour toute la saison


@dataclass(frozen=True)
class Etat:
    notees: dict[int, Lecture]
    refus: dict[int, Refus]
    connus: set[str]  # dépôts déjà lus ou refusés
    definitifs: set[int]


def ligne_lecture(x: Lecture) -> str:
    return x.en_ligne()


def ligne_refus(x: Refus) -> str:
    return json.dumps(asdict(x) | {"depose_le": x.depose_le.isoformat()}, ensure_ascii=False)


def refus_depuis(ligne: str) -> Refus:
    d = json.loads(ligne)
    return Refus(**d | {"depose_le": datetime.fromisoformat(d["depose_le"]).astimezone(NEW_YORK)})


def dossier_de(c: Cadre, s: Saison) -> Path:
    return c.dossier / "saisons" / s.decision.isoformat()


def lignes(chemin: Path) -> list[str]:
    """Coupées au seul retour à la ligne : une citation peut contenir d'autres séparateurs, que `splitlines` prendrait pour une fin de ligne."""
    return [x for x in chemin.read_text(encoding="utf-8").split("\n") if x] if chemin.exists() else []


def decisions(c: Cadre) -> dict[date, dict]:
    return {date.fromisoformat(x["decision"]): x for x in map(json.loads, lignes(c.dossier / "decisions.jsonl"))}


def decision_attendue(c: Cadre, jour: date) -> Saison | None:
    """Première décision arrivée à son jour, ou dépassée, et pas encore inscrite."""
    faites = decisions(c)
    return next((s for s in c.saisons if s.decision <= jour and s.decision not in faites), None)


def etat(c: Cadre, s: Saison) -> Etat:
    """Pour chaque entreprise, seul le dernier communiqué de la saison compte, même s'il a été refusé."""
    d = dossier_de(c, s)
    lectures = [Lecture.depuis_ligne(x) for x in lignes(d / "lectures.jsonl")]
    refus = [refus_depuis(x) for x in lignes(d / "refus.jsonl")]
    definitifs = {x.cik for x in refus if x.definitif}
    dernier: dict[int, tuple[datetime, str, Lecture | Refus]] = {}
    for x in (*lectures, *refus):
        depot = x.communique if isinstance(x, Lecture) else x
        if depot.cik in definitifs and not (isinstance(x, Refus) and x.definitif):
            continue
        cle = (depot.depose_le, depot.accession, x)
        if depot.cik not in dernier or cle[:2] > dernier[depot.cik][:2]:
            dernier[depot.cik] = cle
    return Etat(
        notees={cik: x for cik, (_, _, x) in dernier.items() if isinstance(x, Lecture)},
        refus={cik: x for cik, (_, _, x) in dernier.items() if isinstance(x, Refus)},
        connus={x.communique.accession for x in lectures} | {x.accession for x in refus},
        definitifs=definitifs,
    )


def verifier_le_secret(texte: str, contact: str) -> None:
    if contact.strip() and contact.strip().casefold() in texte.casefold():
        raise Alerte("écriture refusée : le contact SEC apparaît dans ce qui serait publié")


def ajouter(chemin: Path, nouvelles: list[str], contact: str) -> None:
    if not nouvelles:
        return
    bloc = "".join(x + "\n" for x in nouvelles)
    verifier_le_secret(bloc, contact)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with open(chemin, "a", encoding="utf-8", newline="") as f:
        f.write(bloc)


def ecarts_d_ajout(avant: str, apres: str) -> bool:
    """Vrai si une ligne déjà publiée a changé ou disparu."""
    return not apres.startswith(avant)


def verifier_ajout_seul(racine: Path, dossier: Path) -> None:
    """Comparer les archives au dernier commit : aucune ligne publiée ne doit avoir changé."""
    def git(*arguments: str) -> bytes:
        return subprocess.run(["git", "-C", str(racine), *arguments], capture_output=True, check=True).stdout

    relatif = dossier.relative_to(racine).as_posix()
    for nom in filter(None, git("ls-tree", "-r", "-z", "--name-only", "HEAD", "--", relatif).decode().split("\0")):
        fichier = racine / nom
        if not fichier.exists() or ecarts_d_ajout(git("show", f"HEAD:{nom}").decode(), fichier.read_bytes().decode()):
            raise Alerte(f"une ligne déjà publiée a changé ou disparu : {nom}")
