# Agent lecteur de résultats : spec

Rédigée le 26 décembre 2026. **Statut : validée par Brice le 26 décembre 2026, puis corrigée le 28 décembre avec le plan 2 (calendrier, répétition, égalités, retards, alertes).** Aucun code avant la validation du plan.

Repères : **[Brice]** = décidé par Brice. **[Proposé]** = choix de Claude, à corriger si besoin. Le reste vient du brief.

## 1. But

Un modèle de langage lit les communiqués de résultats trimestriels du S&P 500, les note avec une grille figée et les classe. Les 10 mieux notés forment un portefeuille fictif.

**La question : cette lecture apporte-t-elle quelque chose qu'un calcul simple ou le hasard n'apportent pas ?**

**Hors périmètre :** ordres réels, connexion à un courtier, conseil d'achat, entraînement d'un modèle, recherche sur le web par le modèle.

**Ce qui serait un échec, même si l'outil tourne :** une note inventée pour combler un trou, une citation fausse acceptée, une grille modifiée après avoir vu les résultats, ou un test sur le passé présenté comme une preuve.

## 2. La règle qui commande tout

Le modèle peut connaître, par son entraînement, ce qu'une action a fait après un ancien rapport. **Un test sur le passé ne prouve donc rien.** Seules comptent les décisions prises après le gel, sur des communiqués publiés après le gel.

**Figés et datés au gel**, avec leur empreinte : fichier du modèle, logiciel qui le fait tourner et ses réglages, consigne, grille, règle d'extraction du texte, liste des entreprises, dates de décision, règle de portefeuille, critères de verdict.

- Changer un de ces éléments crée une **nouvelle stratégie**, avec une nouvelle date de départ. L'ancienne reste visible.
- Réparer une panne technique est permis si les notes déjà données ne changent pas. La réparation est écrite dans le journal, avec sa date et son motif. **[Proposé]**

## 3. Décisions de cadrage

| Sujet | Choix | Écarté |
|---|---|---|
| Modèle **[Brice]** | ouvert, figé, 0 €, sur les machines gratuites de GitHub | API payante, Mac de 8 Go, agents Claude |
| Document **[Brice]** | le communiqué de résultats seul | extraits ou totalité des rapports 10-Q et 10-K |
| Entreprises **[Brice]** | tout le S&P 500 | 100 ou 200 tirées au sort |
| Grille **[Brice]** | 5 critères à poids égal | ton, note globale |
| Départ **[Brice, 28 décembre 2026]** | gel le 9 avril 2027 au plus tard, première décision le 28 mai | gel le 12 janvier et décision fin février, abandonnés après l'échec du lot 3 |
| Suivi **[Brice]** | le juge lit les positions | suivi séparé |
| Verdict **[Brice]** | deux verdicts séparés | un seul verdict |

Deux idées sont gardées pour plus tard, chacune comme une stratégie à part : « Claude du moment avec la même grille », et la lecture des risques dans les rapports officiels.

## 4. Entreprises et documents

- **Liste :** composition du S&P 500 au jour du gel, archivée avec sa source. Aucun ajout ensuite. Une entreprise rachetée ou retirée de la cote sort de la liste. **[Proposé]**
- **Une société, une ligne :** si elle a plusieurs classes d'actions, on garde celle que le juge retient. **[Proposé]**
- **Document :** la pièce jointe 99.1 du dernier 8-K portant la rubrique 2.02 (résultats). Si la 99.1 manque, la première pièce de type 99. Sinon, alerte. **[Proposé]**
- **Source :** SEC EDGAR, gratuit, avec la date et l'heure de dépôt. Un contact doit être déclaré.
- **Période :** pour chaque décision, le dernier communiqué déposé depuis la décision précédente. Pour la première, depuis le gel. **[Proposé]**
- **Longueur :** le texte est lu depuis le début, jusqu'à une limite fixée pendant les essais puis gelée. Un texte coupé est signalé. **[Proposé]**

## 5. La grille

Chaque critère reçoit une note de -2 à +2. **[Brice]**

