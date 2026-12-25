#!/bin/bash
# run-playbook-ai.sh — Exécute un ou plusieurs playbooks Ansible Servidéo avec l'inventaire et les vaults du contrôleur.
# Généré par : Antigravity
# Licence : CC-BY-SA 4.0

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INFRA_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
INVENTORY="${INFRA_DIR}/../hosts_inventory.yml"
VAULT_VARS="${INFRA_DIR}/../vault.yaml"
VAULT_ENCRYPTED="${INFRA_DIR}/../vault_chiffre.yaml"
VAULT_PASS="${INFRA_DIR}/../vault_pass.txt"

if [ "$#" -lt 1 ]; then
  echo "Usage: $0 <playbook.yml> [playbook2.yml ...] [-- <options ansible-playbook>]" >&2
  exit 1
fi

PLAYBOOKS=()
EXTRA_ARGS=()
PARSING_EXTRA=0

for arg in "$@"; do
  if [ "$arg" = "--" ]; then
    PARSING_EXTRA=1
    continue
  fi
  if [ "$PARSING_EXTRA" -eq 0 ]; then
    PLAYBOOKS+=("$arg")
  else
    EXTRA_ARGS+=("$arg")
  fi
done

cd "${INFRA_DIR}"
for pb in "${PLAYBOOKS[@]}"; do
  ansible-playbook \
    -i "${INVENTORY}" \
    -e "@${VAULT_VARS}" \
    -e "@${VAULT_ENCRYPTED}" \
    --vault-password-file "${VAULT_PASS}" \
    "${EXTRA_ARGS[@]}" \
    "${pb}"
done
