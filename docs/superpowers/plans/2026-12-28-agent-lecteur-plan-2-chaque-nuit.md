# Agent lecteur de résultats, plan 2 : chaque nuit, puis la décision

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Statut : validé par Brice le 28 décembre 2026, avec les six propositions.**

**Goal:** chaque nuit, lire seul les nouveaux communiqués du S&P 500, archiver les notes, puis publier les 10 positions avant la clôture des 12 jours de décision.

**Architecture:** une tâche GitHub programmée cherche les nouveaux communiqués, les répartit sur 16 machines au plus, puis une dernière machine contrôle et enregistre. Les jours de décision, cette même tâche classe les entreprises et publie les positions. Le même code sert à la répétition de janvier et février et à la vraie version. Seul le cadre change : liste, dates et dossier.

**Tech Stack:** celui du plan 1, sans nouvelle dépendance. GitHub Actions (tâches programmées, tickets).

**Spec:** `docs/superpowers/specs/2026-12-26-agent-lecteur-resultats-design.md`, corrigée par la tâche 1.

## Ce que Brice valide avec ce plan

| N° | Proposition | Pourquoi |
|---|---|---|
| 1 | **Calendrier :** essai final en mars 2027 sur les communiqués de l'hiver, gel le 9 avril au plus tard, première décision le 28 mai 2027, douzième le 28 février 2030, verdict fin mai 2030 | Les entreprises publient surtout entre la mi-avril et la mi-mai. Un essai sur les communiqués du printemps laisserait trop peu d'entreprises à noter après le gel. Ceux de l'hiver n'auront jamais été vus non plus. |
| 2 | **Deux lots d'essai au plus en mars** (lots 4 et 5), avec les seuils actuels. Sinon, départ fin août, gel le 9 juillet au plus tard | Réessayer sans limite finirait par réussir par chance. |
| 3 | **Répétition générale** du 11 janvier au 26 février, sur 150 entreprises tirées au sort. Elle ne compte pas | Le calendrier d'origine n'en permettait pas. Ces 150 entreprises sont exclues des lots 4 et 5. |
| 4 | **Égalités :** totaux arrondis au centième, puis la plus grosse valeur en bourse | Les totaux tombent presque toujours sur un nombre entier, à un cent-millième près. Sans arrondi, ce reste infime choisirait les 10 actions. |
| 5 | **Décision manquée :** si rien n'est publié avant 15 h 30 (New York) le lendemain de bourse, les positions ne changent pas et la saison est marquée « manquée » | La spec prévoyait un retard d'un jour, pas plus. |
| 6 | **Alerte grave = ticket GitHub** dans le dépôt | GitHub prévient Brice par mail. Aucun secret en plus. |

La grille, les seuils, les témoins, les verdicts et les frais ne changent pas.

## Mesures qui fondent le plan (28 décembre 2026)

- **Pire jour de l'automne :** 63 communiqués le 29 octobre, puis 52, 43 et 42. Avec 64 lectures par nuit, aucun retard. Avec 40, le retard atteint 37 communiqués.
- **Dernier dépôt de la journée :** 21 h 05, heure de New York.
- **Recherche sur les 500 entreprises :** 9 min 29 s.
- **Lecture :** 40 minutes en moyenne, 52 au plus (lot 3).
- **Entreprise retirée de la cote :** la SEC n'indique plus aucune place boursière (vérifié sur Twitter, Splunk, Discover, Hess et Ansys). Le formulaire 25 ne suffit pas : Apple en dépose pour ses obligations.
- **Avant le 12 octobre :** 28 entreprises seulement avaient publié. Un gel le 9 avril fait donc perdre une trentaine d'entreprises à la première saison.

## Global Constraints