| Critère | -2 | 0 | +2 |
|---|---|---|---|
| Prévisions de la direction | nettement abaissées | maintenues, ou non dit | nettement relevées |
| Demande à venir | ralentissement net annoncé | stable, ou non dit | accélération nette, commandes en forte hausse |
| Qualité du bénéfice | surtout dû à un gain exceptionnel, ou masqué par des ajustements | mélange, ou non dit | vient clairement de l'activité |
| Marges | baisse nette, cause durable | stables, ou non dit | hausse nette, cause durable |
| Mauvaises nouvelles | grave : dépréciation, litige ou perte de client importants | mineure, ou non dit | le texte annonce la fin d'un problème important |

-1 et +1 sont les cas intermédiaires. Les définitions exactes, avec un exemple pour chaque note, sont rédigées dans le plan et validées avant les essais.

- **Une citation par note :** au moins 5 mots, recopiés du communiqué. Seul « non dit » n'en demande pas.
- **Ce que la grille ne mesure pas, volontairement :** la croissance des ventes, déjà mesurée par le témoin sans LLM, et le ton, presque toujours optimiste.
- **Total :** somme des 5 notes, de -10 à +10.
- **Égalités :** le total utilise la moyenne des notes possibles, pondérée par la probabilité que le modèle donne à chacune. Un modèle qui hésite entre +1 et +2 obtient par exemple 1,6. Les totaux sont arrondis au centième. S'il reste une égalité, la plus grosse valeur en bourse passe devant, comme dans le juge. **[Brice, 28 décembre 2026]**

## 6. De la lecture à la note

1. Repérer les nouveaux communiqués, chaque nuit.
2. Extraire le texte et calculer son empreinte.
3. Une seule question au modèle par communiqué. Réponse dans un format imposé : cinq notes, cinq citations, cinq justifications courtes.
4. **Vérifier que chaque citation figure dans le texte.** Seuls les espaces, les guillemets et les tirets peuvent différer.
5. Si une citation est fausse : une seule nouvelle lecture, avec un second ordre des critères, lui aussi gelé. Si elle échoue encore, l'entreprise est écartée pour la saison, avec une alerte. **[Proposé]**
6. Archiver, sans jamais réécrire : lien SEC, date de dépôt, empreinte du texte, consigne, réponse brute, notes, citations.

Le communiqué complet n'est pas copié dans le dépôt public. L'empreinte permet de vérifier que le texte de la SEC n'a pas changé. **[Proposé]**

Le texte d'un communiqué est une donnée, jamais une consigne. Le modèle n'a accès ni au web, ni à des outils.

## 7. Le portefeuille

- **Décisions :** dernier jour de bourse de février, mai, août et novembre. Première : 28 mai 2027. Douzième : 28 février 2030. **[Brice, 28 décembre 2026]**
- **Date limite :** communiqués déposés au plus tard la veille de ce jour. **[Proposé]**
- **Exécution :** à la clôture du jour de décision, comme dans le juge. Le brief proposait la clôture suivante. L'information du jour même reste exclue dans les deux cas. **[Proposé]**
- **Preuve de date :** les positions sont publiées sur GitHub avant cette clôture. L'heure limite est 15 h 30, heure de New York. Si elles arrivent plus tard, elles s'appliquent à la clôture suivante, avec une alerte. Si rien n'est publié avant 15 h 30 le lendemain de bourse, la saison est « manquée » : les positions ne changent pas, et à la première décision le portefeuille reste en S&P 500. **[Brice, 28 décembre 2026]**
- **Contenu :** les 10 meilleurs totaux, 10 % chacun, sans règle de maintien. **[Proposé]** pour le maintien.
- **Trop peu de notes :** sous 300 entreprises notées, les anciennes positions sont conservées, avec une alerte. À la première décision, le portefeuille reste alors en S&P 500. **[Proposé]**
- **Fichier de positions :** `date_decision, ticker, poids`. La date est celle de la clôture où la position s'applique. Aucune ligne pour une décision : rien ne change. Le portefeuille en S&P 500 s'écrit `SP500`. C'est le seul fichier utilisé pour calculer le portefeuille. Un second fichier publie toutes les notes de la saison, pour la mesure sur les 500.

## 8. Les essais avant le gel

Les communiqués d'essai viennent de la saison de novembre 2026. Ils servent à régler le code et la consigne, jamais à mesurer une performance.

**Seuils fixés le 26 décembre 2026, avant tout essai [Brice] :**

