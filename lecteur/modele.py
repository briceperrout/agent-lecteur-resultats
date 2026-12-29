"""Le modèle figé : fichiers vérifiés par leur empreinte, serveur local, question et probabilité de chaque note."""

import hashlib
import json
import math
import os
import re
import socket
import subprocess
import tarfile
import tempfile
import time
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import count
from pathlib import Path

import requests
import yaml

from lecteur import RACINE, Alerte, Panne, modele_config, reglages

COPIE = "https://github.com/briceperrout/agent-lecteur-resultats/releases/download/gel"
DEMARRAGE = 600  # secondes laissées au modèle pour se charger
ATTENTE = 3 * 3600  # secondes au plus pour une réponse
DATE_DU_JOUR = re.compile(r"(Current date: )\d{4}-\d\d-\d\d")
DATE_FIGEE = r"\g<1>2027-01-01"  # certains modèles reçoivent la date : figée, la même question donne la même réponse
NOTES = {str(n): n for n in range(1, 6)}


@dataclass(frozen=True)
class Reponse:
    texte: str
    probabilites: list[dict[int, float]]  # une par note, dans l'ordre d'apparition
    secondes: float
    pensee: str = ""  # réflexion écrite avant la réponse, si le modèle en fait une


def llama_config() -> dict:
    return yaml.safe_load((RACINE / "llama.yaml").read_text(encoding="utf-8"))


class Absent(requests.RequestException):
    """Le fichier demandé n'existe pas à cette adresse."""


def conditions(nom: str, processeur: str | None = None) -> str:
    """Empreinte de tout ce qui règle le calcul : modèle, réglages, programme, famille de processeur."""
    c = llama_config()
    tout = {"modele": modele_config(nom), "reglages": reglages(), "programme": c | {"processeur": processeur or c["processeur"]}}
    return hashlib.sha256(json.dumps(tout, sort_keys=True).encode()).hexdigest()


def _flux(url: str) -> Iterator[bytes]:
    with requests.get(url, stream=True, timeout=120) as r:
        if r.status_code == 404:
            raise Absent
        r.raise_for_status()
        yield from r.iter_content(1 << 20)


def _flux_copie(nom: str) -> Iterator[bytes]:
    """Copie gardée avec le projet, coupée en morceaux nom.00, nom.01, etc."""
    for i in count():
        try:
            yield from _flux(f"{COPIE}/{nom}.{i:02d}")
        except Absent:
            if i == 0:
                raise
            return