- Toutes les contraintes du plan 1 restent valables : `SEC_CONTACT` jamais écrit, texte complet jamais enregistré, 0 €, 5 requêtes par seconde au plus à la SEC, dépôt du juge non modifié.
- Toutes les dates et heures de décision sont celles de New York (`America/New_York`).
- Portefeuille : 10 positions à 10 %. Minimum : 300 entreprises notées. Sous ce nombre, positions conservées, ou S&P 500 à la première décision.
- `resultats/` est en ajout seul : une ligne écrite ne change jamais.
- `positions.csv` a exactement trois colonnes : `date_decision,ticker,poids`. `date_decision` est le jour de la clôture où la position s'applique. Aucune ligne pour une date veut dire : rien ne change.
- 16 machines au plus, pour laisser 4 places aux tâches du juge.
- Aucune lecture officielle tant que `gel/empreintes.json` n'existe pas.
- La répétition écrit dans `repetition/`, jamais dans `resultats/`.

## Review Focus

1. **GitHub saute ou retarde un passage de nuit** : le passage suivant rattrape tout, sans doublon. (tâche 3)
2. **Une machine tombe en panne au milieu** : les lectures des autres sont gardées, et les siennes sont refaites au passage suivant. (tâches 4 et 5)
3. **Une entreprise dépose un second communiqué dans la saison** : le plus récent compte, même s'il est refusé. L'ancienne note ne revient pas. (tâche 2)
4. **Une entreprise bien classée est rachetée avant la décision** : elle sort, la 11e entre. (tâche 6)
5. **La décision est publiée après la clôture** : date de la clôture suivante, communiqués du jour même toujours exclus. (tâche 6)

## Fichiers

| Fichier | Rôle |
|---|---|
| `lecteur/cadre.py` | officiel ou répétition : liste, saisons, dossier |
| `lecteur/registre.py` | archives en ajout seul, état d'une saison |
| `lecteur/passage.py` | nouveaux communiqués et partage entre machines |
| `lecteur/decision.py` | classement, positions, retard |
| `lecteur/gel.py`, `lecteur/sec.py`, `lecteur/lecture.py`, `lecteur/__main__.py` | compléments |
| `.github/workflows/nuit.yml` | le passage complet |
| `gel/regles.yaml`, `repetition/regles.yaml`, `repetition/entreprises.csv` | les deux cadres |
| `resultats/` ou `repetition/` | `journal.jsonl`, `decisions.jsonl`, `positions.csv`, `saisons/<décision>/{lectures.jsonl,refus.jsonl,notes.csv}` |

---

### Task 1: Dates, cadre et spec

**Files:** Create `lecteur/cadre.py`, `tests/test_cadre.py`. Modify `gel/regles.yaml`, la spec (parties 3, 4, 5, 7, 8, 10, 11, 14).

**Interfaces:**
- Produces:
  - `Saison(decision: date, lendemain: date, debut_exclu: date, fin_incluse: date)`, dataclass figée
  - `Cadre(officiel: bool, dossier: Path, liste: Path, modele: str, saisons: tuple[Saison, ...], nombre: int, minimum: int)`, dataclass figée
  - `cadre(racine: Path) -> Cadre | None` : officiel si `gel/empreintes.json` existe, sinon répétition si `repetition/regles.yaml` existe, sinon `None`
  - `saison_ouverte(c: Cadre, jour: date) -> Saison | None`

`gel/regles.yaml` reçoit exactement ces dates (derniers jours de bourse du mois, puis jour de bourse suivant) :

```yaml
decisions: [2027-05-28, 2027-08-31, 2027-11-30, 2028-02-29, 2028-05-31, 2028-08-31,
            2028-11-30, 2029-02-28, 2029-05-31, 2029-08-31, 2029-11-30, 2030-02-28]
lendemains: [2027-06-01, 2027-09-01, 2027-12-01, 2028-03-01, 2028-06-01, 2028-09-01,
             2028-12-01, 2029-03-01, 2029-06-01, 2029-09-04, 2029-12-03, 2030-03-01]
fin: 2030-05-31
```

et, dans `portefeuille`, `egalite: total_arrondi_au_centieme_puis_rang_taille`. Ajouter `decision_manquee: {heure_limite: "15:30", ensuite: garder_les_positions}`. Le reste du fichier ne bouge pas.

- [ ] **Step 1: Test des saisons.** `debut_exclu` est la veille de la décision précédente, ou le jour du gel pour la première. `fin_incluse` est la veille de la décision.

