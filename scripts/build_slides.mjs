// Local presentation authoring; requires the Codex bundled Artifact Tool runtime.
import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL,fileURLToPath} from 'node:url';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const runtime=process.env.ARTIFACT_RUNTIME;
const skill=process.env.PRESENTATION_SKILL;
if(!runtime||!skill) throw new Error('Set ARTIFACT_RUNTIME and PRESENTATION_SKILL to the installed bundled paths.');
process.env.RUNTIME_NODE_MODULES=path.join(runtime,'node/node_modules');
const {Presentation,PresentationFile}=await import(pathToFileURL(path.join(runtime,'node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs')));
const {finalizePresentation}=await import(pathToFileURL(path.join(skill,'container_tools/artifact_tool_utils.mjs')));
const {defineLayoutSlot,fillLayoutSlot,addSlideNumber}=await import(pathToFileURL(path.join(skill,'container_tools/native_layout_slots.mjs')));
const p=Presentation.create({slideSize:{width:1280,height:720}});
const green='#123F36', ink='#173B32', grey='#4B6259', cream='#F5F4EC';
const font='Arial';
const stage=path.join(root,'tmp/slides-v11'); const out=path.join(root,'output/presentation');
await fs.mkdir(stage,{recursive:true}); await fs.mkdir(out,{recursive:true});
function box(slide,name,text,x,y,w,h,size=24,color=ink,bold=false,fill='none'){
 const sh=slide.shapes.add({name,geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill,line:{style:'solid',fill:'none',width:0}});
 sh.text=text; sh.text.style={fontFamily:font,fontSize:`${size}pt`,color,bold,insets:0,verticalAlignment:'top'}; return sh;
}
const master=p.masters.add('Body master');
addSlideNumber(master,{position:{left:1190,top:675,width:40,height:25},style:{fontFamily:font,fontSize:'11pt',color:grey}});
const layout=p.layouts.add('Finding and evidence');layout.setParentLayoutId(master.id);
const heading=defineLayoutSlot(layout,{name:'Title',type:'title',index:0,position:{left:64,top:55,width:1152,height:120},style:{fontFamily:font,fontSize:'32pt',bold:true,color:ink,insets:0}});
const footer=defineLayoutSlot(layout,{name:'Source',type:'body',index:1,position:{left:64,top:664,width:1070,height:35},style:{fontFamily:font,fontSize:'10pt',color:grey,insets:0}});
function slide(title,source,note){const s=p.slides.add({layoutId:layout.id});s.background.fill=cream;fillLayoutSlot(s,heading,title.replace(/\.$/,''));fillLayoutSlot(s,footer,source);s.speakerNotes.text=note;return s;}
function two(s,key,label,lines){box(s,'Key measure',key,64,215,390,120,66,green,true);box(s,'Measure explanation',label,64,360,390,180,21,grey);lines.forEach((line,i)=>box(s,`Evidence ${i+1}`,line,520,218+i*115,680,100,23));}
let s=p.slides.add();s.background.fill=green;
s.images.add({blob:new Uint8Array(await fs.readFile(path.join(root,'data/raw/visa/pcb1/Data/Images/Normal/0006.JPG'))),contentType:'image/jpeg',fit:'cover',position:{left:670,top:0,width:610,height:720},alt:'Carte électronique PCB1 normale du jeu VisA'});
box(s,'Title','Contrôle qualité\nvisuel des PCB',64,145,560,220,43,'#FFFFFF',true);
box(s,'Subtitle','Détection, localisation estimée\net décision humaine tracée',64,400,550,110,24,'#DCECE3');
box(s,'Date','Projet IA · équipe de trois\n11 décembre 2026',64,605,540,65,15,'#DCECE3');
s.speakerNotes.text='Ouverture, 30 secondes. Présenter le besoin du contrôleur. Identités et classe seront renseignées après confirmation. Photo : VisA, Amazon Science, CC BY 4.0, pcb1/Data/Images/Normal/0006.JPG. Code, expériences et brouillons préparés avec assistance IA, à relire par les étudiants.';
s=slide('Le prototype assiste une décision humaine.', 'Périmètre : docs/FICHE_CADRAGE.md · aucune machine de tri connectée', 'Membre 1 proposé. 45 secondes. Distinguer assistance visuelle, appréciation opérateur et certification industrielle. Pas de caméra ou rejet physique.');
two(s,'4','Catégories PCB1 à PCB4 ;\ncorrection manuelle disponible',['Image → catégorie estimée → score et zones suspectes.','L’inspecteur confirme : accepter, rejeter ou approfondir.','Type et gravité : saisis par l’opérateur, sans classification automatique.']);
s=slide('Les données sont séparées avant la mesure.', 'Source : VisA, Amazon Science, CC BY 4.0 · project_split.csv', 'Membre 1. 60 secondes. 4416 images PCB au total. Les 799 cas finaux sont maintenant consommés ; ne plus les utiliser pour régler un modèle. Les 3 cas de démo sont distincts.');
two(s,'3 254','Images normales\npour l’ajustement du modèle',['360 normales de validation pour calibrer les seuils.','3 cas de démonstration distincts.','799 cas finaux : 400 normales, 399 défauts réels ; ouverts après gel.']);
s=slide('Deux modèles partagent un protocole figé.', 'Sources : modèles locaux · PaDiM, Defard et al., arxiv.org/abs/2011.08785', 'Membre 1. 60 secondes. EXP01 : distance RGB32 au plus proche normal. EXP02 : ResNet18 gelé ImageNet1K_V1, 64 canaux parmi448, grille28, covariance+0.05I. Seuil image95e percentile normales validation ; pixel99.5e ; strictement supérieur. Score moyenne top8. AjustementCPU227s. Source poids : https://docs.pytorch.org/vision/stable/models/generated/torchvision.models.resnet18.html');
two(s,'EXP02','Distribution de patchs\nResNet18 préentraîné',['EXP01 : références RGB 32 × 32, score de différence.','EXP02 : image 224 × 224, carte de distances de patchs.','Modèles, seuils et empreintes gelés avant le test final.']);
s=slide('La validation synthétique favorise EXP02.', 'Preuve : reports/validation_comparison.json · ce ne sont pas des défauts réels', 'Membre 1. 45 secondes. 360 normales et360 versions perturbées fixes. Rappel EXP02 93.9 contre82.2. La sélection avant test évite une sélection rétrospective mais reste limitée par la validation synthétique.');
two(s,'93,9 %','Rappel EXP02 sur\nperturbations synthétiques',['EXP01 : rappel synthétique de 82,2 %.','Rayures et blocs fixes ; mêmes normales de validation.','Ce résultat a motivé la sélection initiale, sans prouver le rappel réel.']);
s=slide('Une inspection garde le modèle et l’humain distincts.', 'Démonstration locale : http://localhost:8000 · docs/SOUTENANCE.md', 'Membre 2. Démonstration4minutes. Créer un lot simulé ; utiliser les imagesdemo livrées. Montrer catégorie auto et correction, score/carte et absence de probabilité. Sauvegarder needs_review et commentaire, ouvrir audit. Si un défaut est manqué, le présenter honnêtement. Pas de tri physique ni classificationautomatique types.');
two(s,'Démo','Image → résultat →\nconfirmation → historique',['Confirmer la catégorie ; lire le score RGB et la carte EXP02 séparément.','Comparer la zone suspecte à l’image ; un score faible ne certifie rien.','Sauvegarder une décision, puis consulter les révisions datées.']);
s=slide('Les lots simulés séparent deux taux qualité.', 'Preuve : app/quality.py · minimum 10 cas par catégorie par défaut', 'Membre3. 90secondes. Montrer tableau de bord. Rejets/(acceptés+rejetés) ; alertes/scorés. Pending etneedsreview exclus du premier. Hausse10pp, taux20%, min10 configurables. Pas de dérive réelle ; même pièce peut être comptée plusieursfois. Versions comparables pourhaussemodèle.');
two(s,'2 signaux','Décision finale humaine\net alerte du modèle',['Taux humain = rejets / (acceptations + rejets).','Taux modèle = alertes / inspections avec score.','Minimum d’échantillons et seuils configurables ; pas de dérive réelle démontrée.']);
s=slide('Le meilleur score connu améliore la décision image', 'Preuve : reports/accuracy_improvement.json · 799 images historiques déjà évaluées', '799 images, vraie catégorie fournie. EXP01 : exactitude79.35%, rappel68.17%, fauxrejets9.5%. EXP02 :71.59%,50.38%,7.25%. Sélection opérationnelle après résultats connus, pas une nouvelle validation indépendante. CarteEXP02 indépendante du scoreRGB. Objectif90% rappel toujours manqué.');
two(s,'79,3 %','Exactitude historique EXP01\ncontre 71,6 % pour EXP02',['Rappel : 68,2 % contre 50,4 % ; paramètres originaux inchangés.','Faux rejets : 9,5 % contre 7,25 % ; cible globale de 10 %.','Images déjà évaluées : ces gains ne remplacent pas une validation indépendante.']);
s=slide('Le candidat plus lourd ne dépasse pas EXP01', 'Preuve : reports/exp03_regression.json · développement distinct, données historiquement connues', 'EXP03 448x448,100dimensions,scoremaximal et fusionRGB. 160casdéveloppement, recalibrage après échec initialdocumenté. Choixfigéavantcomparaison639historiques. EXP03accuracy77.934,recall67.712,FPR11.875. EXP01accuracy79.186,recall68.339,FPR10. Pasdenouveautestindépendant. Candidatnonretenupourproduction, aucunseuiloriginelmodifié.');
two(s,'639','Cas historiques exclus de\nla sélection sur 160 cas',['Exactitude EXP03 : 77,9 % ; EXP01 : 79,2 % sur les mêmes cas.','Rappel : 67,7 % contre 68,3 % ; faux rejets : 11,875 % contre 10 %.','EXP01 fournit la décision ; EXP02 reste une aide visuelle distincte.']);
s=slide('Le parcours logiciel respecte ses contrôles', 'Preuves : reports/coverage.json, tests.xml, performance.json · version 1.1', '22testsréussis,88.01%couverture. 100requêtesaprès5warmups,concurrence1,p5092ms,p95100ms,max197ms,10.67requêtes/s. DécisionEXP01+carteEXP02 séparées. Une seulemachinehôte ; pasdecadenceindustrielleprouvée.');
two(s,'100 ms','p95 HTTP Docker CPU\n100 requêtes après préchauffage',['22 tests réussis ; couverture instructions/branches : 88,01 %.','Le score RGB reste identique ; la carte est identifiée séparément.','Docker sain ; limite de 2 Gio ; seconde machine à vérifier.']);
s=slide('Une nouvelle validation indépendante est nécessaire.', 'Limites : README et rapport · aucun diagnostic industriel ou objet inconnu validé', 'Membres1–3. 60secondes. Pasdenouveauxsuccèsinventés. Mesurer vrai défautenvalidationnouvelle etréservernouveautest, résolution petitsdéfauts lumière. NamesGitclassdates deferred. Teacherconfirmreport6vs30, deadline48hours.');
two(s,'Suite','De vraies données nouvelles\navant toute nouvelle promesse',['Valider de vrais défauts représentatifs, puis réserver un nouveau test.','Évaluer petits défauts, éclairage, objets inconnus et matériel cible.','Finaliser GitHub, équipe, échéances et validation enseignant ; répéter la démo.']);
s=slide('Le résultat livré reste un outil de contrôle humain.', 'VisA : CC BY 4.0 · PaDiM · torchvision ResNet18 · assistance IA déclarée', 'Conclusion30secondes et10minutesquestions. Logiciellivréetmesuré, modèleinsuffisant. Chaqueétudiantdoitcomprendrepartieetrelireautre. Contributionshumaines/commitsnoninventés. Sources : https://github.com/amazon-science/spot-diff ; https://creativecommons.org/licenses/by/4.0/ ; https://arxiv.org/abs/2011.08785 ; https://docs.pytorch.org/vision/stable/models/generated/torchvision.models.resnet18.html. Préparation assistée parIA.');
two(s,'Questions','15 minutes de présentation\npuis 10 minutes d’échange',['Disponible : inspection, localisation, audit et suivi simulé.','Mesuré : meilleure décision historique ; contrôle humain requis.','Les trois membres relisent, vérifient et expliquent leur propre contribution.']);
for(const [i,sl] of p.slides.items.entries()){
 const png=await p.export({slide:sl,format:'png',scale:1});
 await fs.writeFile(path.join(stage,`slide-${String(i+1).padStart(2,'0')}.png`),new Uint8Array(await png.arrayBuffer()));
}
const candidate=path.join(stage,'candidate.pptx'); await(await PresentationFile.exportPptx(p)).save(candidate);
const result=await finalizePresentation({workspaceDir:root,candidatePath:candidate,finalPath:path.join(out,'Soutenance_PCB.pptx'),pythonExecutable:path.join(runtime,'python/python.exe'),integrityValidatorPath:path.join(skill,'container_tools/inspect_presentation_package_integrity.py'),layoutValidatorPath:path.join(skill,'container_tools/inspect_presentation_layout_geometry.py'),layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-bullet-geometry'],fontPolicy:{basis:'design',families:[font]},requiredNativeTableOwnerSlides:[],requiredNativeChartOwnerSlides:[],verifyArtifactToolImport:true,receiptPath:path.join(stage,'validation-final.json')});
console.log(JSON.stringify(result));
