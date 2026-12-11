"""Build the six-page academic report from the frozen measured evidence (ReportLab)."""
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output/pdf'
OUT.mkdir(parents=True, exist_ok=True)
styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name='ReportBody', fontName='Helvetica', fontSize=10.5, leading=15, spaceAfter=11))
styles.add(ParagraphStyle(name='ReportTitle', fontName='Helvetica-Bold', fontSize=23, leading=28, textColor=colors.HexColor('#123f36'),spaceAfter=20))
styles.add(ParagraphStyle(name='ReportSmall',fontSize=8,leading=11,spaceAfter=8))
flow=[]
def title(t): flow.append(Paragraph(t,styles['ReportTitle']))
def p(t): flow.append(Paragraph(t,styles['ReportBody']))
def table(rows,widths=None):
    cells=[[Paragraph(str(c),styles['ReportSmall']) for c in row] for row in rows]
    t=Table(cells,colWidths=widths,hAlign='LEFT'); t.setStyle(TableStyle([
        ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e2eee8')),('VALIGN',(0,0),(-1,-1),'TOP'),
        ('BOTTOMPADDING',(0,0),(-1,-1),8),('TOPPADDING',(0,0),(-1,-1),8),
        ('LINEBELOW',(0,0),(-1,0),1,colors.HexColor('#123f36')),('LINEBELOW',(0,1),(-1,-1),.3,colors.lightgrey)])); flow.append(t); flow.append(Spacer(1,14))