```python
def test_bornes_des_saisons(cadre_officiel):  # gelé le 2027-04-09
    s1, s2 = cadre_officiel.saisons[:2]
    assert (s1.debut_exclu, s1.fin_incluse) == (date(2027, 4, 9), date(2027, 5, 27))
    assert (s2.debut_exclu, s2.fin_incluse) == (date(2027, 5, 27), date(2027, 8, 30))
    assert len(cadre_officiel.saisons) == 12

@pytest.mark.parametrize("jour, decision", [
    (date(2027, 4, 10), date(2027, 5, 28)),  # première nuit : elle cherche les dépôts jusqu'à la veille
    (date(2027, 5, 28), date(2027, 5, 28)),  # la nuit de la décision appartient encore à la saison
    (date(2027, 5, 29), date(2027, 8, 31)),
])
def test_saison_ouverte(cadre_officiel, jour, decision):
    assert saison_ouverte(cadre_officiel, jour).decision == decision

def test_apres_la_derniere_decision_rien_n_est_ouvert(cadre_officiel):
    assert saison_ouverte(cadre_officiel, date(2030, 3, 1)) is None
```

- [ ] **Step 2: Tests du choix.** Sans gel ni répétition : `None`. Avec `repetition/regles.yaml` seul : `officiel is False`, `dossier.name == "repetition"`. Avec `gel/empreintes.json` en plus : `officiel is True`, `dossier.name == "resultats"`. Dates et lendemains de longueurs différentes, ou lendemain antérieur à sa décision : `Alerte`.
- [ ] **Step 3: Run** `pytest tests/test_cadre.py -q`. Expected: FAIL, `No module named 'lecteur.cadre'`.
- [ ] **Step 4: Écrire `cadre.py`** et les nouvelles dates. Expected au même test : PASS.
- [ ] **Step 5: Corriger la spec** avec les six propositions, chacune marquée « [Brice, date de validation] ».
- [ ] **Step 6: Run** `pytest -q` (Expected: tout passe), puis commit « Nouveau calendrier et cadre des saisons ».

---

### Task 2: Le registre, en ajout seul

**Files:** Create `lecteur/registre.py`, `tests/test_registre.py`. Modify `lecteur/lecture.py`.

**Interfaces:**
- Consumes: `Cadre`, `Saison`, `lecture.Lecture`
- Produces:
  - `lecture.Ecartee(Alerte)`, levée par `lire_officiel` quand les deux lectures échouent
  - `Refus(cik: int, ticker: str, accession: str, depose_le: datetime, motif: str, definitif: bool)`, dataclass figée. `definitif` vaut `True` pour `Ecartee` seulement
  - `Etat(notees: dict[int, Lecture], refus: dict[int, Refus], connus: set[str], definitifs: set[int])`
  - `etat(c: Cadre, s: Saison) -> Etat`
  - `ajouter(chemin: Path, lignes: list[str], contact: str) -> None`
  - `ecarts_d_ajout(avant: str, apres: str) -> bool`, vrai si `apres` ne commence pas par `avant`

- [ ] **Step 1: Tests de l'état d'une saison**

```python
def test_le_dernier_communique_compte(saison_avec):
    e = saison_avec(lue("AAA", "2027-04-20", total=3), lue("AAA", "2027-05-10", total=-1))
    assert e.notees[cik("AAA")].total == -1

def test_un_dernier_communique_refuse_retire_l_ancienne_note(saison_avec):
    e = saison_avec(lue("AAA", "2027-04-20", total=3), refusee("AAA", "2027-05-10", definitif=False))
    assert cik("AAA") not in e.notees and cik("AAA") in e.refus

def test_deux_lectures_fausses_ecartent_pour_toute_la_saison(saison_avec):
    e = saison_avec(refusee("AAA", "2027-04-20", definitif=True), lue("AAA", "2027-05-10", total=3))
    assert cik("AAA") not in e.notees and cik("AAA") in e.definitifs
```

