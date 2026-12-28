"""Les tests portent sur le code, pas sur l'état du dépôt : ils gardent tous les modèles d'essai, même une fois les règles gelées."""
import shutil

import pytest

import lecteur


@pytest.fixture(autouse=True, scope="session")
def modeles_d_essai(tmp_path_factory):
    d = tmp_path_factory.mktemp("sans-gel")
    shutil.copy(lecteur.RACINE / "modeles.yaml", d)
    vraie, lecteur.RACINE = lecteur.RACINE, d
    yield
    lecteur.RACINE = vraie
