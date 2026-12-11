# Scénario de soutenance — équipe de trois

Support de 12 diapositives ; 15 minutes au total puis 10 minutes de questions. Attributions proposées, à confirmer après revue réelle des membres. Les identités, classe, dates et URL du dépôt seront complétées à la fin.

| Temps | Responsable proposé | Contenu |
| --- | --- | --- |
| 0–4 min | Membre 1 | Besoin, données, séparation, modèles et gel ; expliquer l'apprentissage sur normales |
| 4–8 min | Membre 2 | Démonstration : image, catégorie estimée, score/carte, confirmation humaine et historique |
| 8–11 min | Membre 3 | Lots simulés, statistiques/alertes, Docker, tests et latence |
| 11–15 min | Membres 1–3 | Résultats réels, faux négatifs, limites et suite ; rappel de 68,2 % après amélioration historique ; objectif à 90 % manqué |

## Avant de présenter

Démarrer Docker avec la commande du README et vérifier `/api/health` : EXP01 actif pour le score, EXP02 pour la localisation, stockage prêt et quatre catégories chargées. Utiliser les trois fichiers du dossier `demo/` dans l'archive de livraison, ou retrouver les lignes `demo` du manifeste. Lire leur manifeste sans modifier les modèles. Ces exemples ne sont pas des données de production et ne prouvent pas une performance globale.

## Parcours de démonstration

1. Créer un lot nommé « Soutenance — simulation » (ajouter une date s'il existe déjà).
2. Charger une image normale, garder le mode automatique et confirmer la catégorie ; lire score et seuil sans parler de probabilité.
3. Charger un cas anormal ; comparer la localisation à l'image. Si le modèle le manque, présenter le faux négatif et le besoin de contrôle humain.
4. Sauvegarder une décision humaine avec un commentaire de démonstration ; type et gravité restent des évaluations de l'opérateur.
5. Ouvrir l'historique et ses révisions ; recharger la page pour montrer la persistance.
6. Montrer le tableau de bord : taux humain et taux modèle ont des dénominateurs distincts. L'absence d'alerte pour un petit lot vient du garde de minimum 10 cas/catégorie ; ne pas multiplier artificiellement des décisions pour fabriquer une preuve de qualité.
7. Montrer les matrices de confusion, puis le rapport de couverture et la mesure p95. Distinguer logiciel fonctionnel et modèle insuffisant.

## Questions à préparer

Pourquoi une méthode entraînée sur normales ? Pourquoi le test final n'a-t-il pas servi au réglage ? Pourquoi une AUROC pixel élevée coexiste-t-elle avec un faible rappel image ? Pourquoi la validation synthétique était-elle trompeuse ? Que mesure le taux de rejet ? Comment les révisions concurrentes sont-elles protégées ? Qu'est-ce qui manque pour une ligne réelle ?

## Limites et transparence

Les 799 cas finaux sont déjà consommés. Une amélioration exige de nouvelles données indépendantes, un protocole de validation de vrais défauts et une nouvelle réserve. Caméra, éclairage, sécurité multi-utilisateur, tri physique et catégories hors PCB1–PCB4 ne sont pas validés. Les lots sont simulés. Assistance IA utilisée pour code, expériences et brouillons ; chacun doit pouvoir expliquer sa partie et présenter ses propres contributions réelles.

## Clôture administrative

Renseigner les trois noms, classe, URL GitHub et dates ; réaliser des commits/revues réels, obtenir la validation enseignant et clarifier la limite du rapport. Effectuer l'installation sur une autre machine. Déposer tous les livrables 48 h avant l'échéance confirmée et consigner les points hebdomadaires effectivement réalisés, sans antidater.
