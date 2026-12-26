# Agent lecteur de résultats

Un modèle de langage ouvert et figé lit les communiqués de résultats trimestriels du S&P 500. Il les note avec une grille figée, puis les 10 mieux notés forment un portefeuille fictif.

**La question :** cette lecture apporte-t-elle quelque chose qu'un calcul simple ou le hasard n'apportent pas ?

Portefeuille fictif, pas un conseil d'investissement.

- [Spec](docs/superpowers/specs/2026-12-26-agent-lecteur-resultats-design.md)
- [Plan 1, jusqu'au gel](docs/superpowers/plans/2026-12-26-agent-lecteur-plan-1-jusqu-au-gel.md)

## Tests

```bash
pip install -e ".[test]" -c contraintes.txt
pytest -q
```