| Essai | Réussi si |
|---|---|
| Citations | au moins 95 % sont exactes à la première lecture |
| Stabilité : 20 rapports, lus 5 fois avec un ordre des critères différent | corrélation moyenne de rang entre deux lectures d'au moins 0,8 |
| Accord avec Brice : 10 rapports | même sens au moins 8 fois sur 10 |

- **Même sens :** totaux tous deux au-dessus de +1, tous deux sous -1, ou tous deux entre les deux. **[Proposé]**
- **Changement du 26 décembre 2026, demandé par Brice avant de voir le moindre résultat :** pour le lot 1, Claude note les 10 rapports à sa place. Le seuil ne change pas. Ce contrôle est plus faible : une IA en juge une autre, et elles peuvent partager les mêmes erreurs.
- Brice note ses 10 rapports **avant** de voir les notes du modèle.
- Les 20 rapports sont tirés au sort avec une graine fixe. Les 10 premiers sont ceux de Brice. **[Proposé]**
- Si la consigne est corrigée après un échec, l'essai suivant utilise **20 nouveaux rapports**. Sinon, on réglerait la grille sur les réponses déjà vues. Pour l'accord avec Brice, cela lui demande de noter 10 nouveaux rapports. **[Proposé]**

**Résultat du lot 1 (26 décembre 2026) : aucun modèle retenu.** Citations exactes 79 % (Gemma) et 47 % (Qwen), stabilité 0,90 et 0,83, accord 5 et 6 sur 10.

**Changements faits après le lot 1 et avant le lot 2, Brice ayant laissé Claude décider :**

- **Accord :** « même sens au moins 8 fois sur 10 » est remplacé par une corrélation de rang d'au moins 0,8 avec les 10 totaux du correcteur. L'ancienne règle séparait -1,00 (neutre) de -1,03 (négatif), alors que l'agent ne se sert que du classement. **Ce changement a été décidé après avoir vu les résultats, et les deux modèles auraient atteint ce seuil au lot 1** (0,87 et 0,90). Seul le lot 2, sur d'autres entreprises, compte. L'ancien compte reste affiché.
- **Consigne :** un seul passage continu, de 5 à 40 mots. La grille ne change pas.
- **Format :** la limite de 400 caractères par citation forçait le modèle à finir par un mot au hasard. Après une première mise au point (82 % de citations exactes, surtout des fautes de copie), le format n'autorise plus que des passages qui existent mot à mot dans le texte. Le modèle choisit un passage, il ne peut plus le déformer.
- **Conséquence :** une citation est maintenant exacte par construction. L'essai « citations exactes » ne mesure donc plus grand-chose, même si le contrôle reste en place. **Il est remplacé par un essai de pertinence :** sur les 10 communiqués notés par le correcteur, au moins 90 % des citations doivent justifier la note donnée. Le correcteur les juge après avoir enregistré ses propres notes.
- **Texte :** les symboles « $ », « ) » et « % » rejoignent leur nombre, les puces et les appels de note disparaissent.
- **Deux précisions dans la consigne**, après la deuxième mise au point. Une hausse ou une baisse annoncée sans chiffre vaut +1 ou -1, pas +2 ou -2 : la même annonce recevait 0, +1 ou +2 selon l'entreprise. Les chiffres de toute l'entreprise passent avant ceux d'une branche.
- **Modèle :** Gemma seul. Qwen était trop loin du seuil des citations.
- La consigne est mise au point sur les 20 communiqués du lot 1, déjà vus. Ils ne comptent plus comme essai.

**Résultat du lot 2 (27 décembre 2026) : Gemma n'est pas retenu.** Stabilité 0,87, classement 0,94, mais 60 % seulement de citations pertinentes pour 90 % demandés. Le classement tenait en partie à la chance : 0,64 à 0,77 avec les autres ordres.

**Lot 3, accepté par Brice le 27 décembre : ce sera le dernier.** S'il échoue, le départ passe à fin mai, avec les communiqués de la saison suivante. Aucun seuil ne change. Avant ce lot :

