# Agent lecteur de résultats

Un modèle de langage ouvert et figé lit les communiqués de résultats trimestriels du S&P 500. Il les note avec une grille figée, puis les 10 mieux notés forment un portefeuille fictif.

**La question :** cette lecture apporte-t-elle quelque chose qu'un calcul simple ou le hasard n'apportent pas ?

Portefeuille fictif, pas un conseil d'investissement.

- [Spec](docs/superpowers/specs/2026-12-26-agent-lecteur-resultats-design.md)
- [Plan 1, jusqu'au gel](docs/superpowers/plans/2026-12-26-agent-lecteur-plan-1-jusqu-au-gel.md)

## Premières mesures (26 décembre 2026)

- **Collecte :** 491 communiqués trouvés pour 500 entreprises, du 31 août au 29 novembre 2026. 490 textes lisibles, 6 000 mots environ au milieu de la liste. Liste d'essai : `datasets/s-and-p-500-companies`, commit `328d403`.
- **Machines :** huit lectures d'Apple et de Caterpillar, sur trois processeurs différents. À famille de calcul égale, les réponses sont identiques au caractère près.
- **Temps par communiqué :** 3 à 9 minutes avec Qwen, 5 à 10 minutes avec Gemma, en calcul automatique.

## Tests

```bash
pip install -e ".[test]" -c contraintes.txt
pytest -q
```