def page(): flow.append(PageBreak())
title('Contrôle qualité visuel des PCB')
p('<b>Rapport de projet IA · version 1.1.0 · 11 décembre 2026</b><br/>Équipe de trois étudiants. Noms, classe, dépôt et échéances à compléter à la clôture.')
flow.append(Image(str(ROOT/'data/raw/visa/pcb1/Data/Images/Normal/0006.JPG'),width=430,height=328))
p('<font size="8">Carte PCB1 normale, VisA, Amazon Science, CC BY 4.0. Image redimensionnée pour le rapport.</font>')
p('Le prototype aide un contrôleur à inspecter une image de carte électronique : catégorie estimée, score d’anomalie, carte de zones suspectes, décision humaine tracée et suivi de lots simulés. L’API et l’interface sont exécutées localement dans Docker, sans matériel industriel connecté.')
p('<b>Résultat principal :</b> la décision utilise désormais EXP01 : exactitude historique de 79,3 % contre 71,6 % pour EXP02 ; rappel de 68,2 % contre 50,4 %. Les cartes EXP02 sont conservées comme aide visuelle distincte. Ces 799 images sont déjà évaluées ; aucune nouvelle validation indépendante n’est revendiquée. Objectif de rappel à 90 % toujours manqué ; contrôle humain obligatoire.')
p('Plan : besoin et architecture ; données et protocole ; modèles et résultats ; erreurs ; validation logicielle et déploiement. Rapport de six pages en attendant clarification de la contradiction six/trente pages de la grille fournie.')
page(); title('1. Besoin, périmètre et architecture')
p('Utilisateur cible : contrôleur qualité. Entrée : photographie JPEG/PNG d’un PCB connu des catégories VisA PCB1 à PCB4. Sortie : score non probabiliste, seuil, localisation estimée et résultat sauvegardé. L’inspecteur choisit ensuite accepter, rejeter ou poursuivre le contrôle ; il peut qualifier le type et la gravité du défaut selon sa propre appréciation.')
p('Le périmètre académique exclut le tri physique, le diagnostic d’usure, la certification, la caméra en direct et une gravité fondée sur des règles industrielles. La classification automatique du type de défaut n’est pas fournie. Les métadonnées et la succession des lots sont explicitement simulées.')
table([['Composant','Responsabilité'],['Interface HTML/CSS/JS','Aperçu, catégories, score/carte, révision humaine, historique, tableau de bord'],['FastAPI + Pillow','Validation réelle du contenu ; 5 Mio et 16 millions de pixels ; schémas et erreurs'],['Références RGB + ResNet18','Catégorie estimée, score et carte ; empreintes des artefacts contrôlées au démarrage'],['SQLite','Inspections, cartes dérivées, lots, décisions et révisions transactionnelles'],['Docker + CI','Service local non privilégié, volume persistant, tests et contrôles de qualité']], [160,335])
p('Architecture : navigateur puis API puis validation puis référence de catégorie puis modèle d’anomalie puis SQLite puis interface. Les écritures doivent réussir avant une réponse de succès. Une révision obsolète est refusée (HTTP 409). Le modèle et la décision humaine restent distincts.')
p('Suivi qualité : taux humain = rejets / (acceptations + rejets). Taux modèle = alertes / inspections scorées. Les cas en attente et à approfondir ne sont pas des décisions finales. Alerte par catégorie avec minimum 10 cas, limite 20 % et hausse 10 points par défaut ; paramètres configurables. Les hausses du taux modèle nécessitent des versions comparables.')
p('Confidentialité : aucune photographie originale ni nom de fichier conservé ; les cartes dérivées sont conservées avec les résultats. Accès limité à localhost, sans identité d’inspecteur authentifiée. Une inspection ne garantit pas une pièce physique unique.')
page(); title('2. Données et protocole reproductible')
p('VisA (Amazon Science, CC BY 4.0) fournit des images réelles et des masques de défauts. Le sous-ensemble PCB comporte 4 416 images : 4 016 normales et 400 anormales. Les chemins, partitions et vérifications sont consignés dans les manifestes locaux. Les images brutes ne sont pas intégrées à Git.')
table([['Partition projet','Volume','Utilisation'],['Train','3 254 normales','Références et distributions de patchs'],['Validation','360 normales','Calibration ; perturbations synthétiques déterministes pour comparaison'],['Démonstration','3 images','Cas distincts, exclus de l’évaluation finale'],['Test final','799 images : 400 normales, 399 anomalies','Ouvert après gel ; désormais consommé']], [105,145,245])
p('EXP01 compare l’image RGB 32 × 32 aux références normales. EXP02 utilise ResNet18 ImageNet1K_V1 gelé, une image 224 × 224, une grille 28 × 28 et 64 dimensions de caractéristiques tirées parmi 448 (graine 42). Une gaussienne par position et une covariance régularisée à 0,05 donnent une distance de Mahalanobis, lissée. Le score image est la moyenne des huit scores de patch les plus élevés.')
p('Seuil image : quantile 95 % des scores des normales de validation, méthode « higher ». Seuil pixel : quantile 99,5 %. Une alerte exige un dépassement strict. Ces seuils sont calibrés, pas optimisés sur les vrais défauts du test. L’ajustement EXP02 a pris environ 227 secondes sur CPU.')
p('La sélection initiale d’EXP02 sur anomalies synthétiques s’est révélée insuffisante. EXP03 a ensuite testé 448 × 448, 100 dimensions et un score de patch maximal ; sélection sur 160 cas de développement, puis comparaison sur 639 autres cas historiques. Ces données avaient déjà été évaluées ; elles ne forment pas une réserve nouvelle. Aucun seuil original EXP01/EXP02 n’est modifié.')
p('Les empreintes sont dans reports/freeze.json. La comparaison initiale fournit la vraie catégorie aux modèles. Un contrôle historique ultérieur de la version 1.1 retrouve 799/799 catégories automatiquement et la même exactitude image ; protocole dans accuracy_improvement.json. Ces cas restent déjà évalués : un nouveau modèle exige une nouvelle réserve indépendante.')
page(); title('3. Résultats réels et objectifs')
table([['Test final : 799 cas','EXP01','EXP02'],['AUROC image','0,895','0,806'],['Rappel des défauts','68,2 %','50,4 %'],['Précision','87,7 %','87,4 %'],['F1','0,767','0,639'],['Faux rejets des normales','9,5 %','7,25 %'],['TN / FP / FN / TP','362 / 38 / 127 / 272','371 / 29 / 198 / 201']], [215,140,140])
p('EXP02 manque 198 défauts sur 399. Son objectif de rappel à 90 % n’est pas atteint ; EXP01 manque également cet objectif. Le taux global de faux rejets EXP02 respecte l’objectif proposé à 10 %, mais PCB1 atteint 12 %. Une mesure agrégée ne garantit donc pas chaque catégorie.')
table([['Catégorie','Rappel EXP01','Faux rejets EXP01','AUROC image'],['PCB1','58 %','10 %','0,836'],['PCB2','85 %','7 %','0,965'],['PCB3','39 %','11 %','0,796'],['PCB4','90,9 %','10 %','0,969']], [140,120,120,115])
p('L’AUROC pixel EXP02 vaut 0,968 après redimensionnement des cartes et masques à 224 × 224. Ce n’est ni une mesure pleine résolution ni une garantie de segmentation au seuil choisi. Une bonne hiérarchie des pixels peut coexister avec de nombreux défauts dont le score image reste sous le seuil.')
p('Décision de déploiement : EXP01 pour le score, avec cartes EXP02 identifiées séparément ; exactitude historique 79,3 % contre 71,6 %. EXP03 ne dépasse pas EXP01 sur les 639 cas comparés : rappel 67,7 % contre 68,3 %, faux rejets 11,875 % contre 10 %. Le candidat plus lourd n’est pas retenu. Les paramètres originaux restent figés ; ces comparaisons historiques ne remplacent pas une nouvelle validation indépendante.')
p('Preuves : reports/validation_comparison.json, final_evaluation.json et final_predictions.csv. Les tableaux ci-dessus arrondissent les valeurs ; les fichiers conservent les précisions numériques originales.')
page(); title('4. Analyse des erreurs et limites')
flow.append(Image(str(ROOT/'reports/error_examples.png'),width=475,height=529))
p('<font size="8">De haut en bas : faux négatif, faux positif, vrai positif, vrai négatif selon EXP01. Colonnes : image, masque VisA, carte EXP02 et surimpression au seuil. Premier cas de chaque type dans l’ordre fixe ; illustration non représentative. La carte ne détermine ni n’explique le score RGB. VisA, Amazon Science, CC BY 4.0.</font>')
p('Les faux négatifs montrent pourquoi « sous le seuil » ne signifie pas « conforme ». Le changement d’échelle et la faible représentativité des perturbations synthétiques sont des hypothèses de limitation, pas des causes démontrées. Aucun essai d’éclairage industriel ni rejet d’objets inconnus n’est validé.')
p('Suite scientifique : constituer une validation indépendante de vrais défauts, tester la résolution et les petits défauts, puis figer à nouveau avant une nouvelle réserve. Ne pas utiliser les 799 cas déjà consommés pour annoncer une amélioration indépendante.')
page(); title('5. Validation, déploiement et livraison')
performance=json.loads((ROOT/'reports/performance.json').read_text())
table([['Vérification','Preuve et résultat'],['Tests requis','22 réussis ; couverture instructions/branches 88,01 % ; seuil exigé 85 %'],['Typage et lint','mypy strict et Ruff sur le service'],['Docker','Construction Linux CPU ; service sain ; décision EXP01 et carte EXP02 ; limite 2 Gio'],['Parcours navigateur','Catégorie automatique, score RGB et carte distincte, décision sauvegardée'],['Persistance','Historique conservé ; modèles et scores originaux inchangés'],['100 requêtes HTTP',f"5 préchauffages ; concurrence 1 ; p50 {performance['http_p50_ms']:.0f} ms, p95 {performance['http_p95_ms']:.0f} ms ; {performance['requests_per_second']:.2f} requêtes/s"]], [140,355])
p('Commande de lancement : <font face="Courier" size="9">docker compose up --build -d --wait</font>. Les modèles figés sont montés en lecture seule et SQLite dans un volume persistant. L’archive de livraison contient les modèles et trois images de démonstration ; un clone de code seul doit obtenir ces artefacts ou reproduire l’entraînement. Le service reste disponible à http://localhost:8000.')
p('Le benchmark couvre HTTP, catégorie automatique, localisation et écriture ; il utilise des normales de validation sur une seule machine Docker CPU. Il ne démontre ni concurrence, ni démarrage à froid, ni cadence réelle. Une seconde machine physique et l’exécution CI distante restent à vérifier après configuration du dépôt.')
p('Organisation proposée : membre 1 données/modèles/mesures ; membre 2 API/interface/parcours humain ; membre 3 lots/Docker/CI. Chacun relit une autre partie. Noms, classe, URL GitHub, commits/revues réels, dates de suivi, échéance et validation enseignant restent à compléter. Aucun point hebdomadaire ni contribution humaine n’est inventé. Dépôt des livrables 48 h avant la soutenance confirmée.')
p('<b>Transparence :</b> code, expériences et brouillons préparés avec une assistance IA ; les étudiants doivent les relire, vérifier et pouvoir les expliquer. Le rappel insuffisant est une limite du résultat livré, pas un succès annoncé.')
p('<font size="8"><b>Références :</b> VisA : github.com/amazon-science/spot-diff ; licence CC BY 4.0 : creativecommons.org/licenses/by/4.0/. PaDiM, Defard et al. : arxiv.org/abs/2011.08785. ResNet18 ImageNet1K_V1 : docs.pytorch.org/vision/stable/models/generated/torchvision.models.resnet18.html. Torchvision : BSD-3-Clause ; conditions des poids/données applicables. Grille et modèle de journal fournis par l’utilisateur.</font>')
def footer(canvas,doc):
    canvas.setFont('Helvetica',8); canvas.setFillColor(colors.HexColor('#53645d'))
    canvas.drawString(48,28,'PCB · Projet académique · 11 décembre 2026')
    canvas.drawRightString(A4[0]-48,28,str(doc.page))
SimpleDocTemplate(str(OUT/'Rapport_Controle_Qualite_PCB.pdf'),pagesize=A4,rightMargin=48,leftMargin=48,topMargin=43,bottomMargin=43).build(flow,onFirstPage=footer,onLaterPages=footer)
print(OUT/'Rapport_Controle_Qualite_PCB.pdf')
