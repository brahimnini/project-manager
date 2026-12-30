# Recette finale

## 1. Tests par rôle

### Root

- [ ] Connexion à `/admin/`.
- [ ] Accès aux paramètres globaux.
- [ ] Création d’une sauvegarde.
- [ ] Téléchargement d’une sauvegarde.
- [ ] Vérification que l’administrateur de plateforme reçoit 403 sur `/platform-settings/` et `/platform-backups/`.

### Administrateur de plateforme

- [ ] Connexion à `/platform/`.
- [ ] Création, modification et archivage d’une campagne.
- [ ] Création d’un pilote et affectation à une campagne.
- [ ] Création d’un assistant et affectation à une ou plusieurs campagnes.
- [ ] Vérification que l’assistant ne voit que son périmètre.
- [ ] Vérification de l’absence d’accès à Django et aux réglages root.

### Pilote

- [ ] Consultation du tableau de bord.
- [ ] Gestion des étudiants, tuteurs et jurés.
- [ ] Suivi des groupes et des sujets.
- [ ] Suivi des réunions et livrables.
- [ ] Organisation des soutenances et des jurys.
- [ ] Validation, publication et consultation des évaluations.
- [ ] Consultation des notifications, documents et calendrier.

### Étudiant

- [ ] Création, adhésion et confirmation d’un groupe.
- [ ] Proposition ou sélection d’un sujet.
- [ ] Proposition et suivi d’une réunion.
- [ ] Dépôt d’un livrable.
- [ ] Consultation du tuteur, de la soutenance, des documents et des résultats publiés.

### Tuteur

- [ ] Consultation des limites et groupes suivis.
- [ ] Proposition et modification d’un sujet.
- [ ] Acceptation ou modification d’un créneau.
- [ ] Consultation des membres et contacts du groupe.
- [ ] Saisie des présences et observations.
- [ ] Validation ou retour des comptes rendus et livrables.

### Jury

- [ ] Consultation des soutenances affectées.
- [ ] Création et modification d’une fiche.
- [ ] Ajout de commentaires.
- [ ] Soumission au pilote.
- [ ] Ajustement individuel par le responsable avec justification.

### Assistant(e)

- [ ] Vérification que seules les campagnes affectées sont visibles.
- [ ] Consultation des groupes et résultats de son périmètre.

## 2. Plusieurs campagnes et promotions

- [ ] Créer deux campagnes avec des promotions différentes.
- [ ] Affecter des pilotes différents.
- [ ] Vérifier qu’un pilote ne voit que ses campagnes.
- [ ] Vérifier qu’un tuteur ou juré peut avoir plusieurs rôles et plusieurs campagnes.
- [ ] Vérifier qu’un groupe, sujet, réunion, soutenance ou résultat ne traverse jamais une campagne.

## 3. Téléphone

Pour chaque rôle :

- [ ] ouvrir le tableau de bord sur une largeur mobile ;
- [ ] vérifier que le menu latéral reste accessible ;
- [ ] vérifier que les boutons liés restent lisibles ;
- [ ] vérifier que les formulaires et tableaux ne débordent pas horizontalement ;
- [ ] vérifier que les confirmations et messages restent visibles.

## 4. Contrôle des droits par URL

Tester directement les URL suivantes avec un compte qui n’a pas le rôle correspondant :

```text
/admin/
/platform/
/platform-settings/
/platform-backups/
/pilot/
/tutor/
/student/
/jury/
/assistant/
/results/
/notifications/
```

Le résultat attendu est une redirection vers la connexion pour un utilisateur non connecté, ou une réponse 403 pour un utilisateur connecté mais hors périmètre.

## 5. Erreurs et messages

- [ ] formulaire incomplet : message dans la page, sans exception technique ;
- [ ] objet hors campagne : accès refusé ;
- [ ] état métier incompatible : message explicite ;
- [ ] fichier invalide : message de validation ;
- [ ] action destructive : confirmation avant exécution ;
- [ ] lien de notification : ouverture de l’objet concerné ou absence de bouton « Ouvrir ».

## 6. État de la recette automatisée

La suite Django actuelle contient 50 tests et doit rester verte :

```powershell
docker compose exec web python manage.py check
docker compose exec web python manage.py test apps.projects.tests
```

La configuration SMTP réelle et la réception des e-mails restent à tester après le choix du fournisseur SMTP et du domaine.
