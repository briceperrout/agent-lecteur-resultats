# Agent lecteur de résultats

Un modèle de langage ouvert et figé lit les communiqués de résultats trimestriels du S&P 500. Il les note avec une grille figée, puis les 10 mieux notés forment un portefeuille fictif.

**La question :** cette lecture apporte-t-elle quelque chose qu'un calcul simple ou le hasard n'apportent pas ?

Portefeuille fictif, pas un conseil d'investissement.

- [Spec](docs/superpowers/specs/2026-12-26-agent-lecteur-resultats-design.md)
- [Plan 1, jusqu'au gel](docs/superpowers/plans/2026-12-26-agent-lecteur-plan-1-jusqu-au-gel.md)
- [Plan 2, chaque nuit puis la décision](docs/superpowers/plans/2026-12-28-agent-lecteur-plan-2-chaque-nuit.md)

## Premières mesures (26 décembre 2026)

- **Collecte :** 491 communiqués trouvés pour 500 entreprises, du 31 août au 29 novembre 2026. 490 textes lisibles, 6 000 mots environ au milieu de la liste. Liste d'essai : `datasets/s-and-p-500-companies`, commit `328d403`.
- **Machines :** huit lectures d'Apple et de Caterpillar, sur trois processeurs différents. Avec les mêmes instructions de calcul, les réponses sont identiques au caractère près. Avec d'autres, elles changent : pour Apple, le total de Gemma passe de 0,72 à 1,61. Toutes les machines utilisent donc les mêmes (`processeur: haswell` dans `llama.yaml`).
- **Longueur :** sur 147 communiqués, la moitié dépasse 11 300 jetons, surtout à cause des tableaux de fin. La partie rédigée, avant les états financiers, tient dans la limite de 8 000 jetons pour environ 95 % d'entre eux. Un texte coupé est signalé.
- **Temps par communiqué avec ce réglage :** 5 à 12 minutes avec Qwen, 14 à 27 minutes avec Gemma.

## Conduite d'un essai

1. Pousser le code sur la branche `lancer/essais-1`. Les lectures arrivent sur la branche `resultats/lot-1`. Pour un lot 2, le dossier `essais/lot-1` doit déjà être dans le code.
2. Le correcteur remplit `feuille_brice.csv` sans ouvrir les lectures. Elle est enregistrée dans un commit, sous son nom : `notes_brice.csv` ou `notes_claude.csv`.
3. `python -m lecteur mesurer --lot 1`
4. Si un modèle est retenu : `liste`, puis `geler`, puis la branche `lancer/gel` pour garder une copie du modèle.

Une fois les règles gelées, `python -m lecteur verifier` signale tout changement, et une lecture officielle refuse de tourner. Corriger le code demande `reparer`, qui refait les cent lectures d'essai et refuse si une note change.

## Passage de nuit

`.github/workflows/nuit.yml` cherche les nouveaux communiqués, les lit sur 16 machines au plus, puis archive les notes. Les jours de décision, il publie aussi les positions. Tant que les règles ne sont pas gelées, il ne fait que la répétition générale, dans `repetition/`. Ensuite, il écrit dans `resultats/`.

| Fichier | Contenu |
|---|---|
| `positions.csv` | `date_decision,ticker,poids`. Aucune ligne pour une décision : rien ne change. `SP500` : portefeuille en indice |
| `decisions.jsonl` | une ligne par décision : heure de publication, état, nombre d'entreprises notées |
| `journal.jsonl` | une ligne par passage |
| `saisons/<décision>/notes.csv` | toutes les entreprises notées, classées |
| `saisons/<décision>/lectures.jsonl`, `refus.jsonl`, `arrets.jsonl` | chaque lecture avec ses citations, chaque refus avec son motif, chaque arrêt du modèle |

Une ligne publiée ne change jamais : chaque passage compare les archives au dernier commit, et chaque décision à l'empreinte inscrite ce jour-là. Un problème grave ouvre un ticket. Tout est sans effet si on relance un passage, sauf une ligne de plus dans le journal.

## Tests

```bash
pip install -e ".[test]" -c contraintes.txt
pytest -q
```
