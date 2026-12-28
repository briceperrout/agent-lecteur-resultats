import subprocess
from datetime import date

import pytest
import yaml

from lecteur import RACINE, Alerte
from lecteur import __main__ as commandes
from lecteur.decision import alerte_grave
from tests.saison import projet

FICHIER = RACINE / ".github/workflows/nuit.yml"


@pytest.fixture(scope="module")
def nuit():
    return yaml.safe_load(FICHIER.read_text())


def test_horaires_et_file_d_attente(nuit):
    declencheurs = nuit[True]  # « on » se lit comme un booléen
    assert [x["cron"] for x in declencheurs["schedule"]] == ["17 5 * * *", "17 11 * * *", "47 15 * * *"]
    assert "workflow_dispatch" in declencheurs and nuit["concurrency"] == {"group": "nuit", "cancel-in-progress": False}


def test_place_laissee_au_juge_et_duree(nuit):
    lire = nuit["jobs"]["lire"]
    assert lire["strategy"]["max-parallel"] == 16 and lire["strategy"]["fail-fast"] is False and lire["timeout-minutes"] == 350
    lecture = next(e for e in lire["steps"] if "lecteur lire" in e.get("run", ""))
    assert lecture["timeout-minutes"] == "${{ fromJSON(needs.chercher.outputs.minutes) }}"  # raccourci le jour d'une décision
    assert any(e.get("if") == "always()" and "upload-artifact" in e.get("uses", "") for e in lire["steps"])


def test_un_passage_qui_a_attendu_voit_les_dernieres_archives(nuit):
    for nom in ("chercher", "lire", "enregistrer"):
        assert nuit["jobs"][nom]["steps"][0]["with"]["ref"] == "${{ github.ref_name }}"


def test_droits_au_plus_juste(nuit):
    assert nuit["permissions"] == {"contents": "read"}
    assert {n: j["permissions"] for n, j in nuit["jobs"].items() if "permissions" in j} == {"enregistrer": {"contents": "write"}, "prevenir": {"issues": "write"}}


def test_le_contact_passe_seulement_par_l_environnement(nuit):
    for job in nuit["jobs"].values():
        for etape in job["steps"]:
            assert "SEC_CONTACT" not in etape.get("run", "")
            if any(f"lecteur {x}" in etape.get("run", "") for x in ("passage", "lire", "enregistrer", "decider")):
                assert etape["env"]["SEC_CONTACT"] == "${{ secrets.SEC_CONTACT }}"


def test_une_machine_en_panne_n_empeche_pas_d_enregistrer(nuit):
    e = nuit["jobs"]["enregistrer"]
    assert set(e["needs"]) == {"chercher", "lire"} and "always()" in e["if"] and "needs.chercher.outputs.utile == 'true'" in e["if"]
    assert "always()" in nuit["jobs"]["prevenir"]["if"]


@pytest.mark.parametrize("etat, execution, attendu", [
    ("positions", "2027-05-28", None),
    ("positions", "2027-06-01", "publiée en retard"),
    ("sp500", "2027-05-28", "S&P 500"),
    ("conservees", "2027-05-28", "conservées"),
    ("manquee", None, "manquée"),
])
def test_alerte_grave(etat, execution, attendu):
    a = alerte_grave({"decision": "2027-05-28", "execution": execution, "etat": etat, "notees": 299, "renommees": {}, "non_verifiees": []})
    assert a is None if attendu is None else attendu in a and "2027-05-28" in a


def git(racine, *a):
    subprocess.run(["git", "-C", str(racine), "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True)


def test_ajout_seul(tmp_path, monkeypatch):
    c = projet(tmp_path)
    monkeypatch.setattr(commandes, "RACINE", tmp_path)
    monkeypatch.setattr(commandes.gel, "verifier", lambda r: [])
    f = c.dossier / "saisons/2027-05-28/lectures.jsonl"
    f.parent.mkdir(parents=True)
    f.write_text("é\n")
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "x")
    f.write_text("é\nb\n")
    (c.dossier / "journal.jsonl").write_text("nouveau\n")
    assert commandes.principal(["ajout-seul"]) == 0
    f.write_text("è\nb\n")
    with pytest.raises(Alerte, match="lectures.jsonl"):
        commandes.principal(["ajout-seul"])
    f.unlink()
    with pytest.raises(Alerte, match="lectures.jsonl"):
        commandes.principal(["ajout-seul"])


def test_decider_transmet_l_alerte(tmp_path, monkeypatch):
    projet(tmp_path)
    monkeypatch.setattr(commandes, "RACINE", tmp_path)
    monkeypatch.setattr(commandes.gel, "verifier", lambda r: [])
    monkeypatch.setattr(commandes.decision, "decider", lambda *a: {"decision": "2027-05-28", "execution": None, "etat": "manquee", "notees": 0, "renommees": {}, "non_verifiees": []})
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "o"))
    commandes.principal(["decider"])
    assert (tmp_path / "o").read_text().startswith("alerte_decision=Décision du 2027-05-28 : manquée") and (tmp_path / "o").read_text().count("\n") == 1
