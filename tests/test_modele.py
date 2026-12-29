import hashlib
import io
import os
import tarfile
import time
from pathlib import Path

import pytest
import requests

import lecteur
from lecteur import Alerte, Panne, modele, reglages

FAUX = Path(__file__).parent / "faux_llama.py"


@pytest.fixture
def fichier(tmp_path):
    def creer(scenario="normal"):
        f = tmp_path / "modele.gguf"
        f.write_text(scenario)
        return f
    return creer


def vivant(f):
    try:
        os.kill(int(Path(f"{f}.pid").read_text()), 0)
        return True
    except ProcessLookupError:
        return False


def test_question_et_probabilites(fichier):
    f = fichier()
    with modele.Serveur(f, reglages(), FAUX) as s:
        assert s.compter("un deux trois") == 3
        r = s.demander("question", "root ::= x")
        assert vivant(f)
    assert not vivant(f)
    assert r.texte.count('"critere"') == 5 and r.secondes >= 0
    assert [max(p, key=p.get) for p in r.probabilites] == [4, 3, 2, 1, 5]
    assert r.probabilites[0] == pytest.approx({4: 0.5, 3: 0.1})


def test_reponse_coupee(fichier):
    with modele.Serveur(fichier("coupe"), reglages(), FAUX) as s, pytest.raises(Alerte, match="réponse coupée"):
        s.demander("question", "root ::= x")


def test_serveur_qui_meurt(fichier):
    f = fichier("meurt")
    with pytest.raises(Alerte, match="serveur"), modele.Serveur(f, reglages(), FAUX) as s:
        s.demander("question", "root ::= x")
    assert not vivant(f)


def test_serveur_qui_ne_demarre_pas(fichier):
    debut = time.monotonic()
    with pytest.raises(Alerte, match="error loading model"), modele.Serveur(fichier("refuse de démarrer"), reglages(), FAUX):
        pass
    assert time.monotonic() - debut < 20


@pytest.fixture
def source(monkeypatch):
    def installer(contenus):
        demandes = []

        def flux(url):
            demandes.append(url)
            c = contenus.pop(0)
            if isinstance(c, Exception):
                raise c
            yield from (c[i:i + 4] for i in range(0, len(c), 4))
        monkeypatch.setattr(modele, "_flux", flux)
        return demandes
    return installer


def test_telechargement_verifie_puis_garde(tmp_path, source, monkeypatch):
    config = {"depot": "a/b", "revision": "r1", "fichier": "m.gguf", "sha256": hashlib.sha256(b"poids").hexdigest()}
    monkeypatch.setattr(modele, "modele_config", lambda nom: config)
    demandes = source([b"poids"])
    f = modele.obtenir("qwen", tmp_path)
    assert f.read_bytes() == b"poids" and demandes == ["https://huggingface.co/a/b/resolve/r1/m.gguf"]
    assert modele.obtenir("qwen", tmp_path) == f and len(demandes) == 1


