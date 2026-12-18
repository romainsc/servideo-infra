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
| Credentials dédiés (Ansible Vault) | `agy_secret_dirs`, `agy_secret_files` (`no_log: true`, montage `/home/agy/.secrets` en lecture seule ; `/home/agy/.secrets/env/agy.env` sourcé automatiquement par `agy-entrypoint.sh` s'il est non vide ; les entrées vides sont ignorées) |
| Outils CLI additionnels | `agy_extra_packages` (RPMs UBI 10), `agy_extra_build_commands` (commandes `RUN` : `uv`, `ansible-core`, `oc`, etc.) |
| Sidecar réseau / VPN | Ajout d'un conteneur sidecar dans `servideo-infra-config/servideo-agy-<cas>/pod/service_pod.yaml` (ex. image `servideo-wireguard` construite via `Dockerfile-servideo-wireguard.j2` avec `wireguard-go` + `wireguard-tools` pour RHEL 8.10) |

### Règle de split-tunnel pour le sidecar `servideo-wireguard`

Dans la configuration WireGuard (`secrets/vpn/wg0.conf`), limiter impérativement `AllowedIPs` au seul sous-réseau cible (sans `0.0.0.0/0` ni `DNS =` global) afin de conserver la sortie Internet directe pour `agy remote-control serve` et Git. Exemple : `agy-home-assistant.yml` / `del_agy-home-assistant.yml`.

## Authentification initiale (`agy login`)

Après le premier déploiement du pod, exécuter une seule fois sous le compte système du pod (`agy remote-control serve` s'arrêtant immédiatement tant que la session n'est pas authentifiée) :

```bash
podman run --rm -it --user 1001:0 --security-opt label=type:spc_t -e HOME=/home/agy -e USER=agy -v ~/gemini:/home/agy/.gemini -v ~/workspaces:/home/agy/workspaces -v ~/git:/home/agy/.config/git localhost/servideo-agy:latest /usr/local/bin/agy login
```

Redémarrer ensuite l'unité utilisateur systemd pour que `agy remote-control serve` prenne en compte les identifiants persistés dans `~/gemini` :

```bash
systemctl --user restart <service_systemd_name>-container-pod-<service_user>.service
```
