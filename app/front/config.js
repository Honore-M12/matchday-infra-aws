// Seul fichier du front qui dépend de l'environnement.
// En développement local, l'API tourne sur le port 8000.
// En déploiement, ce fichier sera généré par Ansible (modèle de configuration)
// avec une adresse relative, par exemple "/api", derrière Nginx.
window.API_BASE = "http://127.0.0.1:8000";
