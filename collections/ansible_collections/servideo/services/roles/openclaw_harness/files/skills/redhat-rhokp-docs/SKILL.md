---
name: redhat-rhokp-docs
description: Recherche de documentation officielle Red Hat (RHEL, OpenShift, Podman, Ansible), CVE, errata et cycle de vie produit via le pod RHOKP 1.0 mutualisé interne.
---

# Documentation Red Hat via RHOKP 1.0 (interne)

Pour toute question technique concernant l'écosystème Red Hat (RHEL, OpenShift, Podman, Ansible, SELinux, FIPS, sécurité, CVE, errata ou cycle de vie produit), interroger en priorité les 3 serveurs MCP RHOKP mutualisés accessibles sur `10.254.0.1:18080` :

1. **`rhokp`** (`http://10.254.0.1:18080/mcp`) : recherche hybride documentation produit, articles KCS, CVE et errata.
2. **`rhokp-security`** (`http://10.254.0.1:18080/mcp/security`) : requêtes structurées sur les CVE, sévérités, RHSAs/RHBAs/RHEAs et correctifs disponibles.
3. **`rhokp-product`** (`http://10.254.0.1:18080/mcp/product`) : cycle de vie, versions supportées et matrices de compatibilité.

## Garde-fou EULA strict (obligatoire)

- RHOKP est réservé à un **usage interne uniquement** (EULA Red Hat).
- **Interdiction absolue** de republier des extraits bruts RHOKP, des articles complets, des dumps JSON/Markdown du portail ou la clé d'accès dans un dépôt Git public, un gist, une issue publique ou tout service tiers externe.
- Synthétiser et reformuler les réponses techniques en citant les identifiants officiels (ex. CVE, RHSA, version cible).