- **Choix du document :** le dernier dépôt de la période qui contient de vrais résultats trimestriels, et non plus le dernier dépôt. Pour Expeditors, l'ancienne règle prenait une présentation aux investisseurs. Sur 500 entreprises, une seule est perdue (Apollo).
- **Réflexion :** le modèle peut réfléchir par écrit avant de répondre. Sa réflexion est archivée.
- **Consigne :** la façon d'appliquer chaque critère est précisée. La grille ne change pas.
- **Texte lu :** 10 000 jetons au lieu de 8 000.
- **Second candidat :** gpt-oss-20b, licence Apache 2.0, 13 minutes par communiqué. La date du jour que ce modèle reçoit est figée.
- Les réglages se font sur les 20 communiqués déjà notés des lots 1 et 2.
- **Cas que la grille ne prévoyait pas :** si le bénéfice officiel et le bénéfice ajusté baissent tous les deux, sans élément exceptionnel, la note « qualité du bénéfice » est -1. Une charge de restructuration, même petite, vaut -1 en « mauvaises nouvelles », comme dans l'exemple de la grille.
- **gpt-oss-20b écarté** après la quatrième mise au point : corrélation de 0,70 avec les notes de référence, contre 0,87 pour Gemma.
- **Brouillon imposé :** à la cinquième mise au point, la réflexion libre était coupée pour les 20 communiqués, avant d'avoir traité tous les critères, et environ 84 % des citations étaient pertinentes. Elle est remplacée par un brouillon court au format imposé : pour chaque critère, les chiffres, la note et le passage.
- **La sixième mise au point est la dernière.** Si la pertinence ne dépasse pas nettement 90 %, Brice choisit entre lancer le lot 3 quand même et partir fin mai.
- **Résultat de la sixième mise au point (27 décembre 2026) :** le brouillon est complet pour les 20 communiqués et la lecture descend à 30 minutes. Les deux ordres s'accordent mieux (0,97), mais environ 83 % seulement des citations sont pertinentes, et le classement recule à 0,79 (0,88 à la cinquième). Claude conseille de reporter à fin mai. **Brice choisit de lancer le lot 3 quand même (27 décembre).**
- **Version envoyée au lot 3 : la cinquième**, sans aucune retouche. À pertinence égale, son classement (0,88) dépasse le seuil, pas celui de la sixième (0,79). Ce choix est écrit avant le tirage du lot 3.

**Résultat du lot 3 (28 décembre 2026) : Gemma n'est pas retenu, le départ passe à fin mai 2027.** Citations exactes 99,8 %, stabilité 0,96, classement 0,96 (0,84 à 0,95 avec les autres ordres), mais 84 % de citations pertinentes pour 90 % demandés.