- [ ] **Step 2: Tests d'écriture.** Une ligne qui contient le contact lève `Alerte` et rien n'est écrit. Le message ne contient pas le contact. `ecarts_d_ajout("a\n", "a\nb\n")` est faux, `ecarts_d_ajout("a\n", "b\n")` est vrai. Un dossier absent donne un `Etat` vide.
- [ ] **Step 3: Run** `pytest tests/test_registre.py -q`. Expected: FAIL, module absent.
- [ ] **Step 4: Écrire `registre.py`** et `Ecartee`. Expected : PASS, puis `pytest -q` complet.
- [ ] **Step 5: Commit** « Registre des lectures en ajout seul ».

---

### Task 3: Trouver ce qui reste à lire

**Files:** Create `lecteur/passage.py`, `tests/test_passage.py`. Modify `lecteur/sec.py`, `lecteur/__main__.py`.

**Interfaces:**
- Consumes: `cadre`, `saison_ouverte`, `registre.etat`, `sec.dernier_communique`
- Produces:
  - `sec.PasEncore(Alerte)`, levée par `dernier_communique` s'il n'y a aucun dépôt dans la période
  - `Travail(saison: date | None, lots: list[list[Communique]], restants: int, refus: list[Refus], alertes: list[str], passage_utile: bool)`, avec `en_json()` et `depuis_json(str)`
  - `chercher(c: Cadre, maintenant: datetime, journal: list[dict], contact: str, trouver: Callable = dernier_communique) -> Travail`
  - commande `python -m lecteur passage --sortie travail.json`, qui écrit aussi `machines=[0,1,…]` dans `$GITHUB_OUTPUT`

Constantes : `MACHINES = 16`, `PAR_MACHINE = 4`. Les plus anciens dépôts passent d'abord.

- [ ] **Step 1: Tests**

```python
def test_soixante_trois_communiques_tiennent_en_une_nuit():
    t = chercher(cadre_de(500), NUIT, [], CONTACT, trouver=nouveaux(63))
    assert sum(map(len, t.lots)) == 63 and len(t.lots) == 16 and max(map(len, t.lots)) == 4 and t.restants == 0

def test_le_surplus_attend_la_nuit_suivante():
    t = chercher(cadre_de(500), NUIT, [], CONTACT, trouver=nouveaux(70))
    assert sum(map(len, t.lots)) == 64 and t.restants == 6

def test_relancer_ne_relit_rien(registre_rempli):
    assert chercher(registre_rempli, NUIT, [], CONTACT, trouver=nouveaux(20)).lots == []

def test_les_depots_du_jour_sont_exclus():
    demandes = []
    chercher(cadre_de(1), datetime(2027, 5, 28, 1, 17, tzinfo=NEW_YORK), [], CONTACT, trouver=espion(demandes))
    assert demandes[0].fin_incluse == date(2027, 5, 27)
```

- [ ] **Step 2: Tests des cas limites.** `PasEncore` ne crée ni alerte ni refus. Toute autre `Alerte` crée un `Refus` non définitif, une seule fois par numéro de dépôt. Une `Panne` pour une entreprise laisse les autres continuer et compte dans `restants`. Au-delà de 20 pannes, `Panne` est levée pour tout le passage. Une entreprise de `definitifs` n'est plus cherchée.
- [ ] **Step 3: Test du passage utile.** Le premier passage du jour travaille toujours. Les suivants ne travaillent que si le journal n'a pas encore de ligne pour ce jour, si `restants > 0` dans la dernière ligne, ou si une décision est attendue. Sinon `passage_utile` est faux et la SEC n'est pas appelée (`demandes == []`).
- [ ] **Step 4: Run** `pytest tests/test_passage.py -q`. Expected: FAIL, module absent.
- [ ] **Step 5: Écrire `passage.py`**, `PasEncore` et la commande. Le numéro du dépôt refusé est porté par l'alerte de `dernier_communique` (attribut `accession`). Expected : PASS, puis `pytest -q` complet.
- [ ] **Step 6: Commit** « Recherche de nuit et partage entre machines ».

---

### Task 4: Lire sur une machine

**Files:** Modify `lecteur/__main__.py`. Test `tests/test_commande_lire.py`.

