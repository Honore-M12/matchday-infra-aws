# matchday-infra-aws

Infrastructure d'une billetterie de matchs de football sur AWS, construite avec Terraform et Ansible.

**Statut : projet en cours.** Les phases terminées sont indiquées plus bas. Aucun résultat chiffré n'est publié avant d'avoir été mesuré.

## Le sujet

Des milliers de personnes se connectent à la même minute pour réserver des places, et une place ne doit jamais être vendue deux fois. L'application est volontairement simple. Le vrai sujet du projet est l'infrastructure qui la fait tourner de façon fiable, sécurisée, reproductible et mesurable.

## Ce que le projet cherche à démontrer

| Problème | Réponse visée |
| --- | --- |
| Ça marche en dev mais pas en prod | Un seul code Terraform, trois environnements identiques (dev, pre, prod) |
| Les serveurs deviennent tous différents | Rôles Ansible idempotents, tout dans Git |
| La base ne doit pas être exposée | Réseau en couches, bastion, security groups stricts, durcissement |
| Le site tombe si un serveur plante ou si le trafic monte | Plusieurs serveurs, load balancer, réplication PostgreSQL |
| Il faut reconstruire vite après une destruction | Terraform + Ansible + restauration depuis S3 |
| Les mises en production font peur | Rolling update sans coupure, retour arrière immédiat |
| Plusieurs personnes s'écrasent mutuellement | Pipeline CI/CD, state Terraform distant et verrouillé |
| Les coûts dérapent | Environnements détruits après usage, alerte de budget |

## Architecture visée

- Un VPC par environnement : sous-réseaux publics, privés (application) et privés (données), sur deux zones de disponibilité.
- Un Application Load Balancer devant deux serveurs applicatifs (Nginx et API).
- PostgreSQL installé et configuré par Ansible sur des instances EC2 (primaire et réplica), avec sauvegardes vers S3.
- Un bastion comme seule porte d'administration.
- Prometheus, Grafana et Alertmanager sur une machine dédiée.
- Déploiement par GitHub Actions avec accès à AWS par OIDC, sans clé permanente.

Les schémas seront ajoutés dans `docs/` au fil des phases.

## Avancement

| Phase | Thème | Statut |
| --- | --- | --- |
| 0 | Préparation, application en local | terminée |
| 1 | Réseau | à faire |
| 2 | Serveurs et durcissement | à faire |
| 3 | Application et load balancer | à faire |
| 4 | Base de données, réplication, sauvegardes | à faire |
| 5 | Déploiement sans coupure | à faire |
| 6 | Observabilité | à faire |
| 7 | Pipeline CI/CD | à faire |
| 8 | Pre, prod et scénarios de panne | à faire |
| 9 | Finition | à faire |

## L'application

Trois morceaux, dans `app/` :

- **Base** : PostgreSQL, 5 tables (matchs, places, utilisateurs, réservations, billets). Des contraintes d'unicité garantissent qu'une place ne peut avoir qu'une réservation active et qu'un seul billet.
- **API** : FastAPI, 7 endpoints. La réservation verrouille la ligne de la place dans une transaction (`SELECT ... FOR UPDATE`) ; une tâche périodique libère les réservations expirées.
- **Front** : une page HTML et JavaScript, sans framework, avec 4 écrans (matchs, plan du stade, paiement simulé, billet).

Un test (`app/api/tests/double_booking.py`) lance 30 requêtes simultanées sur la même place et vérifie qu'une seule réussit.

### Lancer l'application en local

Prérequis : Docker, Python 3.

```
# 1. Base de données
cd app
docker compose up -d

# 2. API
cd api
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn main:app --port 8000

# 3. Front (dans un autre terminal)
cd app/front
python3 -m http.server 8080 --bind 127.0.0.1
```

Ouvrir `http://127.0.0.1:8080`. La documentation interactive de l'API est sur `http://127.0.0.1:8000/docs`.

Les mots de passe et le jeton administrateur présents dans le code sont des valeurs de développement local. En déploiement, les secrets viendront d'Ansible Vault.

## Structure du dépôt

```
app/                  application (base, API, front)
terraform/
  modules/            réseau, calcul, load balancer, base
  environments/       dev, pre, prod
ansible/
  roles/              rôles (base, postgresql, nginx, application, ...)
  playbooks/          déploiement, reprise
.github/workflows/    pipeline CI/CD
docs/                 schémas, runbooks, mesures
```

## Coûts

L'infrastructure est détruite après chaque session de travail. Une alerte AWS Budgets est active. Les coûts réels seront documentés ici.

## Limites assumées

Hors périmètre de la première version : Kubernetes, multi-région, basculement automatique de PostgreSQL, HTTPS (demande un nom de domaine), logs centralisés.
