# Journal d'avancement du projet de contrôle qualité visuel

## 1. Identification du projet

| Information | Valeur |
| --- | --- |
| Intitulé | Agent de contrôle qualité visuel des PCB |
| Groupe et classe | À renseigner ; trois étudiants |
| Membres | À renseigner |
| Enseignant | A. Larhlimi, d'après la grille ; à confirmer |
| Dépôt | [BdTaha/pcb-visual-quality-control](https://github.com/BdTaha/pcb-visual-quality-control) ; dépôt privé |
| Date de début / échéance | Données préparées le 20/11/2026 ; échéance à renseigner |
| Utilisateur cible | Contrôleur qualité |
| Problème | Aider le contrôleur qualité à repérer les défauts visibles sur des cartes électroniques. Centraliser les résultats pour suivre la qualité des inspections. |
| Fonction intelligente visée | Détection et localisation d'anomalies |
| Résultat attendu | Détection et localisation des anomalies ; proposition de décision soumise au contrôle humain ; historique et suivi qualité par lots simulés. Objectifs proposés : rappel ≥ 90 %, faux rejets ≤ 10 %, latence p95 < 2 s ; non encore mesurés. |

## 2. Entrée de suivi du 26 novembre 2026

- Période : préparation des données du 20/11 et squelette du 26/11/2026.
- Version : 0.1.0 ; référence de commit à ajouter après revue du groupe.
- État : L1 préparé localement ; conformité au calendrier non vérifiable sans dates.
- Objectif : données utilisables, cadrage et parcours interface/API exécutable.
- Résultat : squelette Docker exécuté localement, validation d'images et documents de cadrage disponibles.
- Écart : GitHub distant, membres, échéances et validation du cadrage restent à compléter.

### Synthèse de deux minutes

1. Terminé : données VisA vérifiées ; interface/API ; premier démarrage Docker.
2. Démontrable : soumettre une image et recevoir une validation avec contrôle manuel.
3. À résoudre : attribution des rôles et dates ; aucun modèle intégré actuellement.
4. Prochain livrable : baseline reproductible, comparaison et première localisation.

## Entrée de suivi du 27 novembre 2026

- **Période couverte :** du 20 au 27 novembre 2026.
- **Version présentée :** 0.1.0 ; dépôt local sur `main`, sans commit ni dépôt distant.
- **État général :** squelette fonctionnel localement ; calendrier à confirmer.
- **Objectif de la période :** préparer des données réelles et établir le parcours de soumission d'une image à l'application.
- **Résultat obtenu :** données et découpage disponibles ; interface HTML/CSS/JavaScript reliée à une API FastAPI ; validation des images et réponse structurée avec identifiant d'inspection.
- **Écart :** la détection IA et le suivi qualité restent à développer. La conformité au calendrier ne peut pas être établie avant réception des dates de suivi.

### Synthèse à présenter en deux minutes

1. **Nous avons terminé :** acquisition de VisA, sélection du sous-ensemble PCB et mise en place du squelette interface/API avec configuration Docker.
2. **Nous pouvons démontrer :** soumission d'une image PCB et réponse indiquant ses dimensions et la nécessité d'un contrôle manuel. Une soumission réelle a été vérifiée via l'API ; la démonstration complète depuis le navigateur reste à confirmer.
3. **Notre principal travail restant :** produire une baseline et intégrer un modèle ; aucun score de détection ou de localisation n'est encore disponible.
4. **Avant le prochain suivi :** exécuter une première expérience reproductible et documenter les mesures, puis préparer l'intégration au service.

Les volets ci-dessous décrivent l'état du projet au 27 novembre 2026.

## 3. Volet A du développement

| Élément | Statut | Résultat et preuve |
| --- | --- | --- |
| Besoin et cas d'usage | À vérifier | FICHE_CADRAGE.md, à faire valider |
| Architecture | En cours | Schéma du squelette et composants futurs dans le cadrage |
| Données | Validé | VisA, Amazon, licence CC BY 4.0 ; 10 821 images et masques référencés vérifiés. Sous-ensemble PCB : 4 416 images, dont 4 016 normales et 400 anormales. Source, licence et volumes : README et data/metadata/visa/validation.json |
| Préparation | En cours | Contrôle de lisibilité et doublons de chemins ; doublons de contenu et normalisation restent à traiter |
| Séparation | À vérifier | project_split.csv : 3 254 train, 360 validation, 3 démo, 799 test final |
| Modèle de référence | Non commencé | EXP-01 défini dans le protocole ; aucun score produit |
| Entraînement et comparaison | Non commencé | EXP-02 prévu |
| Évaluation et erreurs | Non commencé | Métriques et protocole définis, aucune performance IA annoncée |
| Sauvegarde du modèle | Non commencé | Aucun modèle disponible |
| API et validation | En cours | app/main.py : /api/health et /api/inspect ; schéma Pydantic ; vérification d'une soumission PCB réelle et du rejet d'un fichier invalide. Contrôles métier du modèle à intégrer |
| Interface et logique métier | En cours | Upload, aperçu, erreurs et contrôle manuel ; aucune décision IA |
| Tests et documentation | En cours | README, cadrage, protocole et instructions d'exécution disponibles ; contrôles mypy et Ruff réussis. Validation automatisée et couverture à établir |

### Expériences du modèle

EXP-01 et EXP-02 restent à exécuter. Les seuils ne seront pas réglés sur le test.
La validation ne contient que des normales ; elle ne permet pas de choisir selon
le rappel des défauts réels. Évaluation finale : non réalisée.

| Expérience | Données et découpage | Modèle prévu | Métrique de validation | Durée / matériel | Décision |
| --- | --- | --- | --- | --- | --- |
| EXP-01 | 3 254 normales train ; 360 normales validation | Distance à des références normales redimensionnées | Distribution des scores et taux de fausses alertes ; non mesurés | À mesurer | Établir une référence simple |
| EXP-02 | Même découpage et même protocole | Caractéristiques préentraînées et voisins de patchs | Même mesure ; non réalisée | À mesurer | Comparer qualité, temps et mémoire |

Le rappel et le taux de faux rejets correspondent aux défauts manqués et aux
pièces normales signalées à tort. Le test final de 799 images est réservé à
l'évaluation après fixation du modèle et des seuils ; trois autres images sont
isolées pour la démonstration. Paramètres, versions et commandes de chaque
expérience seront consignés. Aucun diagnostic de surapprentissage n'est encore
possible sans modèle entraîné et mesures comparables.

## 4. Volet B du déploiement et de l'exploitation

| Élément | Statut | Preuve et limite |
| --- | --- | --- |
| Cible | À vérifier | Docker Desktop local ; seconde machine à identifier |
| Environnement | Validé | Python 3.11, exigences figées, environnement .venv |
| Construction | Validé | Dockerfile et premier build local réussi le 26/11/2026 ; aucun essai sur une machine vierge |
| Configuration et secrets | Validé | Aucune clé nécessaire ; .env exclu de Git |
| Démarrage | À vérifier | Premier démarrage Docker sain constaté ; moteur Docker indisponible au dernier essai. Démarrage Python local et route de santé vérifiés |
| Réseau et accès | Validé | API locale sur 127.0.0.1:8000 ; non publiée |
| Bout en bout | À vérifier | Soumission réelle de PCB et rejet d'un fichier invalide vérifiés via l'API ; parcours interactif complet depuis le navigateur à confirmer |
| Performance en service | Non commencé | elapsed_ms mesure la validation, pas l'inférence ; pas de p95 |
| Surveillance | En cours | Route de santé, healthcheck Docker et logs structurés |
| Mise à jour et retour arrière | Non commencé | Arrêt documenté ; stratégie de version/repli à définir |

Procédure de démonstration : section « Three-minute demonstration » du README.
Une exécution locale ne prouve pas
l'installation sur une machine vierge, ni le succès de la CI GitHub distante.

**Démonstration disponible :** démarrer le service, ouvrir l'interface, sélectionner
un JPEG/PNG et soumettre l'image. Le résultat attendu est une réponse
`placeholder`, une décision `manual_review`, des dimensions et un score absent.
Ce comportement a été observé via l'API. Aucune détection automatique ni
validation humaine enregistrée n'est disponible à ce stade.

## 5. Sécurité et protection des données

Contrôles testés : types réels PNG/JPEG, décodage, 5 MiB maximum, 16 millions de
pixels, limite du corps HTTP, erreurs explicites, absence de noms de fichiers
dans les journaux d'inspection. Aucune image persistée. Conteneur non-root,
système de fichiers en lecture seule, port exposé uniquement sur localhost.

Authentification : non applicable au prototype strictement local, à réévaluer
avant accès multi-utilisateur. Actions de tri : absentes. Chaque image valide est
envoyée au contrôle manuel. Risque restant : usage erroné d'un résultat sans
modèle ; avertissement visible et scores absents. Tester les futurs garde-fous
de décision avant intégration du modèle.

## 6. Contributions individuelles

La répartition suivante est retenue pour les trois membres ; les noms restent
à renseigner. Les tâches attribuées ne constituent pas des contributions déjà
réalisées. Le squelette a été préparé avec l'assistant ; chaque membre doit
comprendre et pouvoir expliquer sa partie.

| Étudiant | Développement attribué | Déploiement attribué | Livrable et preuve personnelle attendus |
| --- | --- | --- | --- |
| Membre 1 — Données et modèle | Préparer les images PCB ; réaliser une baseline ; comparer un modèle plus performant ; évaluer détection et localisation | Sauvegarder le modèle et les prétraitements ; documenter les dépendances et le chargement | Commandes reproductibles, artefact modèle, métriques et exemples d'erreurs ; commits et PR à joindre |
| Membre 2 — API et interface | Intégrer le modèle à FastAPI ; afficher scores et zones suspectes ; gérer les erreurs ; ajouter la confirmation humaine | Vérifier le parcours complet et documenter les routes et leurs réponses | Démonstration upload → prédiction → visualisation → décision confirmée ; commits et PR à joindre |
| Membre 3 — Suivi qualité et déploiement | Enregistrer les inspections dans SQLite ; construire l'historique, les statistiques par lots simulés et les alertes | Maintenir Docker et la CI ; vérifier le démarrage et l'installation sur une seconde machine | Tableau de bord qualité, procédure de déploiement et preuves d'exécution ; commits et PR à joindre |

Chaque membre documente son travail, participe à la vérification de sa partie,
effectue ses propres commits et relit les PR d'un autre membre. Tous doivent
comprendre le parcours complet et préparer leur intervention à l'oral.
Le suivi qualité constitue le composant supplémentaire prévu pour l'équipe de trois.

## 7. Blocages et décisions

| Point | Décision ou suite |
| --- | --- |
| Dates, noms, dépôt distant | À fournir par le groupe |
| Longueur du rapport contradictoire | Prévoir six pages ; faire confirmer par l'enseignant |
| Taille de l'équipe | Trois membres ; suivi qualité comme composant additionnel proposé |
| Interface | HTML/JS servi par FastAPI pour limiter le nombre de services |
| Données L2/L3 | Séparer trois cas démo du test final ; documenter l'adaptation du benchmark |
| Moteur Docker indisponible au dernier contrôle | Démarrage Python local vérifié ; redémarrer Docker Desktop avant le prochain essai conteneurisé |

## 8. Plan du prochain suivi

| Priorité | Tâche observable | Responsable / échéance | Critère de réussite |
| --- | --- | --- | --- |
| 1 | Faire valider le cadrage ; renseigner noms et dates ; convenir des champs d'un enregistrement d'inspection | Les trois membres / avant les travaux d'intégration | Cadrage à jour et structure commune comprise par tous |
| 2 | Connecter le dépôt GitHub et ouvrir une première PR relue | Membre 3 pour la configuration ; tous pour les contributions / avant le prochain suivi | URL, revue croisée et CI réellement exécutée |
| 3 | Exécuter EXP-01 sur le découpage de projet | Membre 1 / avant le prochain suivi | Commande reproductible, paramètres et mesures de validation |
| 4 | Préparer le schéma de réponse du modèle et l'affichage du résultat | Membre 2 avec Membre 1 / avant le prochain suivi | Contrat API documenté ; absence de modèle et erreurs traitées explicitement |
| 5 | Implémenter le stockage d'une inspection dans SQLite | Membre 3 avec Membre 2 / avant le prochain suivi | Enregistrement et consultation d'une inspection sans confusion avec un résultat IA réel |
| 6 | Démontrer le squelette sur une autre machine | Membres 2 et 3 / date à fixer | Upload réussi après installation en une commande |

### Travail restant pour la version finale

- **IA — Membre 1 :** baseline, comparaison de modèles, localisation des défauts,
  modèle sauvegardé et résultats mesurés avec analyse des erreurs.
- **Application — Membre 2 :** intégration du modèle, visualisation des défauts
  et confirmation humaine des décisions.
- **Suivi qualité — Membre 3 :** historique SQLite, statistiques et alertes sur
  des lots explicitement simulés.
- **Vérification — Tous :** contrôles documentés des entrées et erreurs,
  validation automatisée et couverture attendues par la grille, mesures de
  latence et démonstration complète dans le navigateur.
- **Déploiement — Membre 3 avec Membre 2 :** démarrage Docker, installation sur
  une seconde machine et CI distante réussie.
- **GitHub — Tous :** dépôt distant, commits personnels réguliers et PR relues.
- **Remise — Tous :** cadrage approuvé, contributions documentées, rapport,
  diapositives et répétition de la soutenance ; dépôt des livrables 48 heures avant.
- **Informations à compléter — Tous :** noms, classe, dates des suivis et échéance finale.

## 9. Retour de l'enseignant

Non reçu. Ajouter observations, corrections, responsables et vérification à la
prochaine entrée. Conserver les entrées précédentes, ajouter une nouvelle date.

## 10. Vérification avant remise

- [x] Développement et déploiement distingués.
- [x] Résultats du squelette séparés des performances du modèle.
- [ ] Validation automatisée, couverture et preuves de démonstration à compléter avant remise.
- [ ] Membres, dates, version de commit et dépôt distant renseignés.
- [ ] Répartition et contributions individuelles vérifiées.
- [ ] Cadrage approuvé et dates des prochaines tâches fixées.
- [ ] Installation sur une seconde machine et CI distante vérifiées.
- [ ] Revue des preuves avant partage pour retirer toute donnée sensible.

## Entrée de suivi du 11 décembre 2026

- **Version présentée :** EXP-01 `exp01-rgb32-v1`, indépendante du service 0.1.0.
- **Objectif :** réaliser une première baseline reproductible de détection d'anomalies PCB.
- **Résultat obtenu :** banque de 3 254 images normales, prétraitement RGB 32 × 32,
  score de distance à la référence normale la plus proche et seuil propre à chaque
  catégorie, calibré au quantile 95 % de 360 images normales de validation.
- **Mesure observée :** 4 alertes sur 90 normales pour chaque catégorie, soit
  16 / 360 (4,44 %) sur la calibration. Cette mesure est calculée sur les mêmes
  images que les seuils ; elle ne constitue pas une estimation indépendante.
- **Preuves :** `app/baseline.py`, `scripts/train_baseline.py`,
  `models/exp01/model.json`, `models/exp01/calibration.csv` et les quatre banques
  de références `.npz`. Les métadonnées conservent les versions, paramètres,
  durées et empreintes des fichiers pour reproduire l'expérience.
- **Reproduction :** `python -m scripts.train_baseline --output models/exp01-reproduction`.
  Le programme refuse d'écraser un dossier déjà rempli.
- **Séparation des données :** uniquement les normales des découpages train et
  validation ont été utilisées ; les trois cas de démonstration et les 799 cas
  de test final restent réservés.
- **Limites :** aucun rappel sur défauts réels ni score de localisation mesuré ;
  sensibilité aux positions et à l'éclairage ; petits défauts susceptibles de
  disparaître au redimensionnement. La catégorie du PCB doit être renseignée.
- **Application :** la baseline est utilisable en ligne de commande. L'API reste
  en mode sans modèle ; aucun score de baseline n'est encore présenté dans l'interface.
- **Prochaines tâches :** Membre 1 compare une méthode plus robuste selon le même
  protocole ; Membre 2 prépare le chargement de la baseline dans l'API et l'affichage
  du score ; Membre 3 prépare le stockage des inspections et de la version du modèle.

Les objectifs de rappel, faux rejets sur un test indépendant et latence du service
restent à mesurer. Les noms des membres et les échéances sont toujours à compléter.

### Intégration de la baseline dans l'application — 11 décembre 2026

- **Version du service :** 0.2.0 ; modèle `exp01-rgb32-v1`.
- **Travail réalisé :** chargement des quatre banques au démarrage, vérification
  des empreintes des banques, sélection obligatoire de la catégorie PCB dans
  l'interface, calcul du score et affichage du seuil, de la version du modèle et
  de l'indicateur de dépassement. Les calculs du modèle sont exécutés hors de la
  boucle asynchrone de l'API.
- **Parcours démontré :** depuis le navigateur, sélection de PCB1 et envoi d'une
  image normale de validation ; score affiché 0,000710399, seuil 0,00114857,
  résultat sous le seuil et contrôle manuel obligatoire.
- **Vérifications :** scores API conformes aux modèles sauvegardés pour les quatre
  catégories ; résultats au-dessus et en dessous du seuil ; rejet des catégories
  absentes ou invalides et des fichiers invalides ; réponse sans prédiction en
  l'absence de modèle ; contrôles de typage, lint et dépendances réussis.
- **Déploiement :** service Python local vérifié ; montage des modèles en lecture
  seule ajouté à Docker Compose. La construction conteneurisée de cette version
  reste à vérifier, le moteur Docker étant indisponible au contrôle.
- **Preuves dans le dépôt :** `app/main.py`, `app/static/`, `compose.yaml` et les
  instructions d'utilisation du README. La démonstration utilise une image de
  validation ; aucun cas réservé de démonstration ou de test final n'est ouvert.
- **Limites :** score non probabiliste, catégorie déclarée par l'utilisateur,
  aucune localisation, aucun enregistrement d'inspection et aucune décision de
  conformité automatique. Un score sous le seuil ne prouve pas l'absence de défaut.
- **Étape suivante :** stockage SQLite des résultats et historique des inspections,
  puis confirmation humaine et suivi qualité. L'évaluation des défauts réels et
  la comparaison avec EXP-02 restent à réaliser.

### Stockage et historique des inspections — 11 décembre 2026

- **Version du service :** 0.3.0.
- **Travail réalisé :** sauvegarde des résultats valides dans SQLite avant la
  réponse de l'API ; consultation paginée, filtrage par catégorie et accès à une
  inspection par son identifiant. L'interface affiche l'historique et permet
  d'ouvrir les détails d'un résultat enregistré.
- **Données conservées :** identifiant, date UTC, catégorie, statut/version du
  modèle, score, seuil, indicateur de dépassement, décision de contrôle manuel,
  dimensions, format et temps de traitement. Aucune image ni nom de fichier
  d'origine n'est enregistré.
- **Vérifications réalisées :** enregistrement de deux inspections issues de
  normales de validation, récupération des mêmes identifiants après redémarrage,
  filtre par catégorie, pagination et rejet des paramètres invalides. Un fichier
  invalide n'ajoute aucun enregistrement.
- **Erreur de stockage :** une écriture empêchée par un verrou SQLite retourne
  HTTP 503 sans ajouter de résultat ; l'historique reste disponible après libération
  du verrou. Typage, lint et cohérence des dépendances vérifiés.
- **Démonstration navigateur :** ouverture d'un résultat sauvegardé, filtrage,
  état vide et mise à jour automatique de l'historique après une nouvelle
  soumission. Les trois inspections de démonstration locale sont conservées
  dans la base et ne constituent pas des données de production.
- **Preuves :** `app/storage.py`, routes `/api/inspections` et
  `/api/inspections/{inspection_id}` dans `app/main.py`, interface dans
  `app/static/` et base locale `data/runtime/inspections.sqlite3` exclue de Git.
- **Déploiement :** volume Docker persistant `inspection-data` prévu pour le
  répertoire de données ; modèles montés en lecture seule. Configuration Compose
  vérifiée ; exécution de cette version en conteneur à confirmer lorsque Docker
  Desktop est disponible.
- **Limites :** accès local uniquement, absence d'authentification multi-utilisateur,
  aucune confirmation humaine enregistrée, ni gestion de lots, statistiques ou
  alertes. Toute inspection conserve la décision `manual_review`.
- **Prochain livrable :** confirmer une décision humaine et l'enregistrer, puis
  construire le suivi qualité à partir de l'historique.

### Identification automatique de la catégorie PCB — 11 décembre 2026

- **Version du service :** 0.4.0.
- **Fonction ajoutée :** catégorie estimée automatiquement parmi PCB1–PCB4 par
  comparaison aux références normales ; la sélection manuelle reste possible.
  L'API utilise le mode automatique lorsque le champ catégorie est omis.
- **Résultat mesuré :** 360/360 catégories correctement identifiées sur les
  normales de validation (90 par catégorie). Cette mesure ne concerne pas la
  détection des défauts, les objets inconnus ou les conditions industrielles.
- **Preuves :** `app/categorization.py`, `models/exp01/category_validation.json`,
  routes d'inspection et interface. Les cas réservés de test final et de
  démonstration n'ont pas été ouverts.
- **Parcours navigateur vérifié :** envoi d'une normale de validation sans choisir
  de catégorie ; PCB1 estimé automatiquement, score affiché et résultat enregistré
  dans l'historique avec l'origine automatique.
- **Historique :** la catégorie retenue et son origine, automatique ou manuelle,
  sont enregistrées. Migration compatible avec les enregistrements existants,
  conservés et identifiés comme manuels.
- **Conditions :** les quatre banques doivent être chargées avec les mêmes
  versions et prétraitements pour le mode automatique. Sinon, l'application
  demande une sélection manuelle sans inventer de prédiction.
- **Limites :** estimation de la catégorie à confirmer par l'utilisateur ; le
  système peut confondre un objet inconnu avec l'une des catégories connues.
  Contrôle manuel toujours requis ; localisation et évaluation sur défauts
  réels restent à réaliser.

### Décisions humaines et historique des révisions — 11 décembre 2026

- **Version du service :** 0.5.0.
- **Fonction réalisée :** après soumission ou ouverture d'une inspection,
  l'utilisateur peut enregistrer « accepté », « rejeté » ou « contrôle complémentaire »
  avec un commentaire facultatif de 1 000 caractères maximum et une date UTC.
- **Séparation des résultats :** le score, le seuil et la recommandation du modèle
  ne sont pas modifiés par la décision humaine. Le tableau d'historique présente
  le résultat du modèle et la dernière décision humaine dans deux colonnes distinctes.
- **Traçabilité :** chaque enregistrement ajoute une révision dans
  `inspection_reviews` et actualise la décision courante dans une même transaction.
  Les révisions antérieures restent consultables, avec pagination.
- **Protection des mises à jour :** une version devenue obsolète est refusée
  avec HTTP 409 ; l'utilisateur doit rouvrir l'inspection. Les données invalides
  sont rejetées et un échec d'écriture ne modifie ni décision ni historique.
- **Vérifications :** les trois choix, les limites des commentaires, les conflits
  de version, les erreurs de stockage et la persistance après redémarrage ont été
  vérifiés. Depuis le navigateur, une décision a été enregistrée, puis son commentaire,
  sa date et les quatre révisions de démonstration ont été consultés.
- **Preuves :** routes POST/GET `/api/inspections/{inspection_id}/reviews`,
  `app/storage.py`, formulaire et historique dans `app/static/`. Typage, lint et
  cohérence des dépendances vérifiés.
- **Données de démonstration :** les décisions de vérification concernent une
  image normale de validation ; les commentaires les identifient comme des essais
  de fonctionnement, sans décision de production.
- **Limites :** application locale sans comptes d'inspecteurs authentifiés ;
  l'identité de l'auteur d'une décision n'est pas certifiée. Aucun automate de
  tri physique n'est commandé. Le modèle reste une baseline expérimentale.
- **Prochaine étape :** suivi qualité par lots simulés, statistiques des décisions
  humaines et des alertes du modèle, puis alertes sur une hausse des défauts.

## Bilan technique du 11 décembre 2026 — version 1.0.0

Cette entrée remplace les anciens états « à réaliser » pour les fonctionnalités ci-dessous ; les entrées précédentes restent un historique daté. Le travail préparé avec l'assistant doit être relu et compris par les trois étudiants.

- **IA :** EXP02, distribution de patchs ResNet18 préentraîné, ajustée sur 3 254 normales ; seuils calibrés sur 360 normales. Comparaison préalable avec EXP01 sur perturbations synthétiques, puis gel des modèles et seuils avant ouverture des 799 images finales. Les trois cas de démonstration restent distincts.
- **Résultat réel :** rappel EXP01 68,2 %, EXP02 50,4 % ; faux rejets 9,5 % et 7,25 %. EXP02 : AUROC image 0,806 ; AUROC pixel 0,968 sur grille 224 × 224. L'objectif proposé de rappel à 90 % est manqué. Aucun ajustement sur le test final ; un nouveau jeu indépendant est nécessaire pour une future amélioration.
- **Fonctions :** catégorie automatique PCB1–PCB4 avec correction manuelle, score, localisation estimée, historique SQLite, décisions humaines auditées, type et gravité saisis par l'opérateur. Lots explicitement simulés, statistiques par catégorie et alertes configurables avec garde de taille minimale.
- **Qualité logicielle :** 21 tests requis réussis ; couverture branches/instructions de 88,92 %, seuil de 85 %. Typage et lint vérifiés ; workflow CI prêt, exécution distante à confirmer après création du dépôt.
- **Déploiement :** construction et démarrage Docker CPU réussis ; service sain, modèle EXP02 chargé. Décision humaine et carte retrouvées après redémarrage. Parcours navigateur vérifié sans erreur console observée.
- **Performance :** cinq préchauffages puis 100 requêtes HTTP séquentielles de validation ; médiane 88 ms, p95 109 ms, maximum 116 ms, environ 10,95 requêtes/s. Mémoire observée au repos après mesure : 440 Mio ; limite conteneur 2 Gio. Une seule machine hôte, aucune cadence industrielle démontrée.
- **Preuves :** `reports/freeze.json`, `validation_comparison.json`, `final_evaluation.json`, `final_predictions.csv`, `error_examples.png`, `performance.json`, `deployment.json`, `coverage.json` et `tests.xml`.
- **Livrables :** rapport de six pages, support de soutenance et scénario de démonstration préparés ; identités et dates à compléter à la fin. Les contributions effectives seront consignées par les étudiants après revue.

### Répartition finale proposée pour les trois membres

| Membre | Responsabilité et revue attendues | À présenter et remettre |
| --- | --- | --- |
| 1 | Vérifier données, protocole, gel, métriques et erreurs ; expliquer le décalage synthétique/réel | Données et modèles ; résultats et limites ; démonstration des cartes |
| 2 | Relire API/interface, validation et parcours humain ; vérifier les cas d'erreur | Inspection, catégorie, localisation, décision et audit |
| 3 | Vérifier lots/statistiques/alertes, Docker, CI et persistance ; conduire l'essai sur une autre machine | Tableau de bord, installation, performance et preuves logicielles |

Ces rôles ne prouvent pas une contribution passée. Chaque membre relit une partie d'un autre et documente ses propres commits/revues réels.

### Reste à clôturer avec l'équipe et l'enseignant

URL GitHub, membres/classe, échéances, trois points hebdomadaires effectivement tenus et validations du cadrage. Confirmer la limite de six ou trente pages du rapport. Faire l'essai sur une seconde machine et répéter la soutenance (15 minutes de présentation/démonstration puis 10 minutes de questions). Déposer les livrables 48 heures avant la date confirmée. Le prototype impose le contrôle humain ; le rappel insuffisant demeure une limite mesurée.

## Amélioration de la décision — 11 décembre 2026 — version 1.1.0

- **But :** améliorer les défauts détectés sans confondre score image et localisation.
- **Expérience :** EXP03 ajuste des distributions de patchs 448 × 448, 100 dimensions et score maximal sur les normales d'origine. Sélection sur 160 images de développement ; premier calibrage rejeté, puis calibrage par catégorie. Comparaison unique sur 639 autres images historiques ; toutes avaient déjà été évaluées auparavant, donc aucune nouvelle réserve indépendante n'est annoncée.
- **Résultat :** EXP03 atteint 77,93 % d'exactitude, 67,71 % de rappel et 11,875 % de faux rejets sur les 639 cas, contre 79,19 %, 68,34 % et 10 % pour EXP01. Le modèle plus lourd n'est pas retenu. Paramètres originaux EXP01/EXP02 inchangés ; essais et résultats conservés.
- **Décision livrée :** utiliser le meilleur score image connu, EXP01, en conservant la carte EXP02 comme aide visuelle distincte. L'interface et l'API précisent que cette carte ne détermine ni n'explique le score RGB.
- **Amélioration historique sur les mêmes 799 cas :** exactitude 71,59 % → 79,35 %, rappel 50,38 % → 68,17 %. Faux rejets 7,25 % → 9,5 %. Il reste nécessaire d'obtenir de nouvelles images indépendantes et le rappel de 90 % n'est pas atteint.
- **Vérification logicielle :** 22 tests réussis, couverture 88,01 %, typage strict et lint réussis. La correspondance exacte entre score/décision RGB et réponse enrichie est vérifiée, y compris lorsqu'une carte donne un signal différent.
- **Performance :** cinq préchauffages puis 100 requêtes HTTP locales ; médiane 92 ms, p95 100 ms, maximum 197 ms, environ 10,67 requêtes/s. Modèle image EXP01, localisation EXP02, concurrence 1.
- **Preuves :** `reports/accuracy_improvement.json`, `exp03_protocol*.json`, `exp03_selection*.json`, `exp03_regression.json`, `performance.json`, `coverage.json` et `tests.xml`. Rapport et support mis à jour ; informations administratives toujours à compléter à la fin.