- 8 citations sur 50 ne justifient pas leur note : deux en-têtes de tableau sans chiffre (Federal Realty, EQT), trois lignes qui ne montrent pas la bonne comparaison (neuf mois pour Fortinet, une seule branche pour Keysight, trois trimestres de 2026 pour Pentair), un bénéfice en dollars cité pour une marge (EQT), et deux « NON DIT » faux (demande chez Dow, restructuration chez Pentair).
- Deux de ces jugements sont discutables (prévisions d'EQT, bénéfice de Pentair). En les acceptant, on arrive à 88 % : le résultat ne change pas.
- **Limite :** Claude a donné à la fois les notes de référence et le jugement de pertinence. Aucune personne n'a vérifié ce jugement.
- Les seuils ne changent pas après coup, et il n'y a pas de lot 4 cette saison.

**Après le lot 3 : mieux choisir les citations.** La grille et les seuils ne changent pas.

- **Passages permis par critère** (`lecteur/reperes.py`) : une citation doit parler du critère et contenir les chiffres nécessaires. Un en-tête, un EBITDA cité pour une marge ou un tableau de neuf mois ne sont plus possibles. Sur les 80 citations déjà jugées des lots 2 et 3, la règle garde 55 bonnes sur 58 et écarte 13 mauvaises sur 22.
- **Liste montrée au modèle :** les premières lignes trouvées pour chaque critère, pour éviter les « NON DIT » faux.
- **Brouillon imposé** de la sixième mise au point : complet et plus rapide.
- **« NON DIT » interdit** quand un passage parle clairement de la demande, ou qu'une rangée de tableau donne une restructuration ou une dépréciation du trimestre.
- **Mise au point 7 (28 décembre 2026), sur les 30 communiqués notés des lots 1 à 3 :** 130 citations pertinentes sur 150, soit 87 % (90 % sur le lot 2, contre 60 % avant ; 86 % sur le lot 3, contre 84 %). Classement 0,86, accord entre les deux ordres 0,97, 36 minutes par communiqué. Les règles ont ensuite été resserrées.
- **Mise au point 8 (28 décembre 2026), avec un contrôle sur 18 communiqués jamais lus :** 73 citations pertinentes sur 90, soit 81 %, contre 93 à 95 % sur les 30 communiqués déjà vus (quatre « NON DIT » non revérifiés). Les réglages collaient donc trop aux textes connus. Classement 0,86, citations exactes 100 %, 36 minutes par communiqué. Les 17 erreurs : 6 sur la demande, 6 sur les mauvaises nouvelles, 2 sur le bénéfice, 2 sur les marges, 1 sur les prévisions. Les règles ont été corrigées, et la mesure suivante se fait sur d'autres communiqués jamais lus.
- **Mise au point 9 (28 décembre 2026), sur 20 autres communiqués jamais lus :** 87 citations pertinentes sur 100. Classement 0,85 sur les 30 communiqués notés, citations exactes 100 %, 34 minutes par communiqué. Les 13 erreurs : 7 sur la demande, 3 sur les mauvaises nouvelles, 2 sur les marges, 1 sur les prévisions. Règles corrigées, nouveau contrôle sur les entreprises suivantes.
- **Mise au point 10 (28 décembre 2026), sur 20 autres communiqués jamais lus :** 85 citations vérifiées sur 100, dont 72 pertinentes, soit 85 %. Les 15 autres sont des « NON DIT » non vérifiés dans le texte. Au mieux 87 sur 100 : aucun progrès sur la mise au point 9. Classement 0,85, citations exactes 100 %. Les nouvelles erreurs ne ressemblent pas aux anciennes : ajouter des mots-clés ne suffit plus. À corriger aussi : le communiqué de Booking arrive en un seul bloc, sans lignes de tableau.
- **Seconde question (accord de Brice, 29 décembre 2026)** (`lecteur/relecture.py`) : Gemma relit chaque citation, dit si elle prouve le fait, et sinon choisit un autre passage du communiqué ou répond « non dit ». La note ne change que dans ce dernier cas. Deux versions essayées sur 87 lectures déjà faites. La première laissait tout changer et abîmait presque autant de citations qu'elle n'en corrigeait. La deuxième aussi, mais les dégâts venaient surtout des marges et des « non dit » : la version retenue ne relit donc que les prévisions, la demande, le bénéfice et les mauvaises nouvelles déjà cités. Environ 6 minutes de plus par communiqué.
- **Mise au point 11 (29 décembre 2026), seconde question intégrée, sur 20 communiqués jamais lus :** 88 citations pertinentes sur 100, toutes vérifiées, « NON DIT » compris. Quand Gemma cite un passage, il est bon 75 fois sur 77 ; 10 des 12 erreurs sont des « NON DIT » alors que le texte en parle, surtout pour des frais d'acquisition. Classement 0,84, 41 minutes par communiqué (57 au plus).
- **Corrections pour la mise au point 12 :** « NON DIT » impose la note neutre dès la première réponse ; la relecture ne peut plus répondre « non dit » si un autre passage est sans ambiguïté (sauf pour la demande) ; dividendes exclus ; frais de transaction et corrections de résultat défavorables ajoutés.
- **Mise au point 12 (30 décembre 2026), sur 20 autres communiqués jamais lus :** 61 citations pertinentes sur 70 passages cités (87 %) ; les 30 « NON DIT » ne sont pas vérifiés, donc 91 sur 100 au mieux. Pas de progrès sur la mise au point 11. Classement 0,82, citations exactes 100 %, 38 minutes par communiqué (58 au plus : la durée prévue par lecture passe de 55 à 65 minutes). Interdire « NON DIT » corrige des erreurs mais en crée d'autres, quand la seule preuve « claire » est une rangée vide ou un cumul : ces cas sont maintenant exclus.
- **Bilan des cinq contrôles :** de 81 à 88 %, sans progrès net depuis le deuxième. Les mises au point successives s'arrêtent là ; il reste 50 communiqués d'automne jamais lus.
- **Passages automatiques :** les quatre premiers ont tous eu lieu, avec 6 à 8 h 30 de retard. Retards signalés par beaucoup d'utilisateurs de GitHub depuis novembre 2026. Lancement de secours par Claude accepté par Brice le 29 décembre 2026 : le juge les 5, 6 et 7 janvier, l'agent chaque jour à partir du 11 janvier.
- **But à viser :** un lot juge 50 citations et en demande 45 bonnes. Avec un vrai taux de 87 %, il passe environ une fois sur trois ; à 90 %, 6 fois sur 10 ; à 95 %, presque toujours. Il faut donc viser 95 %.
- Ces règles ont été écrites en regardant les lots 2 et 3. Leur vraie mesure sera le lot 4, en mars, sur des communiqués jamais vus.

**Deux modèles essayés :** Qwen3.5-9B et Gemma 4 12B, tous deux sous licence Apache 2.0. On garde celui qui passe les trois essais avec la meilleure stabilité.

**Temps :** si un communiqué demande plus d'une heure en moyenne, on passe à 200 entreprises tirées au sort. **[Proposé]**

**Après l'échec du lot 3** **[Brice, 28 décembre 2026]**

- **Lots 4 et 5 en mars 2027, deux au plus,** sur des communiqués de l'hiver jamais lus, avec les mêmes seuils. Le lot 5 n'a lieu que si le lot 4 échoue. Réessayer sans limite finirait par réussir par chance.
- **Si les deux échouent :** gel le 9 juillet au plus tard et première décision le 31 août 2027. Toutes les dates avancent d'une saison.
- **Répétition générale** du 11 janvier au 26 février 2027, sur 150 entreprises tirées au sort. Elle ne compte pas, et ces entreprises sont exclues des lots 4 et 5.

## 9. Les témoins

1. **Le S&P 500.**
2. **1 000 portefeuilles de 10 actions** tirés au sort parmi les entreprises notées à cette décision, avec les mêmes dates, les mêmes frais et autant de remplacements que le vrai portefeuille.
3. **Le classement sans LLM** : le score « surprise sur les ventes » du juge, sans aucun changement, sur les mêmes entreprises notées. Les 10 meilleures, aux mêmes dates et avec les mêmes frais. Au 22 décembre 2026, ce score existe pour 481 des 500 plus grandes sociétés du juge. **[Proposé]**

Frais : 0,10 % de chaque montant échangé, comme les autres stratégies d'actions du juge.

## 10. Les verdicts

« Trop tôt » avant la fin de la 12e période, le 31 mai 2030. **[Brice, 28 décembre 2026]**

**La lecture est utile** si les deux conditions sont remplies **[Brice]** :

- la corrélation de rang entre les notes et les rendements jusqu'à la décision suivante est positive dans au moins 9 saisons sur 12. Le hasard seul y arrive dans 7,3 % des cas ;
- sa moyenne sur les 12 saisons dépasse celle du score sans LLM, calculée sur les mêmes entreprises.

**Le portefeuille est prometteur** s'il bat les trois témoins **[Brice]** : le S&P 500, au moins 900 des 1 000 tirages, et le portefeuille sans LLM.

- Sinon, l'affichage est « non démontré ». « Prometteur » n'est pas une preuve.
- Une saison sans décision valable ne compte pas comme réussie. Elle reste dans les 12. **[Proposé]**

## 11. Lien avec le juge

Le juge n'est pas modifié avant le gel. **[Brice]** L'ajout se fait au printemps 2027, sur une branche à part, fusionnée seulement avec l'accord de Brice.

**Ce que le juge doit apprendre à faire :** lire une stratégie extérieure, avec sa propre date de départ, ses tirages dans sa propre liste, son témoin sans LLM et ses deux verdicts.

**Protections**

- La lecture va dans un seul sens. Le juge, privé, lit le dépôt public. L'agent n'a aucun accès au juge.
- Fichier absent, incomplet ou incohérent : alerte dans le mail, et les 14 stratégies continuent.
- Un test vérifie que les chiffres des 14 stratégies restent identiques.
- Le juge garde une copie de ce qu'il a lu, avec son empreinte. Une position passée qui change est signalée.

## 12. Construction

**Approches examinées**

- **A. Tâches GitHub programmées, retenue :** chaque nuit, les nouveaux communiqués sont répartis sur 16 machines au plus, pour laisser de la place aux tâches du juge. Gratuit et sans Mac allumé.
- **B. Reprendre `ai-hedge-fund` :** des agents qui discutent entre eux coûtent plus de temps et rendent les notes moins stables.
- **C. Un script lancé sur le Mac :** 8 Go limitent la taille du modèle, et le Mac doit rester allumé.

| Partie | Rôle |
|---|---|
| Collecte | trouver les communiqués, extraire le texte |
| Lecture | faire tourner le modèle figé |
| Contrôle | vérifier le format et les citations |
| Classement | total, 10 meilleures, positions |
| Gel | empreintes, refus de tourner si un élément figé a changé |
| Journal | notes, positions, alertes, réparations, en ajout seul |

**Limites connues, à respecter**

- Machine gratuite d'un dépôt public : 4 processeurs, 16 Go de mémoire, 14 Go de disque, 6 heures par tâche, 20 tâches à la fois. Pas de carte graphique.
- GitHub arrête les tâches programmées d'un dépôt public après 60 jours sans activité. Le journal de chaque nuit suffit à l'éviter, même sans nouveau communiqué. **[Proposé]**
- Le fichier du modèle peut disparaître de Hugging Face. Une copie est gardée avec le projet, et son empreinte est vérifiée à chaque lancement. **[Proposé]**

**Sécurité :** le dépôt est public. Le contact SEC est un secret GitHub, jamais écrit dans le code, le journal ou les messages d'erreur. Aucun autre secret n'est nécessaire.

**Alerte grave :** un ticket s'ouvre dans le dépôt, et GitHub prévient Brice par mail. **[Brice, 28 décembre 2026]**

## 13. Résultat livré

- **Dans le dépôt public :** les notes, les citations, les positions et les alertes de chaque saison.
- **Dans le mail mensuel du juge :** une fiche pour l'agent, avec sa courbe, ses témoins, ses deux verdicts et le nombre d'entreprises notées ou écartées.

Mention obligatoire : « Portefeuille fictif, pas un conseil d'investissement. »

## 14. Étapes

| Étape | Date | Réussie si |
|---|---|---|
| 1 à 3. Collecte, lecture, essais | faits en décembre 2026 | lots 1 à 3 : aucun modèle retenu |
| 4. Automatisation | avant le 10 janvier 2027 | relancer deux fois ne change rien |
| 5. Répétition générale | 11 janvier au 26 février | 10 nuits de suite sans intervention, positions publiées avant 15 h 30 |
| 6. Essai final | mars, lots 4 puis 5 | les quatre seuils de la partie 8 sont atteints |
| 7. Gel | 9 avril au plus tard | toutes les empreintes sont enregistrées et publiées |
| 8. Branchement au juge | avant le 28 mai | les 14 stratégies sont inchangées, et un fichier faux n'arrête rien |
| 9. Première décision | 28 mai 2027 | positions publiées avant la clôture |

Calendrier validé avec le plan 2. **[Brice, 28 décembre 2026]**

## 15. À fournir par Brice

1. La création d'un dépôt GitHub **public** `agent-lecteur-resultats`, et l'accès pour la session qui construit.
2. Le secret `SEC_CONTACT` dans ce dépôt.
3. Son accord pour la fusion dans `main`, pour le gel, puis pour la fusion dans le juge.

## 16. Pas encore vérifié

- Le temps de lecture d'un communiqué sur une machine GitHub. Estimation : environ 6 minutes.
- La qualité de lecture des deux modèles sur ces textes.
- La part des entreprises dont le communiqué se trouve bien en pièce 99.1.
- L'accès à la SEC depuis GitHub. La session de travail, elle, n'y a pas accès.

## 17. Laissé au constructeur

Noms internes, format des fichiers, logiciel exact pour faire tourner le modèle, façon de répartir les lectures, organisation des tests.

## Sources consultées

- Machines GitHub : https://superci.dev/blog/github-actions-limits et https://docs.github.com/en/actions/reference/usage-limits-billing-and-administration
- Modèles : https://huggingface.co/unsloth/Qwen3.5-9B-GGUF et https://huggingface.co/unsloth/gemma-4-12b-it-GGUF
- Communiqués et rubrique 2.02 : https://sec-api.io/resources/form-8-k-item-2-02-exhibit-99-earnings-announcements-explained-how-to-get-the-data
- Spec du juge : dépôt `juge-de-strategies`, `docs/superpowers/specs/2026-12-25-juge-de-strategies-design.md`
