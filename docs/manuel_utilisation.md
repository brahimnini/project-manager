# Manuel d’utilisation — ESAIP Project Manager

## Connexion commune

1. Ouvrir la page `/login/`.
2. Saisir l’identifiant et le mot de passe.
3. Utiliser le menu de l’avatar pour ouvrir le profil ou se déconnecter.
4. Utiliser « Mot de passe oublié ? » depuis la page de connexion si nécessaire.

Les liens d’activation et de réinitialisation sont valables selon la durée configurée par l’application. En développement local, les courriels apparaissent dans le terminal Docker tant que le SMTP réel n’est pas configuré.

## Root technique

Le compte root est le seul compte autorisé à accéder à Django `/admin/` et aux paramètres globaux de la plateforme.

```text
Connexion → Paramétrage global → Paramètres globaux
                              └→ Sauvegardes et restaurations
```

Fonctions principales :

- définir le nom de la plateforme, le nom de l’organisme et les paramètres globaux ;
- contrôler les paramètres SMTP ;
- créer et télécharger une sauvegarde JSON ;
- restaurer une sauvegarde après confirmation.

Une restauration remplace les données de la base et ferme la session. Les fichiers du volume `media` doivent être sauvegardés séparément.

## Administrateur de plateforme

Accès : `/platform/`.

```text
Tableau de bord plateforme
├── Gérer les campagnes
├── Pilotes et affectations
└── Assistants et affectations
```

L’administrateur de plateforme ne se connecte pas à Django et ne voit pas les paramètres root ni les sauvegardes. Il crée ou gère les campagnes, affecte les pilotes et crée ou affecte les assistants. Un assistant reçoit uniquement le périmètre des campagnes qui lui sont affectées.

## Pilote

Accès : `/pilot/`.

```text
Tableau de bord pilote
├── Campagnes
├── Utilisateurs et inscriptions
├── Suivi des groupes
├── Sujets et tuteurs
├── Suivi des réunions
├── Soutenances et jurys
├── Évaluations et résultats
├── Documents pédagogiques
├── Calendrier
└── Notifications
```

Le pilote gère uniquement les campagnes qui lui sont affectées. Le parcours métier recommandé est :

```text
Utilisateurs → Groupes → Sujet → Tuteur → Réunions → Livrables
           → Soutenance → Jury → Évaluation → Validation → Publication
```

## Étudiant

Accès : `/student/`.

```text
Espace étudiant
├── Créer ou rejoindre un groupe
├── Confirmer la participation
├── Proposer ou sélectionner un sujet
├── Suivre le tuteur et le projet
├── Proposer des réunions
├── Déposer des livrables
├── Consulter les soutenances
├── Calendrier
├── Documents
├── Résultats publiés
└── Notifications
```

Un étudiant qui n’a pas confirmé sa participation reste limité aux actions liées à la constitution du groupe.

## Tuteur

Accès : `/tutor/` et `/tutor/tracking/`.

Le tuteur consulte ses limites de suivi, propose des sujets, suit chaque groupe affecté, traite les créneaux, consulte les documents, renseigne les présences et valide ou retourne les comptes rendus et livrables.

## Membre du jury

Accès : `/jury/`.

Le membre du jury consulte ses soutenances et ses fiches associées. Il peut créer, modifier et soumettre une fiche selon son périmètre. Le responsable du jury peut effectuer les ajustements individuels avec justification obligatoire lorsqu’une note est modifiée.

Après la saisie, la section « Fiche PDF et signatures » permet de générer la fiche PDF à partir de la campagne, de la télécharger pour recueillir les signatures manuscrites, puis de déposer la version signée. Chaque membre du jury peut également enregistrer sa signature électronique dans l’application. Le pilote retrouve les versions PDF et les signatures depuis le détail de l’évaluation ; l’assistant retrouve les fiches signées dans son espace.

## Assistant(e)

Accès : `/assistant/`.

L’assistant(e) consulte uniquement les campagnes et groupes qui lui sont affectés par l’administrateur de plateforme.

## Notifications et calendrier

- Les notifications sont classées de la plus récente à la plus ancienne.
- Le filtre permet d’afficher les notifications lues ou non lues.
- Une notification peut être marquée comme lue, supprimée individuellement ou supprimée globalement.
- Le calendrier reprend les échéances de la campagne et les événements disponibles pour le rôle connecté.
- Après une modification, télécharger le nouveau fichier ICS et supprimer l’ancien calendrier Outlook pour éviter les doublons.

## Documents et fichiers

Les documents pédagogiques sont déposés par le pilote et téléchargés depuis la bibliothèque documentaire. Le pilote peut consulter « Suivi des lectures » pour connaître les utilisateurs et les dates de téléchargement. Les livrables déposés par les groupes restent liés au groupe et sont traités par le tuteur.

## Erreurs et messages

Les erreurs métier doivent rester affichées dans la page du formulaire avec un message compréhensible. Une page 403 signifie que le rôle connecté n’a pas accès à la fonction ; une page 404 signifie que l’objet demandé n’existe pas ou n’est pas dans le périmètre de l’utilisateur.
