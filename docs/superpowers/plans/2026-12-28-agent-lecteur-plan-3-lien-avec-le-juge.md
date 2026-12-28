# Agent lecteur de résultats, plan 3 : le lien avec le juge

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Statut : validé par Brice le 28 décembre 2026, avec ses six points. Construction en février 2027, sur une branche à part du juge.**

**Goal:** chaque mois, le mail du juge contient une fiche sur l'agent : sa courbe, ses trois témoins et ses deux verdicts. Les 14 stratégies ne changent pas d'un centime.

**Architecture:** un nouveau dossier `juge/agent/`, à part du reste. Il copie les fichiers publics de l'agent, refait tous les calculs avec les cours que le juge archive déjà chaque mois, puis ajoute une fiche au rapport. Une erreur dans cette partie devient une alerte, jamais un arrêt. Une petite veille quotidienne vérifie que l'agent tourne toujours.

**Tech Stack:** celui du juge, sans nouvelle dépendance ni nouvelle source de données.

**Spec:** `docs/superpowers/specs/2026-12-26-agent-lecteur-resultats-design.md` (dépôt de l'agent), parties 7, 9, 10, 11 et 13.

## Ce que Brice a validé avec ce plan

| N° | Proposition | Pourquoi |
|---|---|---|
| 1 | **Mêmes cours pour tous.** L'agent, les 1 000 tirages et le portefeuille sans LLM utilisent les croissances mensuelles déjà archivées par le juge | Comparaison juste, aucun appel de plus à Alpha Vantage |
| 2 | **Premier achat sans frais** pour l'agent et les trois témoins. Ensuite, 0,10 % de chaque montant échangé | C'est ce que fait déjà le juge pour ses stratégies d'actions |
| 3 | **Entreprise rachetée ou sans cours :** elle suit le S&P 500 jusqu'à la décision suivante | Règle actuelle du juge |
| 4 | **Saison sans décision valable :** elle compte dans les 12, jamais comme positive, et n'entre pas dans les moyennes | La spec disait seulement qu'elle n'est « pas réussie » |
| 5 | **Veille quotidienne :** un mail si le journal de l'agent a plus de 2 jours, ou si une décision manque. Un seul mail par problème | Si GitHub ne lance plus l'agent, l'agent ne peut pas prévenir lui-même |
| 6 | **Essai avec la répétition** en avril, sur les positions fictives du 26 février | Voir la vraie fiche avant que ça compte |

La grille, les seuils, les témoins et les deux verdicts ne changent pas.

## Global Constraints

- `strategies/`, `gel/`, `reference/`, `inputs/`, `journal/` et les calculs des 14 stratégies ne sont pas modifiés.
- Travail sur la branche `agent-lecteur` du juge. Fusion dans `main` seulement avec l'accord de Brice, avant le 28 mai 2027.
- La lecture va dans un seul sens. L'agent n'a aucun accès au juge. Aucun secret du juge ne sert à lire le dépôt public.
- Aucun nouvel appel à Alpha Vantage.
- Ce qui vient de l'agent est une donnée : symboles et textes sont échappés avant d'entrer dans la page.
- Mention obligatoire : « Portefeuille fictif, pas un conseil d'investissement. »
- Tirages : 1 000, 900 à battre, graine 20270112. Frais : 0,001. Ces valeurs viennent de la copie de `gel/regles.yaml` de l'agent.

## Review Focus

1. **Le dépôt public est injoignable le jour du calcul** : la copie du mois précédent sert, avec une alerte. (tâche 1)
2. **Une ligne déjà copiée change dans le dépôt public** : l'ancienne copie est gardée et l'alerte nomme le fichier. (tâche 1)
3. **Une décision s'applique au lendemain** : la journée d'écart est comptée avec l'ancien portefeuille. (tâche 3)
4. **Une entreprise notée n'a ni cours ni score** : elle suit le S&P 500, et ne fausse pas la comparaison des corrélations. (tâches 3 et 4)
5. **La fiche plante** : le mail part quand même, avec les 14 stratégies intactes. (tâche 5)

## Fichiers

| Fichier | Rôle |
|---|---|
| `juge/agent/copie.py` | télécharger, comparer, garder une copie en ajout seul |
| `juge/agent/portefeuilles.py` | les 10 actions de l'agent, du score sans LLM et des tirages |
| `juge/agent/suivi.py` | valeur mois par mois, frais compris, pour tous les portefeuilles |
| `juge/agent/mesures.py` | corrélations et verdicts |
| `juge/agent/fiche.py` | assembler et dessiner la fiche |
| `juge/agent/veille.py` | l'agent tourne-t-il encore ? |
| `agent/copie/`, `agent/journees/`, `agent/attendu.yaml` | copies, journées d'écart, empreinte du gel de l'agent |
| `juge/mensuel.py`, `juge/report/donnees.py`, `juge/report/page.py`, `juge/report/mail.py`, `juge/__main__.py`, `.github/workflows/mensuel.yml` | branchement, quelques lignes chacun |
| `.github/workflows/veille.yml` | veille quotidienne |

---

### Task 1: Copier les résultats de l'agent

**Files:** Create `juge/agent/__init__.py`, `juge/agent/copie.py`, `tests/agent/test_copie.py`.

**Interfaces:**
- Produces:
  - `BASE = "https://raw.githubusercontent.com/briceperrout/agent-lecteur-resultats/main/"`
  - `actualiser(racine: Path, lire: Callable[[str], bytes | None]) -> list[str]`, qui renvoie les alertes. `lire` renvoie `None` si le fichier n'existe pas
  - `Copie(positions: pd.DataFrame, decisions: list[dict], journal: list[dict], notes: dict[date, pd.DataFrame], regles: dict)`, dataclass figée
  - `charger(racine: Path) -> Copie | None`, `None` tant qu'aucune décision n'est publiée

Fichiers copiés : `gel/empreintes.json`, `gel/regles.yaml`, `resultats/{positions.csv,decisions.jsonl,journal.jsonl}`, et `resultats/saisons/<décision>/notes.csv` pour chaque ligne de `decisions.jsonl`.

- [ ] **Step 1: Tests**

```python
def test_une_ligne_publiee_qui_change_garde_l_ancienne_copie(racine, site):
    actualiser(racine, site)
    site["resultats/positions.csv"] = site["resultats/positions.csv"].replace(b"AAA", b"ZZZ")
    alertes = actualiser(racine, site)
    assert len(alertes) == 1 and "positions.csv" in alertes[0]
    assert "AAA" in charger(racine).positions.ticker.tolist()

def test_depot_public_injoignable(racine, site):
    actualiser(racine, site)
    alertes = actualiser(racine, en_panne)
    assert "copie précédente" in alertes[0] and charger(racine) is not None
```

- [ ] **Step 2: Tests des incohérences.** Chacune donne une alerte et la copie n'avance pas : empreinte de `notes.csv` différente de `empreinte_notes`, positions différentes de `empreinte_positions`, poids dont la somme n'est pas 1, date de position absente de `decisions.jsonl`, colonne manquante, texte à la place d'un nombre. `gel/empreintes.json` différent de `agent/attendu.yaml` : alerte « le gel de l'agent a changé ». Aucune décision encore publiée : aucune alerte, `charger` renvoie `None`.
- [ ] **Step 3: Run** `pytest tests/agent -q`. Expected: FAIL, module absent.
- [ ] **Step 4: Écrire `copie.py`.** Tout est contrôlé en mémoire avant d'écrire. Expected : PASS, puis `pytest -q` complet.
- [ ] **Step 5: Commit** « Agent : copie des résultats publics, en ajout seul ».

---

### Task 2: Les portefeuilles à comparer

**Files:** Create `juge/agent/portefeuilles.py`, `tests/agent/test_portefeuilles.py`.

**Interfaces:**
- Consumes: `Copie`, `juge.selection.listes.lire(racine, jour)`, `juge.metrics.tirages._choisir`, `_places_a_changer`
- Produces:
  - `Etape(decision: date, execution: date, titres: np.ndarray | None)`, dataclass figée. `titres` : une ligne par portefeuille, un numéro SEC par place. `None` : S&P 500
  - `de_l_agent(c: Copie) -> list[Etape]`
  - `sans_llm(c: Copie, racine: Path) -> list[Etape]`
  - `tirages(c: Copie, etapes: list[Etape]) -> list[Etape]`

Règles : le symbole publié est relié au numéro SEC par `notes.csv` et `renommees`. Le score sans LLM est la colonne `cro_ca_q` de la liste du juge à la date de décision, sur les seules entreprises notées. À égalité, la plus grosse valeur en bourse passe devant. Une décision `conservees` ou `manquee` ne crée pas d'étape, pour aucun portefeuille.

- [ ] **Step 1: Tests**

```python
def test_sans_llm_choisit_parmi_les_entreprises_notees(copie, liste_du_juge):
    # la meilleure surprise du juge n'est pas notée par l'agent : elle est ignorée
    assert sans_llm(copie, liste_du_juge)[0].titres.tolist() == [[2, 3, 4, 5, 6, 7, 8, 9, 10, 11]]

def test_autant_de_remplacements_que_l_agent(copie_de_deux_saisons):
    a = de_l_agent(copie_de_deux_saisons)   # l'agent change 4 actions
    t = tirages(copie_de_deux_saisons, a)
    changees = [len(set(y) - set(x)) for x, y in zip(t[0].titres, t[1].titres)]
    assert len(changees) == 1000 and set(changees) == {4}
```

- [ ] **Step 2: Tests des cas limites.** Deux appels donnent les mêmes tirages. Une action renommée est reliée à la bonne entreprise. Première décision en S&P 500 : les trois portefeuilles y restent jusqu'à la première décision avec positions. Un portefeuille ne détient jamais deux fois la même entreprise. Liste du juge absente à cette date : `DonneeManquante`.
- [ ] **Step 3: Run** `pytest tests/agent -q`. Expected: FAIL. **Step 4:** écrire le module. Expected : PASS, puis `pytest -q` complet.
- [ ] **Step 5: Commit** « Agent : portefeuille sans LLM et tirages au sort ».

---

### Task 3: La valeur mois par mois

**Files:** Create `juge/agent/suivi.py`, `tests/agent/test_suivi.py`. Modify `juge/selection/execution.py`.

**Interfaces:**
- Consumes: `Etape`, `listes.lire_croissances(racine)`, `listes.croissances(...)`
- Produces:
  - `suivre(etapes: list[Etape], croissances: dict[str, dict[int, float]], sp500: dict[str, float], journees: dict[date, dict[int, float]], frais: float, jusqu_a: str) -> pd.DataFrame` : une ligne par mois, une colonne par portefeuille, 1 au départ
  - `agent/journees/<décision>.csv`, écrit une fois, seulement si une décision s'applique au lendemain : croissance de chaque entreprise entre les deux clôtures

Le même code calcule l'agent (une ligne), le portefeuille sans LLM (une ligne) et les tirages (1 000 lignes). Entre deux décisions, les poids dérivent. À une décision, le montant échangé est la somme des écarts entre les anciens et les nouveaux poids, et les frais sont retirés ce jour-là.

- [ ] **Step 1: Tests**

```python
def test_deux_saisons_a_la_main():
    # 2 actions à 50 %. Juin : +10 % et 0 %. Juillet et août : 0 %. Au 31 août, la 1 est remplacée par la 3.
    v = suivre(ETAPES, CROISSANCES, SP500, {}, 0.001, "2027-09")
    assert v.loc["2027-06", 0] == pytest.approx(1.05)
    # poids dérivés 0,55/1,05 et 0,50/1,05 ; échangé : 0,55/1,05 + 0,5 + |0,5 - 0,50/1,05|
    echange = 0.55 / 1.05 + 0.5 + (0.5 - 0.50 / 1.05)
    assert v.loc["2027-08", 0] == pytest.approx(1.05 * (1 - 0.001 * echange))

def test_decision_appliquee_au_lendemain():
    # la hausse de 20 % de la nouvelle action entre les deux clôtures ne profite pas au portefeuille
    v = suivre(EN_RETARD, CROISSANCES, SP500, {DECISION: {1: 1.0, 2: 1.0, 3: 1.2}}, 0.0, "2027-09")
    assert v.loc["2027-09", 0] == pytest.approx(ATTENDU_SANS_LA_HAUSSE)
```

- [ ] **Step 2: Tests des cas limites.** Aucun frais au premier achat. Une entreprise absente des croissances suit le S&P 500. Un mois de croissances manquant : `DonneeManquante`, sans valeur inventée. Les 1 000 lignes d'un seul appel égalent 1 000 appels d'une ligne. Journée d'écart absente alors que l'exécution est décalée : `DonneeManquante`.
- [ ] **Step 3: Run** `pytest tests/agent -q`. Expected: FAIL. **Step 4:** écrire le module. Expected : PASS, puis `pytest -q` complet.
- [ ] **Step 5: Commit** « Agent : valeur des portefeuilles, frais compris ».

---

### Task 4: Corrélations et verdicts

**Files:** Create `juge/agent/mesures.py`, `tests/agent/test_mesures.py`.

**Interfaces:**
- Consumes: `Copie`, croissances, valeurs de la tâche 3
- Produces:
  - `Saison(decision: date, valide: bool, terminee: bool, notees: int, ecartees: int, correlation: float | None, correlation_commune: float | None, correlation_sans_llm: float | None, communes: int)`, dataclass figée
  - `saisons(c: Copie, racine: Path, croissances: dict, jusqu_a: str) -> list[Saison]`
  - `lecture_utile(s: list[Saison], regles: dict) -> str` et `portefeuille_prometteur(mesures: dict, terminees: int, regles: dict) -> str`

`correlation` : corrélation de rang entre le total et le rendement jusqu'à la décision suivante, sur toutes les entreprises notées. Les deux autres : sur les entreprises qui ont à la fois une note et un score, pour comparer à armes égales.

Verdicts possibles : « Trop tôt », « Utile » ou « Prometteur », « Non démontré », « Non calculé ».

- [ ] **Step 1: Tests**

```python
@pytest.mark.parametrize("positives, moyenne, sans_llm, terminees, attendu", [
    (9, 0.05, 0.04, 12, "Utile"),
    (8, 0.05, 0.04, 12, "Non démontré"),
    (12, 0.04, 0.04, 12, "Non démontré"),   # égalité : ne dépasse pas
    (11, 0.09, 0.01, 11, "Trop tôt"),
])
def test_lecture_utile(positives, moyenne, sans_llm, terminees, attendu): ...

@pytest.mark.parametrize("sp500, battus, sans_llm, attendu", [
    (True, 900, True, "Prometteur"), (True, 899, True, "Non démontré"),
    (False, 1000, True, "Non démontré"), (True, 950, False, "Non démontré"),
    (True, None, True, "Non calculé"),
])
def test_portefeuille_prometteur(sp500, battus, sans_llm, attendu): ...
```

- [ ] **Step 2: Tests des cas limites.** Une saison manquée reste dans les 12, n'est jamais positive et n'entre pas dans les moyennes. Une saison en cours n'est pas comptée. Moins de 30 entreprises communes : `correlation_sans_llm` vaut `None` et le verdict « Non calculé ».
- [ ] **Step 3: Run** `pytest tests/agent -q`. Expected: FAIL. **Step 4:** écrire le module. Expected : PASS, puis `pytest -q` complet.
- [ ] **Step 5: Commit** « Agent : corrélations et verdicts ».

---

### Task 5: La fiche, sans risque pour les 14 stratégies

**Files:** Create `juge/agent/fiche.py`, `tests/agent/test_fiche.py`. Modify `juge/mensuel.py`, `juge/report/donnees.py`, `juge/report/page.py`, `juge/report/mail.py`, `juge/__main__.py`, `.github/workflows/mensuel.yml`.

**Interfaces:**
- Produces:
  - `Fiche(valeurs: dict[str, dict[str, float]], battus: int | None, saisons: list[Saison], lecture: str, portefeuille: str, positions: dict[str, float], alertes: list[str])`
  - `dresser(racine: Path, marche: Marche, mois: str) -> Fiche | None`, `None` avant la première décision
  - `rendre(f: Fiche) -> str`
  - `Rapport.agent: Fiche | None = None`
  - commande `python -m juge agent`, lancée après `selectionner`, qui actualise la copie et la journée d'écart

- [ ] **Step 1: Le test qui protège tout**

```python
@pytest.mark.parametrize("etat", ["absent", "normal", "copie_fausse", "exception"])
def test_les_14_strategies_ne_changent_pas(demo, etat):
    """Journal identique à l'octet près, même code de sortie, mêmes lignes et mêmes erreurs dans le rapport."""
    sans, avec = executer_demo(demo), executer_demo(demo, agent=etat)
    assert avec.journal == sans.journal and avec.code == sans.code
    assert avec.rapport.lignes == sans.rapport.lignes and avec.rapport.erreurs == sans.rapport.erreurs
```

- [ ] **Step 2: Tests de la fiche.** Elle montre la courbe de l'agent, celle du S&P 500 et celle du portefeuille sans LLM, le nombre de tirages battus, la corrélation de chaque saison, les entreprises notées et écartées, les deux verdicts et la mention obligatoire. Avant la première décision : aucune fiche. Un symbole `<script>` est échappé. Une exception devient une alerte « agent : … » et la page est rendue.
- [ ] **Step 3: Run** `pytest tests/agent -q`. Expected: FAIL. **Step 4:** écrire la fiche et le branchement. `continue-on-error` pour l'étape de l'agent, et `agent/` ajouté aux fichiers sauvés. Expected : PASS, puis `pytest -q` complet.
- [ ] **Step 5: Regarder la page** avec des données inventées, sur téléphone et sur ordinateur.
- [ ] **Step 6: Commit** « Agent : fiche dans le rapport mensuel ».

---

### Task 6: La veille quotidienne

**Files:** Create `juge/agent/veille.py`, `.github/workflows/veille.yml`, `tests/agent/test_veille.py`.

**Interfaces:**
- Produces: `probleme(journal: list[dict], decisions: list[dict], regles: dict, maintenant: datetime) -> str | None` et la commande `python -m juge veiller`

Chaque jour à 18 h 37 UTC. Elle lit deux fichiers publics et ne fait rien d'autre si tout va bien. En cas de problème, un mail par l'envoi déjà en place. Le problème signalé est noté dans `agent/veille.json`, pour ne pas renvoyer le même mail chaque jour.

- [ ] **Step 1: Tests**

```python
@pytest.mark.parametrize("dernier_passage, maintenant, attendu", [
    ("2027-06-10", "2027-06-11T18:37", None),
    ("2027-06-10", "2027-06-13T18:37", "ne tourne plus depuis le 10 juin"),
    ("2027-05-28", "2027-05-28T18:37", "décision du 28 mai"),      # jour J, rien n'est publié
])
def test_probleme(dernier_passage, maintenant, attendu): ...
```

- [ ] **Step 2: Autres tests.** Même problème le lendemain : aucun nouveau mail. Problème résolu : la note est effacée. Dépôt injoignable un seul jour : aucun mail. Avant le gel et après mai 2030 : rien. Aucun secret dans les messages.
- [ ] **Step 3: Run** `pytest tests/agent -q`. Expected: FAIL. **Step 4:** écrire la veille. Expected : PASS, puis `pytest -q` complet.
- [ ] **Step 5: Commit** « Agent : veille quotidienne ».

---

### Task 7: Essai réel et fusion

- [ ] **Step 1: Relecture indépendante** par un agent neuf, puis corrections, chacune avec un test qui échoue d'abord.
- [ ] **Step 2: Essai avec la répétition** en avril : mêmes calculs sur `repetition/`, avec les vrais cours de mars. Contrôle à la main des 10 positions et de leur rendement. La fiche est envoyée à Brice dans le chat, pas dans le mail du juge.
- [ ] **Step 3: Au gel de l'agent**, inscrire son empreinte dans `agent/attendu.yaml`.
- [ ] **Step 4: Demander à Brice** l'accord pour fusionner `agent-lecteur` dans `main` du juge, avant le 28 mai.

## Calendrier

| Date | Étape |
|---|---|
| février 2027 | tâches 1 à 6 et relecture, sur la branche à part |
| 6 avril | essai avec la répétition et les cours de mars |
| 9 avril au plus tard | gel de l'agent, empreinte inscrite |
| avant le 28 mai | fusion, avec l'accord de Brice |
| 6 juin | première fiche dans le mail : les positions du 28 mai |
| 6 juillet | premier mois de résultats |

Si le gel passe à juillet, ces dates reculent d'une saison.

## Hors de ce plan

- Compte Trade Republic pour l'agent : il n'est pas prévu dans la spec.
- Toute modification des 14 stratégies ou de leurs verdicts.

## Pas encore vérifié

- Que GitHub lance bien les tâches programmées à l'heure. Le premier passage de l'agent prévu le 28 décembre 2026 n'a pas été lancé. La veille repose sur le même mécanisme, mais dans un autre dépôt et à une autre heure. Si les deux s'arrêtent en même temps, elle ne préviendra pas ; la fiche du mois suivant le montrera.
- Que toutes les entreprises de la liste gelée figurent dans les croissances du juge. La liste de l'agent vient de la même table de tailles, donc presque toutes devraient y être. L'essai d'avril le mesurera.
- La couverture du score `cro_ca_q` aux dates de décision. Elle était de 481 sur 500 au 22 décembre 2026.