**Interfaces:**
- Consumes: `Travail`, `lire_officiel`, `Ecartee`
- Produces: `python -m lecteur lire --travail travail.json --machine K --secondes-max 13800 --sortie sortie/K.jsonl`. Une ligne par résultat : `{"lecture": …}` ou `{"refus": …}`. Le modèle vient du cadre.

13 800 secondes, soit 3 h 50 : aucune lecture ne commence après. Avec deux lectures de 52 minutes au pire, la machine finit en 5 h 34, sous la limite de 5 h 50.

- [ ] **Step 1: Tests** avec `faux_llama` et une horloge fournie :
  - quatre communiqués et une horloge qui avance de 5 000 s par lecture : trois lignes, le quatrième absent, code de sortie 0 ;
  - deux lectures fausses : une ligne `refus` avec `definitif` vrai ;
  - texte trop court : une ligne `refus` avec `definitif` faux, et la suite est lue ;
  - `Panne` au deuxième communiqué : la première ligne est déjà dans le fichier, code de sortie non nul ;
  - cadre officiel et fichier gelé modifié : `Alerte`, aucune lecture.
- [ ] **Step 2: Run** `pytest tests/test_commande_lire.py -q`. Expected: FAIL, `unrecognized arguments: --travail`.
- [ ] **Step 3: Écrire l'option.** Les anciennes options d'essai restent inchangées. Expected : PASS, puis `pytest -q` complet.
- [ ] **Step 4: Commit** « Lecture d'une part du travail de la nuit ».

---

### Task 5: Contrôler et enregistrer

**Files:** Modify `lecteur/registre.py`, `lecteur/__main__.py`. Test `tests/test_enregistrer.py`.

**Interfaces:**
- Consumes: `Travail`, les fichiers `sortie/*.jsonl`
- Produces:
  - `enregistrer(c: Cadre, t: Travail, sorties: list[Path], maintenant: datetime, contact: str, version: str) -> dict`, qui renvoie la ligne de journal
  - commande `python -m lecteur enregistrer --travail travail.json --sorties sortie`
  - ligne de `journal.jsonl` : `date, heure, saison, trouves, lus, refuses, restants, alertes, version`

- [ ] **Step 1: Tests**

```python
def test_une_machine_perdue_ne_perd_que_sa_part(cadre, travail_de_deux_machines, sortie_de_la_premiere):
    j = enregistrer(cadre, travail_de_deux_machines, [sortie_de_la_premiere], NUIT, CONTACT, "abc")
    assert (j["lus"], j["restants"]) == (4, 4)

def test_enregistrer_deux_fois_n_ajoute_que_le_journal(cadre, travail, sorties):
    enregistrer(cadre, travail, sorties, NUIT, CONTACT, "abc")
    avant = contenu(cadre, sauf="journal.jsonl")
    enregistrer(cadre, travail, sorties, NUIT, CONTACT, "abc")
    assert contenu(cadre, sauf="journal.jsonl") == avant
```

- [ ] **Step 2: Tests des refus.** Lèvent `Alerte` sans rien écrire : une lecture dont `conditions` diffère de celles du cadre, un communiqué absent du travail, une citation marquée fausse, une ligne illisible. Une nuit sans communiqué écrit quand même une ligne de journal : c'est elle qui évite l'arrêt après 60 jours.
- [ ] **Step 3: Run** `pytest tests/test_enregistrer.py -q`. Expected: FAIL.
- [ ] **Step 4: Écrire `enregistrer`** et la commande. Expected : PASS, puis `pytest -q` complet.
- [ ] **Step 5: Commit** « Contrôle et enregistrement de la nuit ».

---

### Task 6: La décision

**Files:** Create `lecteur/decision.py`, `tests/test_decision.py`. Modify `lecteur/sec.py`, `lecteur/__main__.py`.

**Interfaces:**
- Consumes: `registre.etat`, `Cadre`, `Saison`
- Produces:
  - `sec.cotee(cik: int, contact: str, lire: Callable = recuperer) -> bool`, vrai si `exchanges` contient au moins une place non vide
  - `classer(notees: dict[int, Lecture], rangs: dict[int, int]) -> list[Lecture]`
  - `quand(s: Saison, maintenant: datetime, restants: int) -> date | str`, qui renvoie la date de clôture, `"attendre"` ou `"manquee"`
  - `decider(c: Cadre, s: Saison, maintenant: datetime, contact: str, cotee: Callable) -> dict`, qui écrit `notes.csv`, `positions.csv` et une ligne de `decisions.jsonl`
  - commande `python -m lecteur decider`, sans effet si aucune décision n'est attendue

