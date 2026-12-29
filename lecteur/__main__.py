"""Commandes : python -m lecteur <commande>."""

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path

from lecteur import RACINE, Alerte, Panne, decision, essais, extraction, gel, lecture, machine, modele, modele_config, passage, reconnaissance, registre, reglages, relecture, sec
from lecteur.cadre import Cadre, cadre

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
    li.add_argument("--travail", type=Path, help="lire la part d'une machine pour le passage en cours")
    li.add_argument("--machine", type=int, help="avec --travail : numéro de la part à lire")
    li.add_argument("--modele")
    li.add_argument("--cik", type=int, nargs="+")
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
    tr = commandes.add_parser("tirer-reglage", help="reprendre les communiqués déjà vus et déjà notés, pour une mise au point")
    _periode(tr)
    tr.add_argument("--neuves", type=int, nargs=2, metavar=("DEBUT", "FIN"), help="ajouter des communiqués jamais lus, pris à ces rangs de la répétition")
    rl = commandes.add_parser("relire", help="poser seulement la seconde question, sur des lectures déjà faites (mise au point)")
    rl.add_argument("--lectures", type=Path, nargs="+", required=True, help="pour une entreprise lue plusieurs fois, la dernière compte")
    rl.add_argument("--part", type=int, nargs=2, metavar=("NUMERO", "TOTAL"), default=(0, 1))
    rl.add_argument("--modele", required=True)
    rl.add_argument("--sortie", type=Path, required=True)
    commandes.add_parser("tirer-repetition", help="tirer au sort les entreprises de la répétition générale")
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
    re.add_argument("--relectures", type=Path, help="vraies lectures refaites, si le code qui parle au modèle a changé")
    co = commandes.add_parser("fichiers", help="télécharger le modèle et son programme, puis vérifier leurs empreintes")
    co.add_argument("--modele", required=True)
    co.add_argument("--dossier", type=Path, required=True)
    co.add_argument("--copie-seule", action="store_true", help="n'utiliser que la copie gardée avec le projet")
    pa = commandes.add_parser("passage", help="chercher les communiqués à lire et les répartir entre les machines")
    pa.add_argument("--sortie", type=Path, required=True)
    en = commandes.add_parser("enregistrer", help="contrôler puis archiver les résultats des machines")
    en.add_argument("--travail", type=Path, required=True)
    commandes.add_parser("ajout-seul", help="vérifier qu'aucune ligne publiée n'a changé depuis le dernier commit")
    commandes.add_parser("decider", help="publier les positions, si une décision est attendue")
    en.add_argument("--sorties", type=Path, required=True, help="dossier des fichiers écrits par les machines")
    return a


def _maintenant() -> datetime:
    return datetime.now(sec.NEW_YORK)


def _cadre() -> Cadre:
    """Cadre du passage. Une fois les règles gelées, tout refuse de tourner si l'une d'elles a changé."""
    if ecarts := gel.verifier(RACINE):
        raise Alerte("le gel n'est pas respecté\n" + "\n".join(ecarts))
    if (c := cadre(RACINE)) is None:
        raise Alerte("ni gel ni répétition : il n'y a rien à faire tourner")
    return c


def _passage(a: argparse.Namespace) -> None:
    t = passage.chercher(_cadre(), _maintenant(), os.environ.get("SEC_CONTACT", ""))
    a.sortie.write_text(t.en_json(), encoding="utf-8")
    if sortie := os.environ.get("GITHUB_OUTPUT"):
        with open(sortie, "a", encoding="utf-8") as f:
            f.write(f"utile={json.dumps(t.utile)}\nmachines={json.dumps(list(range(len(t.lots))))}\nminutes={t.minutes}\nsecondes={t.secondes}\n")
    print(f"{t.trouves} nouveau(x) communiqué(s) pour {len(t.lots)} machine(s), {t.restants} en attente, {len(t.refus)} refus", *t.alertes, sep="\n")


def _transmettre(nom: str, alerte: str | None) -> None:
    """Le dernier essai l'emporte : une alerte absente efface celle d'un essai précédent."""
    if sortie := os.environ.get("GITHUB_OUTPUT"):
        with open(sortie, "a", encoding="utf-8") as f:
            f.write(f"{nom}={(alerte or '').replace(chr(10), ' ')}\n")


def _enregistrer(a: argparse.Namespace) -> None:
    t = passage.Travail.depuis_json(a.travail.read_text(encoding="utf-8"))
    j = passage.enregistrer(_cadre(), t, list(a.sorties.glob("*.jsonl")), _maintenant(), os.environ.get("SEC_CONTACT", ""), os.environ.get("GITHUB_SHA", ""))
    print(f"{j['lus']} lu(s), {j['refuses']} refus, {j['restants']} en attente")
    _transmettre("alerte_passage", passage.alerte_grave(j))


