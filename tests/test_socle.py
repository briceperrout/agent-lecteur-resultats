import subprocess
import sys

import pytest

import lecteur


def test_configuration_d_un_modele():
    assert lecteur.modele_config("qwen")["sha256"].startswith("03b74727")
    assert lecteur.modele_config("gemma")["fichier"] == "gemma-4-12b-it-qat-q4_0.gguf"


@pytest.mark.parametrize("nom", ["autre", "reglages"])
def test_modele_inconnu(nom):
    with pytest.raises(lecteur.Alerte, match="modèle inconnu"):
        lecteur.modele_config(nom)


def test_sans_commande_la_liste_est_affichee():
    r = subprocess.run([sys.executable, "-m", "lecteur"], capture_output=True, text=True, cwd=lecteur.RACINE)
    assert r.returncode == 2
    assert "lire" in r.stderr