`notes.csv` : `rang,cik,ticker,total,previsions,demande,benefice,marges,mauvaises_nouvelles,accession,depose_le,empreinte`. Ligne de `decisions.jsonl` : `decision, execution, publie_le, etat, notees, ecartees, sorties, empreinte_notes, empreinte_positions`. `etat` vaut `positions`, `conservees`, `sp500` ou `manquee`.

`decider` lit `restants` dans la dernière ligne du journal.

- [ ] **Step 1: Tests du classement**

```python
def test_un_reste_infime_ne_departage_pas():
    # la plus grosse entreprise passe devant, malgré un total plus petit d'un cent-millième
    assert tickers(classer({1: total("GROS", 5.99990), 2: total("PETIT", 5.99995)}, {1: 1, 2: 2})) == ["GROS", "PETIT"]

def test_un_vrai_ecart_departage():
    assert tickers(classer({1: total("GROS", 1.60), 2: total("PETIT", 1.62)}, {1: 1, 2: 2})) == ["PETIT", "GROS"]
```

- [ ] **Step 2: Tests de l'heure.** Saison du 28 mai 2027, heures de New York :

```python
@pytest.mark.parametrize("maintenant, restants, attendu", [
    ((2027, 5, 27, 23, 0), 0, "attendre"),
    ((2027, 5, 28, 6, 0), 0, date(2027, 5, 28)),
    ((2027, 5, 28, 6, 0), 3, "attendre"),            # des lectures manquent, un autre passage suit
    ((2027, 5, 28, 11, 47), 3, date(2027, 5, 28)),   # dès 10 h, on décide avec ce qui est lu
    ((2027, 5, 28, 15, 30), 0, date(2027, 6, 1)),    # trop tard pour la clôture du jour
    ((2027, 6, 1, 15, 29), 0, date(2027, 6, 1)),
    ((2027, 6, 1, 15, 30), 0, "manquee"),
])
def test_quand(maintenant, restants, attendu): ...
```

- [ ] **Step 3: Tests des positions**
  - 300 notées : 10 lignes à `0.10`, `etat == "positions"`.
  - La 3e n'est plus cotée : elle est dans `sorties`, la 11e entre, toujours 10 lignes.
  - 299 notées à la première décision : une seule ligne `SP500,1.0`, `etat == "sp500"`.
  - 299 notées ensuite : aucune ligne ajoutée, `etat == "conservees"`.
  - Décision manquée à la première saison : une ligne `SP500,1.0` datée du lendemain, `etat == "manquee"`. Ensuite : aucune ligne.
  - Lancer deux fois : fichiers identiques.
  - Décision en retard : un communiqué déposé le 28 mai n'apparaît pas dans `notes.csv`.
  - `Panne` pendant `cotee` : rien n'est écrit.
- [ ] **Step 4: Run** `pytest tests/test_decision.py -q`. Expected: FAIL, module absent.
- [ ] **Step 5: Écrire `decision.py`**, `cotee` et la commande. Les trois fichiers sont préparés en mémoire, puis écrits ensemble. Expected : PASS, puis `pytest -q` complet.
- [ ] **Step 6: Commit** « Classement, positions et retards ».

---

### Task 7: Geler aussi la décision

**Files:** Modify `lecteur/gel.py`. Test `tests/test_gel.py`.

**Interfaces:**
- Consumes: `decision.classer`, `registre.etat`
- Produces: `gel.CODE_DECISION = ("lecteur/cadre.py", "lecteur/registre.py", "lecteur/passage.py", "lecteur/decision.py")`, enregistré au gel et contrôlé par `verifier`. `reparer` l'accepte.

Ces fichiers ne changent aucune note : ils n'entrent pas dans `etat.json`, et les modifier avant le gel ne demande pas un nouveau lot.

