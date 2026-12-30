# Project Manager

Application web de gestion du cycle de vie des projets étudiants : campagnes,
groupes, sujets, tutorat, réunions, soutenances, jurys, évaluations,
notifications et résultats.

## Stack

- Django
- PostgreSQL
- Docker Compose
- Python 3.12

## Démarrage local

Copier .env.example vers .env, puis lancer :

~~~powershell
docker compose up --build
~~~

L’application est ensuite disponible sur http://localhost:8000/.

Créer le compte root initial :

~~~powershell
docker compose exec web python manage.py createsuperuser
~~~

Les messages électroniques utilisent le backend console en développement.
Ils apparaissent dans les logs du conteneur web. Les paramètres SMTP doivent
être fournis uniquement par variables d’environnement et ne doivent jamais
être commités.

## Vérifications

~~~powershell
docker compose exec web python manage.py check
docker compose exec web python manage.py test apps.projects.tests --verbosity 1 --noinput
~~~

## Données exclues du dépôt

Les fichiers .env, sauvegardes, médias téléversés, bases locales, listes CSV
et autres données personnelles sont exclus de Git. En production, sauvegarder
séparément la base PostgreSQL et le volume des médias.

## Documentation

Les documents fonctionnels et le manuel d’utilisation se trouvent dans le
dossier docs.