def empreinte(chemin: Path) -> str:
    with open(chemin, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _telecharger(url: str, cible: Path, sha256: str, copie_seule: bool = False) -> Path:
    """L'origine d'abord, puis la copie du projet. Seul un fichier à la bonne empreinte est gardé."""
    if cible.exists() and empreinte(cible) == sha256:
        return cible
    cible.parent.mkdir(parents=True, exist_ok=True)
    partiel = cible.with_name(cible.name + ".partiel")
    sources = [] if copie_seule else [("origine", lambda: _flux(url))]
    motifs = []
    for nom, flux in [*sources, ("copie", lambda: _flux_copie(cible.name))]:
        try:
            with open(partiel, "wb") as f:
                for morceau in flux():
                    f.write(morceau)
            if (obtenue := empreinte(partiel)) == sha256:
                partiel.replace(cible)
                return cible
            motifs.append(f"{nom} : empreinte inattendue {obtenue[:12]}")
        except requests.RequestException as e:
            motifs.append(f"{nom} : {type(e).__name__}")
        finally:
            partiel.unlink(missing_ok=True)
    raise Panne(f"téléchargement impossible de {cible.name} ({' ; '.join(motifs)})")


def obtenir(nom: str, dossier: Path, copie_seule: bool = False) -> Path:
    c = modele_config(nom)
    url = f"https://huggingface.co/{c['depot']}/resolve/{c['revision']}/{c['fichier']}"
    return _telecharger(url, dossier / c["fichier"], c["sha256"], copie_seule)


def programme(dossier: Path, processeur: str | None = None, copie_seule: bool = False) -> Path:
    """Chemin de llama-server, dans la version fixée par llama.yaml.

    `auto` laisse chaque machine prendre ses instructions les plus rapides. Un nom, comme `haswell`, impose les mêmes partout.
    """
    c = llama_config()
    processeur = processeur or c["processeur"]
    archive = _telecharger(c["adresse"], dossier / f"llama-{c['version']}.tar.gz", c["sha256"], copie_seule)
    with tarfile.open(archive) as t:
        t.extractall(dossier, filter="data")
    racine = dossier / f"llama-{c['version']}"
    if processeur != "auto":
        garde = racine / f"libggml-cpu-{processeur}.so"
        if not garde.exists():
            raise Alerte(f"processeur inconnu : {processeur}")
        for f in racine.glob("libggml-cpu-*.so"):
            if f != garde:
                f.unlink()
    return racine / "llama-server"


def probabilites_des_notes(jetons: list[dict]) -> list[dict[int, float]]:
    """La note est le jeton d'un seul chiffre qui suit la clé "note", hors des citations où les guillemets sont échappés."""
    trouvees, ecrit = [], ""
    for j in jetons:
        if ecrit.endswith('","note":'):
            if j["token"] not in NOTES:
                raise Alerte(f"note illisible : {j['token']!r}")
            trouvees.append({NOTES[x["token"]]: math.exp(x["logprob"]) for x in j["top_logprobs"] if x["token"] in NOTES})
        ecrit += j["token"]
    return trouvees


def probabilites_apres(jetons: list[dict], marque: str) -> list[dict[int, float]]:
    """Notes écrites juste après `marque`. Selon le modèle, l'espace qui précède le chiffre est un jeton à part ou non."""
    trouvees, ecrit = [], ""
    for j in jetons:
        if j["token"].strip() in NOTES and (ecrit + j["token"]).endswith(marque + j["token"].strip()):
            p = {}
            for x in j["top_logprobs"]:
                if x["token"].strip() in NOTES:
                    n = NOTES[x["token"].strip()]
                    p[n] = p.get(n, 0.0) + math.exp(x["logprob"])
            trouvees.append(p)
        ecrit += j["token"]
    return trouvees


class Serveur:
    """À utiliser avec `with` : le processus est toujours arrêté à la sortie."""

    def __init__(self, chemin: Path, reglages: dict, executable: Path, reflexion: dict | None = None):
        self.reglages, self.reflexion = reglages, reflexion
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self._adresse = f"http://127.0.0.1:{port}"
        self._commande = [str(executable), "-m", str(chemin), "-c", str(reglages["contexte"]), "-t", str(reglages["fils"]), "-np", "1",
                          "-cram", "0", "--host", "127.0.0.1", "--port", str(port), "--offline"]

    def __enter__(self) -> "Serveur":
        self._journal = tempfile.TemporaryFile()
        self._processus = subprocess.Popen(self._commande, stdout=self._journal, stderr=subprocess.STDOUT, env=_environnement())
        try:
            self._attendre()
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_) -> None:
        self._processus.terminate()
        try:
            self._processus.wait(30)
        except subprocess.TimeoutExpired:
            self._processus.kill()
            self._processus.wait()
        self._journal.close()

    def _attendre(self) -> None:
        limite = time.monotonic() + DEMARRAGE
        while time.monotonic() < limite:
            if self._processus.poll() is not None:
                raise Panne(f"le serveur du modèle ne démarre pas : {self._fin_du_journal()}")
            try:
                if requests.get(f"{self._adresse}/health", timeout=5).status_code == 200:
                    return
            except requests.RequestException:
                pass
            time.sleep(0.2)
        raise Panne("le serveur du modèle ne répond pas après son démarrage")

    def _fin_du_journal(self) -> str:
        self._journal.seek(0)
        return self._journal.read()[-300:].decode("utf-8", "replace").strip()

    def _poster(self, chemin: str, corps: dict) -> dict:
        try:
            r = requests.post(self._adresse + chemin, json=corps, timeout=ATTENTE)
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as e:
            raise Panne(f"le serveur du modèle s'est arrêté ou refuse la question ({type(e).__name__})") from None

    def compter(self, texte: str) -> int:
        return len(self._poster("/tokenize", {"content": texte})["tokens"])

    def choisir(self, consigne: str, grammaire: str, marque: str) -> Reponse:
        """Question courte, sans brouillon, à la suite d'une lecture."""
        debut, r = time.monotonic(), self.reglages
        message = {"messages": [{"role": "user", "content": consigne}], "chat_template_kwargs": {"enable_thinking": False}}
        texte = DATE_DU_JOUR.sub(DATE_FIGEE, self._poster("/apply-template", message)["prompt"])
        rendu = self._poster("/completion", {
            "prompt": texte, "grammar": grammaire, "n_probs": 20, "n_predict": r["limite_reponse"], "cache_prompt": False,
            "temperature": r["temperature"], "seed": r["seed"]})
        if rendu["stop_type"] != "eos" or rendu["truncated"]:
            raise Alerte("relecture coupée avant la fin")
        return Reponse(rendu["content"], probabilites_apres(rendu["completion_probabilities"], marque), round(time.monotonic() - debut, 1))

    def demander(self, consigne: str, grammaire: str, brouillon: str = "") -> Reponse:
        debut, r = time.monotonic(), self.reglages
        message = {"messages": [{"role": "user", "content": consigne}], "chat_template_kwargs": self.reflexion["arguments"] if self.reflexion else {"enable_thinking": False}}
        texte = DATE_DU_JOUR.sub(DATE_FIGEE, self._poster("/apply-template", message)["prompt"])
        commun, pensee = {"temperature": r["temperature"], "seed": r["seed"]}, ""
        if x := self.reflexion:
            # Brouillon au format imposé, puis fermé d'office. La suite repart du même calcul au lieu de relire tout le communiqué.
            texte += x["debut"]
            pensee = self._poster("/completion", commun | {
                "prompt": texte, "grammar": brouillon, "stop": [x["arret"]], "n_predict": x["limite"], "cache_prompt": False})["content"]
            texte += pensee + x["arret"] + x["suite"]
        rendu = self._poster("/completion", commun | {
            "prompt": texte, "grammar": grammaire, "n_probs": 20, "n_predict": r["limite_reponse"], "cache_prompt": self.reflexion is not None})
        if rendu["stop_type"] != "eos" or rendu["truncated"]:
            raise Alerte("réponse coupée avant la fin")
        return Reponse(rendu["content"], probabilites_des_notes(rendu["completion_probabilities"]), round(time.monotonic() - debut, 1), pensee)


def _environnement() -> dict[str, str]:
    """Le serveur n'a besoin d'aucun secret."""
    return {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "TMPDIR", "LD_LIBRARY_PATH")}
