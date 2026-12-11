# Fiche de cadrage du contrôle qualité visuel des PCB

Version du 26 novembre 2026. Proposition à faire valider par l'enseignant.
Équipe de trois étudiants ; noms, classe et échéances à renseigner.

## Besoin et utilisateur

Un contrôleur qualité doit repérer les cartes électroniques présentant des défauts
visibles. L'application aide à localiser les zones suspectes et conserve une trace
des décisions pour suivre la qualité d'une série d'inspections.

Entrée : une image JPEG ou PNG d'un PCB des catégories VisA pcb1 à pcb4.
Sortie finale visée : score d'anomalie, carte de localisation, proposition
accepter / rejeter / contrôler manuellement. Le contrôleur valide la décision ;
aucune commande de machine ou de rejet physique n'est dans le périmètre.

## Périmètre du MVP

- Charger et valider une image, puis afficher son aperçu.
- Détecter et localiser une anomalie avec un modèle évalué.
- Présenter les cas incertains au contrôle manuel et enregistrer la validation.
- Composant supplémentaire pour l'équipe de trois : historique et suivi qualité
  par lots simulés, avec taux de défauts et alerte sur une hausse configurable.
- Exécuter l'interface et l'API conteneurisées en une commande.

Hors périmètre initial : caméra industrielle en direct, automate de tri,
diagnostic causal de l'usure d'un outil, certification industrielle et gravité
fondée sur des règles métier réelles. Les types fins et la gravité ne sont pas
promis avant analyse des annotations disponibles et définition d'un protocole.
Les identifiants de lots et leur ordre temporel seront explicitement simulés.

## Données

VisA, Amazon, CC BY 4.0. Sous-ensemble PCB : 4 416 images, dont 4 016 normales et
400 anormales. Le découpage officiel contient 3 614 normales pour l'entraînement
et 802 images de test. Sources et licence dans le README et `data/metadata/visa/`.
Les images brutes sont exclues de Git et de l'image Docker du squelette.

## Critères de réussite proposés

Ces objectifs restent à confirmer sur le matériel cible et avec l'enseignant.

| Critère | Objectif proposé | Preuve attendue |
| --- | --- | --- |
| Parcours utilisateur | Image valide acceptée ; résultat et validation humaine accessibles | Test de bout en bout |
| Robustesse des entrées | Fichiers vides, corrompus, trop volumineux ou non pris en charge rejetés | Tests automatisés |
| Rappel des anomalies | Au moins 90 % sur le test final réservé | Matrice de confusion, protocole figé |
| Faux rejets des normales | Au plus 10 % sur le même test | Mesure par catégorie et globale |
| Localisation | AUROC pixel mesurée et comparaison qualitative des erreurs | Rapport ; aucun seuil de succès fixé avant baseline |
| Latence | p95 inférieur à 2 s, concurrence 1, après préchauffage | 100 requêtes ; matériel et tailles précisés |
| Reproductibilité | `docker compose up --build -d --wait` démarre le service | Essai sur une seconde machine |
| Qualité logicielle | Tests unitaires/intégration ; couverture au moins 85 % du service | CI et rapports |

État au 11 décembre 2026 : EXP02 et localisation estimée intégrés ; décisions humaines auditées, type/gravité opérateur, lots simulés, statistiques et alertes disponibles. Le rappel final EXP02 (50,4 %) manque l'objectif proposé à 90 % ; les faux rejets globaux (7,25 %) et la latence p95 locale (109 ms) respectent leurs objectifs. Le contrôle humain reste obligatoire. Résultats détaillés dans le README et `reports/` ; seconde machine et validation enseignant en attente.

## Architecture

```mermaid
flowchart LR
    U[Contrôleur qualité] --> UI[Interface HTML et JavaScript]
    UI --> API[API FastAPI et validation des images]
    API --> V[Contrôles Pillow]
    API --> M[Références RGB + distribution de patchs ResNet18]
    API --> Q[SQLite : historique des inspections]
    Q --> H[Décisions humaines et historique des révisions]
    M --> L[Localisation estimée des anomalies]
    Q --> S[Lots simulés : statistiques et alertes]
    API --> J[Journaux structurés sans images]
```

Le même service fournit l'interface et l'API ; aucun besoin de Node ou de service
frontend séparé. Choix retenu pour un lancement simple. Streamlit reste une
alternative pour le tableau de bord, mais ajoute un service au parcours actuel.

## Organisation proposée

| Rôle à attribuer | Développement | Déploiement et preuves |
| --- | --- | --- |
| Membre 1 | Données, baseline, modèle et évaluation | Artefact modèle, dépendances et protocole |
| Membre 2 | API, validation et interface | Tests de bout en bout et documentation des routes |
| Membre 3 | Historique et suivi qualité | Docker, CI et essais sur la cible |

Chaque membre écrit des tests, explique son code et relit une PR d'un autre.
Le travail préparé avec l'assistant doit être relu et compris avant attribution ;
aucun commit ni contribution humaine n'est inventé.

## Jalons

1. L1 : cadrage, données vérifiées, squelette exécutable et démo de trois minutes.
2. L2 : MVP mesuré, comparaison de modèles, trois cas de démonstration réservés.
3. L3 : modèle figé, test final, suivi qualité, conteneur, soutenance et rapport.

Dates de suivi et de soutenance à renseigner. Tous les livrables sont à déposer
48 heures avant la soutenance. Rapport prévu sur six pages : la grille indique
aussi trente pages dans sa synthèse ; demander clarification à l'enseignant.
Tout changement par rapport au cadrage validé doit être approuvé par lui.

## Références pédagogiques

Grille d'évaluation fournie par A. Larhlimi, notamment pages 3, 5 à 9 et 12.
Modèle fourni `Journal_Avancement_Projet_IA.md`.


État 1.1 au 11 décembre : décision image EXP01, carte EXP02 séparée. Exactitude historique 79,35 % contre 71,59 %, rappel 68,17 % contre 50,38 %, faux rejets 9,5 %. EXP03 plus lourd non retenu après comparaison historique. Aucun nouveau test indépendant ; contrôle humain toujours requis. Preuves dans reports/accuracy_improvement.json.
