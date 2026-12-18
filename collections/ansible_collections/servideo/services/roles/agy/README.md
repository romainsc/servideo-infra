# Rôle `servideo.services.agy`

Déploie un pod Anti-Gravity (`agy remote-control serve`) via `servideo.pod.service` sans modifier ce moteur. Le manifest `service_pod.yaml` Kubernetes `kind: Pod` est directement compatible avec une future bascule vers Podman Quadlet `.kube`.

## Usage par défaut — Classe A (`servideo-agy-generic`)

- Compte hôte dédié : `agy` (rootless).
- Dépôt de configuration : `servideo-infra-config/servideo-agy-generic/`.
- Aucun port entrant exposé (`port_mapping: []`).
- Playbooks : `agy-generic.yml` (déploiement) et `del_agy-generic.yml` (suppression).

## Extension — Classe B (`servideo-agy-<cas>`)

Le même rôle prend en charge trois capacités par surcharge de variables dans un playbook dédié :

| Capacité | Variables / manifest |
|---|---|
| Credentials dédiés (Ansible Vault) | `agy_secret_dirs`, `agy_secret_files` (`no_log: true`, montage `/home/agy/.secrets` en lecture seule) |
| Outils CLI additionnels | `agy_extra_packages` (RPMs UBI 10), `agy_extra_build_commands` (commandes `RUN` : `uv`, `ansible-core`, `oc`, etc.) |
| Sidecar réseau / VPN | Ajout d'un conteneur sidecar dans `servideo-infra-config/servideo-agy-<cas>/pod/service_pod.yaml` |

## Authentification initiale (`agy login`)

Après le premier déploiement du pod, exécuter une seule fois sous le compte système du pod :

```bash
podman exec -it servideo-agy-generic-agy /usr/local/bin/agy login
```

Redémarrer ensuite l'unité utilisateur systemd pour que `agy remote-control serve` prenne en compte les identifiants persistés dans `~/gemini`.
