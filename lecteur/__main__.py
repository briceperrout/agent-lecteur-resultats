"""Commandes : python -m lecteur <commande>."""

import argparse
import csv
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

from lecteur import RACINE, Alerte, Panne, essais, extraction, gel, lecture, modele, reconnaissance, reglages, sec

CACHE = RACINE / "cache"
LISTE_ESSAI = RACINE / "donnees/entreprises_essai.csv"


def _periode(p: argparse.ArgumentParser, obligatoire: bool = True) -> None:
    p.add_argument("--debut", type=date.fromisoformat, required=obligatoire, help="date de départ, exclue")
    p.add_argument("--fin", type=date.fromisoformat, required=obligatoire, help="date de fin, incluse")


def _analyseur() -> argparse.ArgumentParser:
    a = argparse.ArgumentParser(prog="python -m lecteur")
    commandes = a.add_subparsers(dest="commande", metavar="commande")
    li = commandes.add_parser("lire", help="lire et noter des communiqués")
    _periode(li, obligatoire=False)
    li.add_argument("--modele", required=True)
    li.add_argument("--cik", type=int, nargs="+", required=True)
    li.add_argument("--ordres", type=int, nargs="+", help="lectures d'essai, une par ordre des critères ; sinon, lecture officielle")
    li.add_argument("--sortie", type=Path, required=True)
    li.add_argument("--tirage", type=Path, help="lire les communiqués d'un lot d'essai, à la place d'une recherche à la SEC")
    li.add_argument("--processeur", help="remplace celui de llama.yaml")
    r = commandes.add_parser("reconnaissance", help="chercher le dernier communiqué de chaque entreprise")
    _periode(r)
    r.add_argument("--textes", action="store_true", help="extraire aussi chaque texte et compter ses mots")
    ti = commandes.add_parser("tirer", help="tirer au sort les communiqués d'un lot d'essai")
    _periode(ti)
    ti.add_argument("--lot", type=int, required=True)
    me = commandes.add_parser("mesurer", help="mesurer un lot d'essai et choisir le modèle")
    me.add_argument("--lot", type=int, required=True)
    ls = commandes.add_parser("liste", help="composer la liste d'entreprises à geler")
    ls.add_argument("--constituants", type=Path, required=True, help="composition du S&P 500 : Symbol, Security, CIK")
    ls.add_argument("--tailles", type=Path, required=True, help="valeurs en bourse : cik, cap")
    ge = commandes.add_parser("geler", help="geler les règles, une seule fois")
    ge.add_argument("--modele", required=True)
    commandes.add_parser("verifier", help="vérifier que rien de gelé n'a changé")
    re = commandes.add_parser("reparer", help="accepter un changement de code qui ne change aucune note")
    re.add_argument("--fichiers", nargs="+", required=True)
    re.add_argument("--motif", required=True)
    co = commandes.add_parser("fichiers", help="télécharger le modèle et son programme, puis vérifier leurs empreintes")
    co.add_argument("--modele", required=True)
    co.add_argument("--dossier", type=Path, required=True)
    co.add_argument("--copie-seule", action="store_true", help="n'utiliser que la copie gardée avec le projet")
    return a


def _reconnaissance(a: argparse.Namespace) -> None:
    contact = os.environ.get("SEC_CONTACT", "")
    trouves, alertes = reconnaissance.parcourir(sec.entreprises(LISTE_ESSAI), a.debut, a.fin, contact)
    print(reconnaissance.bilan(trouves, alertes))
    if a.textes:
        print(*reconnaissance.releve(trouves, contact), sep="\n")


def _communique(a: argparse.Namespace, cik: int, ticker: str, contact: str) -> tuple[sec.Communique, str]:
    if a.tirage is None:
        c = sec.dernier_communique(cik, ticker, a.debut, a.fin, contact)
        return c, extraction.texte(sec.recuperer(c.url, contact))
    tire = next(x for x in essais.lire_tirage(a.tirage) if x.communique.cik == cik)
    texte = extraction.texte(sec.recuperer(tire.communique.url, contact))
    if extraction.empreinte(texte) != tire.empreinte:
        raise Alerte("le texte a changé depuis le tirage")
    return tire.communique, texte


def _lire(a: argparse.Namespace) -> None:
    if a.tirage is None and not (a.debut and a.fin):
        raise Alerte("il faut --debut et --fin, ou --tirage")
    contact = os.environ.get("SEC_CONTACT", "")
    tickers = {e.cik: e.ticker for e in sec.entreprises(LISTE_ESSAI)}
    lectures, alertes = [], []
    with modele.Serveur(modele.obtenir(a.modele, CACHE), reglages(), modele.programme(CACHE, a.processeur)) as serveur:
        for cik in a.cik:
            ticker = tickers[cik]
            try:
                c, texte = _communique(a, cik, ticker, contact)
            except Panne:
                raise
            except Alerte as e:
                alertes.append(f"{ticker} : {e}")
                continue
            for ordre in a.ordres if a.ordres is not None else [None]:
                try:
                    lectures.append(lecture.lire_officiel(c, texte, serveur, a.modele) if ordre is None
                                    else lecture.lire(c, texte, serveur, a.modele, ordre))
                    print(f"{ticker} : {lectures[-1].secondes} s", flush=True)
                except Panne:
                    raise
                except Alerte as e:
                    alertes.append(f"{ticker}{'' if ordre is None else f' ordre {ordre + 1}'} : {e}")
    a.sortie.parent.mkdir(parents=True, exist_ok=True)
    a.sortie.write_text("".join(x.en_ligne() + "\n" for x in lectures), encoding="utf-8")
    a.sortie.with_suffix(".alertes.txt").write_text("".join(x + "\n" for x in alertes), encoding="utf-8")
    print(f"{len(lectures)} lecture(s), {len(alertes)} alerte(s)")