def _decider(a: argparse.Namespace) -> None:
    d = decision.decider(_cadre(), _maintenant(), os.environ.get("SEC_CONTACT", ""))
    print("aucune décision à publier" if d is None else json.dumps(d, ensure_ascii=False))
    _transmettre("alerte_decision", decision.alerte_grave(d) if d else None)


def _ajout_seul(a: argparse.Namespace) -> None:
    c = _cadre()
    registre.verifier_ajout_seul(RACINE, c.dossier)
    registre.verifier_decisions(c)
    print("rien de publié n'a changé")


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


def _exiger_le_gel(a: argparse.Namespace) -> None:
    """Une lecture officielle refuse de tourner si quelque chose de gelé a changé."""
    if ecarts := gel.verifier(RACINE):
        raise Alerte("le gel n'est pas respecté\n" + "\n".join(ecarts))
    if a.processeur and (RACINE / gel.REGISTRE).exists():
        raise Alerte("le gel n'est pas respecté : --processeur est réservé aux essais")


def _horloge() -> float:
    return time.monotonic()


def _lire_travail(a: argparse.Namespace) -> None:
    depart, contact, c = _horloge(), os.environ.get("SEC_CONTACT", ""), _cadre()
    t = passage.Travail.depuis_json(a.travail.read_text(encoding="utf-8"))
    chemin, programme = modele.obtenir(c.modele, CACHE), modele.programme(CACHE)
    machine.lire_sa_part(
        t.lots[a.machine], t.recherche.date(), a.sortie, contact, c.modele, modele.conditions(c.modele),
        lambda: modele.Serveur(chemin, reglages(), programme, modele_config(c.modele).get("reflexion")),
        lambda: _horloge() - depart <= t.secondes)


def _lire(a: argparse.Namespace) -> None:
    if a.travail:
        return _lire_travail(a)
    if not (a.modele and a.cik):
        raise Alerte("il faut --modele et --cik, ou --travail")
    if a.tirage is None and not (a.debut and a.fin):
        raise Alerte("il faut --debut et --fin, ou --tirage")
    if a.ordres is None:
        _exiger_le_gel(a)
    contact = os.environ.get("SEC_CONTACT", "")
    tickers = {e.cik: e.ticker for e in sec.entreprises(LISTE_ESSAI)}
    conditions = modele.conditions(a.modele, a.processeur)
    a.sortie.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    # Chaque ligne est écrite aussitôt : une panne ne fait pas perdre les lectures déjà faites.
    with (
        open(a.sortie, "w", encoding="utf-8", buffering=1) as sortie,
        open(a.sortie.with_suffix(".alertes.txt"), "w", encoding="utf-8", buffering=1) as alertes,
        modele.Serveur(modele.obtenir(a.modele, CACHE), reglages(), modele.programme(CACHE, a.processeur),
                       modele_config(a.modele).get("reflexion")) as serveur,
    ):
        for cik in a.cik:
            ticker = tickers[cik]
            try:
                c, texte = _communique(a, cik, ticker, contact)
            except Panne:
                raise
            except Alerte as e:
                alertes.write(f"{ticker} : {e}\n")
                continue
            for ordre in a.ordres if a.ordres is not None else [None]:
                try:
                    if ordre is None:
                        x = lecture.lire_officiel(c, texte, serveur, a.modele, conditions)
                    else:
                        x = lecture.lire(c, texte, serveur, a.modele, ordre, conditions)
                except Panne:
                    raise
                except Alerte as e:
                    alertes.write(f"{ticker}{'' if ordre is None else f' ordre {ordre + 1}'} : {e}\n")
                    continue
                sortie.write(x.en_ligne() + "\n")
                n += 1
                print(f"{ticker} : {x.secondes} s", flush=True)
    print(f"{n} lecture(s)")


def _relire(a: argparse.Namespace) -> None:
    lectures = {x.communique.cik: x for f in a.lectures for x in map(lecture.Lecture.depuis_ligne, f.read_text(encoding="utf-8").splitlines())}
    numero, total = a.part
    a.sortie.parent.mkdir(parents=True, exist_ok=True)
    with (
        open(a.sortie, "w", encoding="utf-8", buffering=1) as sortie,
        modele.Serveur(modele.obtenir(a.modele, CACHE), reglages(), modele.programme(CACHE), modele_config(a.modele).get("reflexion")) as serveur,
    ):
        for x in list(lectures.values())[numero::total]:
            texte = extraction.texte(sec.recuperer(x.communique.url, os.environ.get("SEC_CONTACT", "")))
            if extraction.empreinte(texte) != x.empreinte:
                raise Alerte(f"{x.communique.ticker} : le texte a changé depuis la lecture")
            d = essais.relire_lecture(x, texte, serveur)
            sortie.write(json.dumps(d, ensure_ascii=False) + "\n")
            print(f"{x.communique.ticker} : {d['secondes']} s", flush=True)