- [ ] **Step 1: Tests**
  - Après le gel, `decision.py` modifié : `verifier` renvoie `code modifié sans réparation : lecteur/decision.py`.
  - Une réparation de `decision.py` recalcule chaque `notes.csv` et chaque ligne de `positions.csv` déjà publiés. Identiques : acceptée et inscrite dans `gel/reparations.jsonl`. Une position différente : refusée avec « ce serait une nouvelle stratégie ».
  - `geler` refuse si une date de `decisions` est passée, ou si `lendemains` n'a pas 12 dates.
- [ ] **Step 2: Run** `pytest tests/test_gel.py -q`. Expected: FAIL.
- [ ] **Step 3: Compléter `gel.py`.** Le recalcul utilise les places boursières archivées dans `sorties`, sans appeler la SEC. Expected : PASS, puis `pytest -q` complet.
- [ ] **Step 4: Commit** « Le code de décision est gelé et réparable ».

---

### Task 8: Le passage complet sur GitHub

**Files:** Create `.github/workflows/nuit.yml`, `tests/test_nuit.py`. Modify `README.md`.

**Interfaces:**
- Consumes: commandes `verifier`, `passage`, `lire`, `enregistrer`, `decider`

Horaires en UTC, qui tombent toujours après 22 h et avant la clôture à New York :

```yaml
on:
  schedule:
    - cron: "17 5 * * *"    # 0 h 17 ou 1 h 17 à New York : le passage de nuit
    - cron: "17 11 * * *"   # rattrapage
    - cron: "47 15 * * *"   # 10 h 47 ou 11 h 47 : dernier passage avant la décision
  workflow_dispatch:
concurrency: {group: nuit, cancel-in-progress: false}
```

Quatre étapes : `chercher`, `lire` (`max-parallel: 16`, `fail-fast: false`, `timeout-minutes: 350`), `enregistrer` (même si une machine a échoué), `prevenir`.

- [ ] **Step 1: Test du fichier** (`tests/test_nuit.py` lit le YAML) : les trois horaires, `max-parallel == 16`, `cancel-in-progress` faux, `contents: write` pour `enregistrer` seul, `issues: write` pour `prevenir` seul, `SEC_CONTACT` donné à chaque étape qui en a besoin et absent de toute ligne `run`.
- [ ] **Step 2: Run** `pytest tests/test_nuit.py -q`. Expected: FAIL, fichier absent.
- [ ] **Step 3: Écrire `nuit.yml`.**
  - `enregistrer` lance `enregistrer`, puis `decider`, contrôle l'ajout seul par rapport au dernier commit, enregistre et pousse sur `main`. Si `main` a bougé, il recommence sur la nouvelle version, trois fois au plus.
  - `prevenir` ouvre un ticket si une étape a échoué, si le gel n'est pas respecté, si `etat` n'est pas `positions`, ou si les positions s'appliquent à la clôture suivante. Un ticket déjà ouvert pour le même motif reçoit un commentaire au lieu d'un doublon.
- [ ] **Step 4: Run** `pytest -q`. Expected: tout passe.
- [ ] **Step 5: Essai sans programmation** sur la branche `lancer/nuit`, avec un cadre de 3 entreprises déjà lues. Expected : 3 lectures enregistrées, une ligne de journal. Relancé : aucune lecture, seul le journal change.
- [ ] **Step 6: README et commit** « Passage de nuit complet ».

---

### Task 9: La répétition générale

**Files:** Create `repetition/regles.yaml`, `repetition/entreprises.csv`. Modify `lecteur/essais.py`, `lecteur/__main__.py`. Test `tests/test_tirage.py`.

**Interfaces:**
- Produces: commande `python -m lecteur tirer-repetition`. `essais.deja_vus` ajoute les entreprises de `repetition/entreprises.csv`.

`repetition/regles.yaml` : modèle `gemma`, dépôts après le 10 janvier 2027, décision le 26 février 2027, lendemain le 1er mars 2027, 10 positions, minimum 90. Tirage : 150 entreprises, graine 20270111, hors des 60 des lots 1 à 3, d'Apple et de Caterpillar.

