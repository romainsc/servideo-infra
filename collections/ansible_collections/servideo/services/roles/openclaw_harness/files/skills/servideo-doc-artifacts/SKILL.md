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

Dès qu'un fichier `.png`, `.svg`, `.pdf`, `.html` ou `.zip` est généré dans le workspace, le publier automatiquement dans la conversation courante sans attendre que l'utilisateur le demande :

1. **Méthode principale (protocole riche OpenClaw)** : appeler l'outil `message` avec `action: "send"` et `media: "<chemin_relatif_au_workspace>"` (ou `attachments: [{"media": "architecture.png"}, {"media": "rapport.pdf"}]` pour plusieurs fichiers). Dans la Control UI, `message(action="send")` publie directement en pièce cliquable et téléchargeable dans la conversation courante.
2. **Repli texte brut (si l'outil `message` est absent)** : écrire une ligne de **texte brut** `MEDIA:<chemin_relatif_au_workspace>` à la fin de la réponse finale (seule sur sa ligne, hors bloc de code). **Attention : `MEDIA:` n'est PAS un outil — ne jamais invoquer un appel d'outil (`toolCall`) nommé `MEDIA:...`.**
