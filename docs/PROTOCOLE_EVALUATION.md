# Protocole des premières expériences PCB

## Découpage sans fuite

Le fichier officiel `data/metadata/visa/pcb_manifest.csv` reste inchangé.
Exécuter `python scripts/split_pcb.py` pour produire un découpage de projet
reproductible (graine 42) et afficher ses effectifs dans le terminal.

- Entraînement : normales du train officiel, moins les normales de validation.
- Validation : 10 % des normales de chaque catégorie du train officiel.
- Démonstration L2 : trois images choisies aléatoirement dans le test officiel,
  isolées avant tout examen et exclues du test final de projet.
- Test final de projet : les 799 autres images du test officiel, gardées à part.

Ce protocole adapte le benchmark officiel pour répondre à la démonstration L2.
Il doit être cité comme découpage de projet, pas comme résultat sur les 802 cas
du benchmark officiel complet. Ne pas choisir de modèle ou de seuil avec les
images de test ou les trois images de démonstration.

La validation ne contient pas de défauts : elle permet de calibrer le taux de
fausses alertes, pas d'estimer le rappel des anomalies. Pour comparer les modèles
avant L3, utiliser des anomalies synthétiques sur une partie de la validation,
en conservant les originales ; cette comparaison ne prouve pas la performance
sur des défauts réels. Documenter les transformations et leur graine. Une autre
stratégie avec défauts réels de développement exigerait un découpage distinct
et documenté avant les expériences, sans reprendre le test final.

## Expériences prévues

| Expérience | Méthode | Choix et mesures |
| --- | --- | --- |
| EXP-01 | Référence simple : distance à des images normales redimensionnées | Fixer taille et normalisation ; estimer seuil sur normales de validation |
| EXP-02 | Caractéristiques visuelles préentraînées et voisins de patchs | Comparer au même protocole ; documenter poids, licence, matériel et mémoire |

EXP-01 est implémenté dans `app/baseline.py` et `scripts/train_baseline.py` :
références normales par catégorie, RGB 32 × 32, distance quadratique moyenne à
l'image normale la plus proche. Commande : `python -m scripts.train_baseline`.
L'artefact et les résultats de calibration sont dans `models/exp01/`.
EXP-02 reste à implémenter. L'API charge désormais les banques disponibles au
démarrage et retourne le score et le seuil pour la catégorie renseignée. Si une
banque manque, la réponse indique explicitement l'absence de prédiction.
Les prétraitements et références doivent être ajustés uniquement sur le train.
Seuil EXP-01 : quantile 95 % (`higher`) des scores sur normales de validation,
avec anomalie si le score dépasse strictement ce seuil, fixé avant
l'évaluation finale. Avec seulement des normales, la sélection d'un modèle reste
limitée ; consigner cette limite plutôt que prétendre optimiser le rappel réel.

Le taux de fausses alertes sur ces mêmes images est une mesure de calibration,
pas une estimation indépendante. Les images de démonstration et du test final
ne sont pas ouvertes par la commande d'entraînement. Le fichier `model.json`
enregistre les hashes du manifeste, du code, des artefacts et des images
effectivement consommées, ainsi que les versions, la commande, le matériel et
les durées. `calibration.csv` conserve les scores individuels.

### Identification automatique des catégories

L'application estime maintenant la catégorie en comparant l'image aux références
normales des quatre catégories et en choisissant la distance RGB MSE minimale.
Le seuil d'anomalie reste celui de la catégorie choisie ; aucun seuil d'anomalie
n'est utilisé pour choisir la catégorie. La sélection manuelle reste disponible.

Sur les 360 images normales de validation, les 360 catégories sont correctement
identifiées, soit 90/90 pour chaque catégorie. Résultat, matrice de confusion et
empreintes dans `models/exp01/category_validation.json` ; méthode dans
`app/categorization.py`. Pour reproduire cette mesure, charger les quatre banques,
parcourir exclusivement les lignes `validation` du manifeste, appeler
`identify_and_score` et comparer la catégorie retournée à `object`.

Cette mesure concerne les normales des quatre catégories connues ; elle ne prouve
ni la reconnaissance des catégories sur défauts réels, ni le rejet d'objets
inconnus. La validation a déjà servi à calibrer les seuils d'anomalie. Les jeux
de démonstration et de test final restent réservés. Toute décision exige encore
un contrôle humain, notamment la confirmation de la catégorie estimée.

### Calibration EXP-01 du 11 décembre 2026

| Catégorie | Références normales | Normales de validation | Seuil MSE | Alertes sur calibration |
| --- | --- | --- | --- | --- |
| pcb1 | 814 | 90 | 0,00114857 | 4 / 90 |
| pcb2 | 811 | 90 | 0,00089659 | 4 / 90 |
| pcb3 | 815 | 90 | 0,00090098 | 4 / 90 |
| pcb4 | 814 | 90 | 0,00079738 | 4 / 90 |