def test_empreinte_differente(tmp_path, source, monkeypatch):
    monkeypatch.setattr(modele, "modele_config", lambda nom: {"depot": "a/b", "revision": "r", "fichier": "m.gguf", "sha256": "0" * 64})
    source([b"faux", modele.Absent()])
    with pytest.raises(Alerte, match="empreinte"):
        modele.obtenir("qwen", tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_programme(tmp_path, source, monkeypatch):
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w:gz") as t:
        i = tarfile.TarInfo("llama-b1/llama-server")
        i.size, i.mode = 2, 0o755
        t.addfile(i, io.BytesIO(b"ok"))
    monkeypatch.setattr(modele, "llama_config", lambda: {"version": "b1", "adresse": "https://x/l.tar.gz", "processeur": "auto", "sha256": hashlib.sha256(b.getvalue()).hexdigest()})
    source([b.getvalue()])
    p = modele.programme(tmp_path)
    assert p.name == "llama-server" and os.access(p, os.X_OK)


def test_une_seule_famille_de_processeur(tmp_path, source, monkeypatch):
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w:gz") as t:
        for n in ("llama-server", "libggml-cpu-haswell.so", "libggml-cpu-zen4.so", "libggml-base.so"):
            t.addfile(tarfile.TarInfo(f"llama-b1/{n}"), io.BytesIO())
    monkeypatch.setattr(modele, "llama_config", lambda: {"version": "b1", "adresse": "x", "processeur": "auto", "sha256": hashlib.sha256(b.getvalue()).hexdigest()})
    source([b.getvalue()])
    assert (modele.programme(tmp_path).parent / "libggml-cpu-zen4.so").exists()
    dossier = modele.programme(tmp_path, "haswell").parent
    assert sorted(f.name for f in dossier.iterdir()) == ["libggml-base.so", "libggml-cpu-haswell.so", "llama-server"]
    with pytest.raises(Alerte, match="processeur"):
        modele.programme(tmp_path, "inconnu")


def test_copie_de_secours_en_morceaux(tmp_path, source, monkeypatch):
    config = {"depot": "a/b", "revision": "r", "fichier": "m.gguf", "sha256": hashlib.sha256(b"poids").hexdigest()}
    monkeypatch.setattr(modele, "modele_config", lambda nom: config)
    demandes = source([requests.ConnectionError(), b"poi", b"ds", modele.Absent()])
    assert modele.obtenir("qwen", tmp_path).read_bytes() == b"poids"
    assert [d.rsplit("/", 1)[1] for d in demandes] == ["m.gguf", "m.gguf.00", "m.gguf.01", "m.gguf.02"]


def test_empreinte_fausse_a_l_origine_puis_bonne_copie(tmp_path, source, monkeypatch):
    monkeypatch.setattr(modele, "modele_config", lambda nom: {"depot": "a/b", "revision": "r", "fichier": "m.gguf", "sha256": hashlib.sha256(b"poids").hexdigest()})
    source([b"autre", b"poids", modele.Absent()])
    assert modele.obtenir("qwen", tmp_path).read_bytes() == b"poids"


def test_aucune_source(tmp_path, source, monkeypatch):
    monkeypatch.setattr(modele, "modele_config", lambda nom: {"depot": "a/b", "revision": "r", "fichier": "m.gguf", "sha256": "0" * 64})
    source([requests.ConnectionError("x"), modele.Absent()])
    with pytest.raises(Panne, match="m.gguf"):
        modele.obtenir("qwen", tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_copie_seule(tmp_path, source, monkeypatch):
    monkeypatch.setattr(modele, "modele_config", lambda nom: {"depot": "a/b", "revision": "r", "fichier": "m.gguf", "sha256": hashlib.sha256(b"poids").hexdigest()})
    demandes = source([b"poids", modele.Absent()])
    modele.obtenir("qwen", tmp_path, copie_seule=True)
    assert "releases/download/gel/m.gguf.00" in demandes[0]


REFLEXION = {"arguments": {"reasoning_effort": "low"}, "debut": "<pense>", "arret": "<fin>", "suite": "<final>", "limite": 50}


@pytest.mark.parametrize("scenario", ["normal", "pense trop"])
def test_reflexion_avant_la_reponse(fichier, scenario):
    """Le brouillon suit son format, puis il est fermé, même s'il est trop long. La réponse garde son format imposé.

    La date du jour que certains modèles reçoivent est figée : sinon, la même question changerait chaque jour.
    """
    with modele.Serveur(fichier(scenario), reglages(), FAUX, REFLEXION) as s:
        r = s.demander("question", "root ::= x", "root ::= brouillon")
    assert r.pensee == "je pense" and len(r.probabilites) == 5


def test_sans_reflexion(fichier):
    with modele.Serveur(fichier(), reglages(), FAUX) as s:
        assert s.demander("question", "root ::= x").pensee == ""


@pytest.mark.parametrize("nom", ["gemma", "gptoss"])
def test_reflexion_des_candidats(nom):
    assert set(lecteur.modele_config(nom)["reflexion"]) == {"arguments", "debut", "arret", "suite", "limite"}


def test_question_courte_sans_brouillon(fichier):
    with modele.Serveur(fichier(), reglages(), FAUX) as s:
        texte, secondes = s.choisir("question", "root ::= relecture")
    assert texte == "relue" and secondes >= 0


def test_question_courte_coupee(fichier):
    with modele.Serveur(fichier("coupe"), reglages(), FAUX) as s, pytest.raises(Alerte, match="relecture coupée"):
        s.choisir("question", "root ::= relecture")