def _dossier_du_lot(lot: int) -> Path:
    return RACINE / f"essais/lot-{lot}"


def _tirer(a: argparse.Namespace) -> None:
    lot, remplaces = essais.composer(
        sec.entreprises(LISTE_ESSAI), a.lot, essais.deja_vus(RACINE, a.lot), a.debut, a.fin, os.environ.get("SEC_CONTACT", ""))
    dossier = _dossier_du_lot(a.lot)
    essais.ecrire_tirage(dossier / "tirage.csv", lot)
    (dossier / "remplacements.txt").write_text("".join(x + "\n" for x in remplaces), encoding="utf-8")
    (dossier / "feuille_brice.csv").write_text(essais.feuille(lot), encoding="utf-8")
    print(json.dumps([x.communique.cik for x in lot]))


def _enregistre(fichier: Path) -> bool:
    """Vrai si le fichier est dans un commit et n'a pas changé depuis."""
    def git(*arguments: str) -> str:
        return subprocess.run(["git", "-C", str(fichier.parent), *arguments, "--", fichier.name], capture_output=True, text=True).stdout.strip()
    return git("ls-files") != "" and git("status", "--porcelain") == ""


def _mesurer(a: argparse.Namespace) -> None:
    dossier = _dossier_du_lot(a.lot)
    notes = dossier / "notes_brice.csv"
    if not notes.exists() or not _enregistre(notes):
        raise Alerte("enregistre d'abord les notes de Brice dans un commit : elles doivent être fixées avant toute comparaison")
    brice, tirage, mesures = essais.lire_feuille(notes.read_text(encoding="utf-8")), essais.lire_tirage(dossier / "tirage.csv"), {}
    for f in sorted(dossier.glob("lectures-*.jsonl")):
        lectures = [lecture.Lecture.depuis_ligne(x) for x in f.read_text(encoding="utf-8").splitlines()]
        essais.verifier_lot(tirage, lectures)
        mesures[f.stem.removeprefix("lectures-")] = essais.mesurer(lectures, brice)
    choix = essais.choisir(mesures)
    resultat = {"lot": a.lot, "seuils": essais.SEUILS, "modeles": mesures, "choix": choix}
    (dossier / "mesures.json").write_text(json.dumps(resultat, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    texte = essais.tableau(mesures, choix)
    (dossier / "mesures.md").write_text(texte, encoding="utf-8")
    print(texte)


def _liste(a: argparse.Namespace) -> None:
    with open(a.tailles, encoding="utf-8", newline="") as f:
        tailles = {int(x["cik"]): float(x["cap"]) for x in csv.DictReader(f)}
    contenu = gel.composer_liste(a.constituants.read_text(encoding="utf-8"), tailles)
    (RACINE / "gel/entreprises.csv").write_text(contenu, encoding="utf-8")
    print(f"{len(contenu.splitlines()) - 1} entreprises")


def _verifier(a: argparse.Namespace) -> None:
    if ecarts := gel.verifier(RACINE):
        raise Alerte("le gel n'est pas respecté\n" + "\n".join(ecarts))
    print("Rien de gelé n'a changé." if (RACINE / gel.REGISTRE).exists() else "Le gel n'a pas encore eu lieu.")


def _fichiers(a: argparse.Namespace) -> None:
    for f in (modele.obtenir(a.modele, a.dossier, a.copie_seule), modele.programme(a.dossier, copie_seule=a.copie_seule)):
        print(f.name, "vérifié")


COMMANDES = {
    "reconnaissance": _reconnaissance, "lire": _lire, "tirer": _tirer, "mesurer": _mesurer, "liste": _liste, "verifier": _verifier, "fichiers": _fichiers,
    "geler": lambda a: gel.geler(RACINE, a.modele),
    "reparer": lambda a: gel.reparer(RACINE, a.fichiers, a.motif, os.environ.get("SEC_CONTACT", "")),
}


def principal(arguments: list[str] | None = None) -> int:
    analyseur = _analyseur()
    a = analyseur.parse_args(arguments)
    if a.commande is None:
        analyseur.print_help(sys.stderr)
        return 2
    COMMANDES[a.commande](a)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(principal())
    except Alerte as e:
        sys.exit(f"Alerte : {e}")