Au total : 16 / 360, soit 4,44 % d'alertes sur les images utilisées pour calibrer
les seuils. Ces chiffres ne mesurent pas le rappel sur des défauts réels et ne
valident pas les objectifs finaux. L'artefact conserve les seuils à pleine
précision ; ceux du tableau sont arrondis pour la lecture.

## Mesures à enregistrer

Rappel des défauts, précision, F1, taux de faux rejets, AUROC image, matrice de
confusion, AUROC pixel si cartes disponibles, résultats par catégorie et exemples
d'erreurs. Pour la latence : modèle chargé, préchauffage, 100 requêtes, concurrence
1, p50/p95, erreurs, matériel et tailles d'image. Le temps de validation actuel
ne représente pas un temps d'inférence.

Chaque expérience consigne date, version du code, hash des données, découpage,
graine, paramètres, matériel, durée et décision. L'évaluation finale n'a pas encore
été réalisée ; les objectifs du cadrage ne sont pas des résultats.

## Bilan figé du 11 décembre 2026

Le test final a maintenant été consommé une fois sur 799 images réelles, après sélection d'EXP02 sur validation normale + anomalies synthétiques déterministes. `reports/freeze.json` fixe les empreintes. Les trois images de démonstration sont exclues. Ne plus utiliser ce test pour régler les seuils ou choisir des variantes ; prévoir une nouvelle réserve indépendante.

EXP02 est une adaptation de PaDiM : ResNet18 ImageNet1K_V1 gelé, image 224 × 224, cartes 28 × 28 issues des trois premiers blocs, 64 dimensions choisies avec graine 42 parmi 448, distribution gaussienne par position et covariance régularisée (0,05). Score image : moyenne des huit valeurs de carte les plus fortes. Seuil image : quantile 95 % des normales de validation ; seuil pixel : quantile 99,5 %. Dépassement strict. La localisation est une estimation de différence visuelle, sans classe de défaut ni gravité validée.

La validation synthétique (360 normales + 360 perturbations fixes) donne un rappel de 93,9 % pour EXP02 et 82,2 % pour EXP01. Cela ne prédit pas les défauts réels. Résultat final : rappel EXP02 50,4 % contre 68,2 %, faux rejets 7,25 % contre 9,5 %, AUROC image 0,806 contre 0,895. Objectif de rappel manqué. Les catégories réelles sont fournies pour cette comparaison ; ce n'est pas une mesure bout en bout de catégorie automatique + détection.

AUROC pixel EXP02 : 0,968 sur les scores et masques redimensionnés à 224 × 224, pas à pleine résolution. L'AUROC ne garantit pas la qualité de segmentation au seuil courant. Les quatre illustrations déterministes de `reports/error_examples.png` sont les premiers cas TP/TN/FP/FN dans l'ordre fixe des prédictions ; elles ne représentent pas une estimation statistique supplémentaire.

Le redimensionnement et les perturbations synthétiques insuffisamment représentatives sont des hypothèses de limitation, pas des causes prouvées. Les défauts réels PCB2/PCB3 sont fréquemment manqués ; rappel 27 %/23 %. Ne pas prétendre détecter automatiquement le type ou la gravité. Un contrôle humain reste obligatoire pour toute image.

Mesure applicative distincte : cinq préchauffages puis cent images normales de validation, HTTP local Docker CPU, concurrence 1, catégorie automatique et stockage inclus ; p95 109 ms. Les comptes de lots sont simulés et ne valident pas une dérive de ligne réelle.

## Révision 1.1 — décision après comparaison historique

Les résultats originaux et leurs seuils sont conservés. La version 1.1 déploie EXP01 pour la décision image : exactitude 79,35 %, rappel 68,17 %, faux rejets 9,5 % sur les 799 images déjà évaluées. EXP02 fournissait 71,59 %, 50,38 % et 7,25 %. Sa carte reste une aide visuelle séparée, identifiée par sa propre version ; elle n'explique pas le score RGB.

L'expérience EXP03 (448 × 448, 100 dimensions, maximum de carte) utilise les normales originales pour l'ajustement. 160 anciennes images finales constituent le développement ; 639 sont exclues de cette sélection puis comparées une fois. Le premier calibrage conservateur est documenté comme échec ; la sélection révisée utilise les 20 normales de développement par catégorie et les labels de développement. Sur les 639 cas, EXP03 n'égale pas EXP01 et dépasse 10 % de faux rejets ; il n'est pas déployé. Protocole, sélection et prédictions dans `reports/exp03_*`.

Toutes ces images étaient déjà connues de l'évaluation précédente. Les gains observés sont historiques et ne constituent pas une nouvelle estimation indépendante de généralisation. Aucun seuil EXP01/EXP02 n'est modifié à partir des résultats. Le rappel à 90 % reste non atteint ; une nouvelle réserve et une validation représentative de vrais défauts sont nécessaires.
