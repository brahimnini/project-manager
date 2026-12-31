# Manuel d’utilisation

## Objet

Ce document présente les règles communes de la plateforme fictive **Gestion Projets de Groupes**, version 1.0. Les cinq manuels par rôle détaillent ensuite les actions à effectuer écran par écran.

## Connexion commune

1. Ouvrir `/login/`.
2. Saisir l’identifiant et le mot de passe.
3. Utiliser le menu de l’avatar pour ouvrir le profil ou se déconnecter.
4. Utiliser « Mot de passe oublié ? » depuis la page de connexion si nécessaire.

Les liens d’activation et de réinitialisation sont valables selon la durée configurée. En développement local, les courriels apparaissent dans le terminal Docker tant que le SMTP réel n’est pas configuré.

## Root technique

Le compte root est le seul compte autorisé à accéder à Django `/admin/` et aux paramètres globaux : nom de la plateforme, organisme, abréviation, sigle, SMTP, sauvegardes et restaurations.

## Administrateur de plateforme

Accès : `/platform/`.

L’administrateur gère les campagnes, les pilotes et les assistants depuis son tableau de bord. Il ne se connecte pas à Django et ne remplace pas le pilote dans la gestion opérationnelle d’une campagne.

## Pilote

Accès : `/pilot/`.

Le tableau de bord est organisé par activité : campagnes, utilisateurs et inscriptions, groupes, sujets et tuteurs, réunions, puis le bloc « Soutenances et jurys ». Ce bloc contient « Gérer les soutenances et les jurys », « Proposer un planning » et « Évaluations ». « Exports et synthèses » vient ensuite et « Après-soutenance » reste un accès séparé.

Le parcours recommandé est :

```text
Utilisateurs → Groupes → Sujet → Tuteur → Réunions → Livrables
           → Soutenance → Jury → Évaluation → Validation → Publication
           → Après-soutenance → Rattrapage si nécessaire
```

Une soutenance de rattrapage reprend le même processus qu’une soutenance normale. Le groupe reste inchangé et le pilote sélectionne uniquement l’étudiant, les étudiants ou tout le groupe concerné. La mention « Rattrapage » est conservée dans la session, la fiche, les notifications, les exports et les résultats.

## Étudiant

Accès : `/student/`.

L’étudiant crée ou rejoint un groupe, confirme sa participation, propose ou sélectionne un sujet, suit les réunions, dépose les livrables, consulte sa soutenance et ses résultats. Si l’étudiant est concerné par un rattrapage, sa nouvelle session et son résultat sont présentés avec la mention « Rattrapage ».

## Tuteur

Accès : `/tutor/` et à la page de suivi des groupes.

Le tuteur consulte ses limites et ses groupes, traite les créneaux, les présences, les comptes rendus et les livrables. Il consulte également les informations de contact et les soutenances publiées qui le concernent.

## Membre du jury

Accès : `/jury/`.

Le membre du jury consulte toutes les soutenances de son périmètre, même après leur date, depuis l’espace d’évaluation. Il crée ou consulte la fiche selon son rôle, saisit les notes, contrôle les pondérations, ajoute les commentaires, signe numériquement ou télécharge le PDF pour signature manuscrite, puis dépose la version signée.

## Assistant(e)

Accès : `/assistant/`.

L’assistant consulte uniquement les campagnes affectées. Son espace présente les groupes, leurs étudiants et tuteurs, les prochaines soutenances, les résultats détaillés et les fiches signées. Les soutenances terminées ne sont pas affichées dans la liste des prochaines soutenances, mais restent accessibles dans les consultations complètes.

## Notifications, calendrier et documents

- Les notifications sont classées de la plus récente à la plus ancienne.
- Le filtre permet d’afficher les notifications lues ou non lues.
- Une notification peut être marquée comme lue, supprimée individuellement ou supprimée globalement.
- Le calendrier reprend les échéances de la campagne et les événements disponibles pour le rôle connecté.
- Les documents pédagogiques sont ciblés par rôle et téléchargés depuis la bibliothèque documentaire.
- Après une modification, télécharger le nouveau fichier ICS et supprimer l’ancien calendrier Outlook pour éviter les doublons.

## Après-soutenance et rattrapage

Après la publication des résultats, le pilote identifie les étudiants concernés par un rattrapage. Il crée une nouvelle soutenance sans recréer le groupe, affecte les étudiants concernés, compose le jury, publie la session et suit le même cycle de fiche, signature, validation et publication. Un rattrapage peut concerner un seul étudiant, plusieurs étudiants ou tous les membres du groupe.

## Erreurs et messages

Les erreurs métier restent affichées dans la page du formulaire avec un message compréhensible. Une page 403 signifie que le rôle connecté n’a pas accès à la fonction ; une page 404 signifie que l’objet demandé n’existe pas ou n’est pas dans le périmètre de l’utilisateur.