- [ ] **Step 1: Tests.** Le tirage est identique à chaque lancement, contient 150 entreprises et aucune déjà vue. Un lot 4 tiré ensuite n'en contient aucune.
- [ ] **Step 2: Run** `pytest tests/test_tirage.py -q`. Expected: FAIL. **Step 3:** écrire le tirage. Expected : PASS.
- [ ] **Step 4: Relecture indépendante** de tout le plan 2 par un agent neuf, puis corrections, chacune avec un test qui échoue d'abord.
- [ ] **Step 5: Demander à Brice** l'accord pour fusionner dans `main`. GitHub ne lance les tâches programmées que depuis cette branche.
- [ ] **Step 6: Répétition** du 11 janvier au 26 février. Elle est réussie si :
  - au moins 10 nuits de suite tournent sans intervention ;
  - relancer un passage ne change que le journal ;
  - une panne provoquée exprès ouvre un ticket, et Brice confirme avoir reçu le mail ;
  - les positions du 26 février sont publiées avant 15 h 30 ;
  - la recherche ne rate aucun communiqué, contrôlé à la main sur 20 entreprises.

---

## Calendrier

| Date | Étape | Accord de Brice |
|---|---|---|
| avant le 10 janvier 2027 | tâches 1 à 9, relecture | ce plan, puis la fusion |
| 11 janvier au 26 février | répétition, pendant que la lecture s'améliore sur les communiqués déjà vus | |
| février | plan 3, le lien avec le juge | le plan 3 |
| 1er au 31 mars | lot 4, puis lot 5 s'il échoue, sur les communiqués de l'hiver jamais lus | |
| **9 avril au plus tard** | gel de la liste, du modèle, des règles et du code | le gel |
| 10 avril | première nuit officielle | |
| **28 mai 2027** | première décision, avant la clôture | |

**Si les deux lots échouent :** gel le 9 juillet au plus tard, première décision le 31 août 2027, toutes les dates avancent d'une saison.

## Hors de ce plan

- Courbes, 1 000 tirages, témoin sans LLM, verdicts, mail : plan 3, dans le juge.
- Entreprise rachetée **après** la décision : le juge applique sa règle « action sans cours ».
- Amélioration des citations et essai d'autres modèles : travail d'essai, avec les outils du plan 1.

## Pas encore vérifié

- GitHub peut retarder une tâche programmée de plusieurs heures. Les trois passages laissent de la marge, et la répétition mesurera les vrais retards.
- Le mail envoyé par GitHub à l'ouverture d'un ticket dépend des réglages de Brice. La répétition le confirme.
- Le nombre d'entreprises notées en première saison. Avec un gel le 9 avril, l'automne laisse attendre environ 460 communiqués sur 500.

## Écarts décidés pendant la construction (28 décembre 2026)

Un agent indépendant a relu le code : 1 défaut critique, 8 importants et 5 mineurs. Tous sont corrigés, sauf le dernier point ci-dessous. Chaque règle qui change :

- **Refus simple** (page absente, texte illisible) : retenté chaque nuit. Seules deux lectures fausses écartent pour la saison.
- **Heure de la décision :** jamais avant une recherche lancée à 6 h ou plus tard, car la SEC diffuse à cette heure les dépôts d'après 17 h 30. Les positions sortent donc vers 7 h 30.
- **Lectures du jour J :** raccourcies pour finir à 15 h.
- **Décision en retard :** sa saison reste ouverte jusqu'au lendemain 15 h 30, toujours avec les communiqués de la veille au plus.
- **Communiqué qui arrête le modèle :** refusé après trois jours différents, ticket dès le premier.
- **Symbole changé :** les positions portent celui du jour, avec un ticket.
- **Cotation illisible :** dès 10 h, elle ne bloque plus la décision. Ticket.
- **Plus de 10 refus ou alertes en un passage :** ticket.
- **Cas témoin :** un petit cas inventé est gelé avec le code (`lecteur/temoin.py`) et rejoué à chaque réparation.
- **Reste pour le plan 3 :** le juge vérifie l'âge de la dernière ligne du journal. Si GitHub ne lance plus rien, l'agent ne peut pas prévenir lui-même.