def _dossier_du_lot(lot: int) -> Path:
    return RACINE / f"essais/lot-{lot}"


def _tirer(a: argparse.Namespace) -> None:
    lot, remplaces = essais.composer(
        sec.entreprises(LISTE_ESSAI), a.lot, essais.deja_vus(RACINE, a.lot), a.debut, a.fin, os.environ.get("SEC_CONTACT", ""))
    dossier = _dossier_du_lot(a.lot)
    essais.ecrire_tirage(dossier / "tirage.csv", lot)
    gel.ecrire_etat(RACINE, dossier, a.debut, a.fin)
    (dossier / "remplacements.txt").write_text("".join(x + "\n" for x in remplaces), encoding="utf-8")
    (dossier / "feuille_brice.csv").write_text(essais.feuille(lot), encoding="utf-8")
    print(json.dumps([x.communique.cik for x in lot]))


def _tirer_reglage(a: argparse.Namespace) -> None:
    contact = os.environ.get("SEC_CONTACT", "")
    lot = essais.composer_reglage(RACINE, a.debut, a.fin, contact)
    if a.neuves:
        lot += essais.composer_neuves(RACINE, *a.neuves, a.debut, a.fin, contact)
    essais.ecrire_tirage(RACINE / "essais/reglage/tirage.csv", lot)
    print(json.dumps([x.communique.cik for x in lot]))


def _tirer_repetition(a: argparse.Namespace) -> None:
    fichier = RACINE / "repetition/entreprises.csv"
    if fichier.exists():
        raise Alerte("la répétition est déjà tirée")
    tirees = essais.tirer_repetition(sec.entreprises(LISTE_ESSAI), essais.deja_vus(RACINE))
    fichier.parent.mkdir(exist_ok=True)
    with open(fichier, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["cik", "ticker", "nom", "rang_taille"])
        w.writerows([e.cik, e.ticker, e.nom, rang] for rang, e in enumerate(tirees, 1))
    print(f"{len(tirees)} entreprises tirées")


def _enregistre(fichier: Path) -> bool:
    """Vrai si le fichier est dans un commit et n'a pas changé depuis."""
    def git(*arguments: str) -> str:
        return subprocess.run(["git", "-C", str(fichier.parent), *arguments, "--", fichier.name], capture_output=True, text=True).stdout.strip()
    return git("ls-files") != "" and git("status", "--porcelain") == ""


def _mesurer(a: argparse.Namespace) -> None:
    dossier = _dossier_du_lot(a.lot)
    if not _enregistre(essais.feuille_notee(dossier)):
        raise Alerte("enregistre d'abord les notes du correcteur dans un commit : elles doivent être fixées avant toute comparaison")
    resultat = essais.mesurer_lot(dossier)
    (dossier / "mesures.json").write_text(json.dumps(resultat, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    texte = essais.tableau(resultat)
    (dossier / "mesures.md").write_text(texte, encoding="utf-8")
    print(texte)


def _liste(a: argparse.Namespace) -> None:
    contenu, sans_taille = gel.composer_liste(a.constituants.read_text(encoding="utf-8"), gel.lire_tailles(a.tailles.read_text(encoding="utf-8")))
    (RACINE / "gel/entreprises.csv").write_text(contenu, encoding="utf-8")
    print(f"{len(contenu.splitlines()) - 1} entreprises, dont {len(sans_taille)} sans valeur en bourse connue : {', '.join(sans_taille)}")


def _verifier(a: argparse.Namespace) -> None:
    if ecarts := gel.verifier(RACINE):
        raise Alerte("le gel n'est pas respecté\n" + "\n".join(ecarts))
    print("Rien de gelé n'a changé." if (RACINE / gel.REGISTRE).exists() else "Le gel n'a pas encore eu lieu.")


def _fichiers(a: argparse.Namespace) -> None:
    for f in (modele.obtenir(a.modele, a.dossier, a.copie_seule), modele.programme(a.dossier, copie_seule=a.copie_seule)):
        print(f.name, "vérifié")


COMMANDES = {
    "reconnaissance": _reconnaissance, "lire": _lire, "tirer": _tirer, "tirer-reglage": _tirer_reglage, "tirer-repetition": _tirer_repetition, "relire": _relire, "mesurer": _mesurer, "liste": _liste, "verifier": _verifier, "fichiers": _fichiers,
    "passage": _passage, "enregistrer": _enregistrer, "decider": _decider, "ajout-seul": _ajout_seul,
    "geler": lambda a: gel.geler(RACINE, a.modele),
    "reparer": lambda a: gel.reparer(RACINE, a.fichiers, a.motif, os.environ.get("SEC_CONTACT", ""), a.relectures),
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
