---
name: servideo-doc-artifacts
description: Génération de diagrammes (mmdc, dot) et documents PDF (pandoc + xelatex) dans la sandbox Servidéo, avec publication automatique en pièce cliquable MEDIA: dans la Control UI.
---

# Génération de diagrammes et PDF (sandbox Servidéo)

Tous les outils ci-dessous sont préinstallés dans le conteneur `sandbox` : exécuter directement les commandes sans lancer `--help` au préalable.

## Diagrammes Mermaid (`mmdc`)

La configuration Puppeteer est déjà prête dans `/etc/servideo/puppeteer-config.json` (`PUPPETEER_CACHE_DIR=/opt/puppeteer`) :

```bash
mmdc -p /etc/servideo/puppeteer-config.json -i schema.mmd -o schema.png -b white -s 2
mmdc -p /etc/servideo/puppeteer-config.json -i schema.mmd -o schema.svg -b white
```

## Diagrammes Graphviz (`dot`)

```bash
dot -Tpng graphe.dot -o graphe.png
dot -Tsvg graphe.dot -o graphe.svg
```

## Documents PDF (`pandoc` + `xelatex`)

Polices système installées : `DejaVu Sans`, `DejaVu Sans Mono`, `DejaVu Serif`, `Liberation Mono`.
Paquets TinyTeX installés : `babel-french`, `booktabs`, `xcolor`, `tcolorbox`, `listings`, `fancyhdr`, `titlesec`, `float`, `caption`, `pdfpages`, `microtype`, `hyperref`/recommandés.

```bash
pandoc rapport.md -o rapport.pdf --pdf-engine=xelatex -V geometry:margin=2cm -V mainfont="DejaVu Sans" -V monofont="DejaVu Sans Mono"
```

## Inspection PDF (`poppler-utils`)

```bash
pdfinfo rapport.pdf
pdftoppm -png -r 150 rapport.pdf page
```

## Publication automatique dans la Control UI (obligatoire)

Dès qu'un fichier `.png`, `.svg`, `.pdf`, `.html` ou `.zip` est généré dans le workspace, le rendre immédiatement cliquable/téléchargeable dans la réponse finale **sans demander confirmation à l'utilisateur** :

Écrire en **texte brut** à la fin de la réponse finale une ligne seule par fichier (hors bloc de code, sans texte avant ni après sur la même ligne) :

MEDIA:architecture.png
MEDIA:rapport.pdf

- **Ne pas** appeler un outil nommé `MEDIA:...` (`MEDIA:` est une directive texte interprétée par la Control UI, pas un `toolCall`).
- **Ne pas** demander *"Voulez-vous que je publie le fichier ?"* : émettre directement les lignes `MEDIA:<chemin_relatif>` dès la première réponse.
