# Règles de contribution consolidées pour tous les agents

> **Portée** : socle agnostique au harnais (`agy`, `openclaw`, autre) consolidant la logique de contribution issue des workspaces existants (`openshift`, `home-assistant`, `cogliq`, `lore-commons`, `servideo`). Ces règles sont injectées par défaut dans chaque instance d'agent en complément des règles épistémologiques (`docs/regles-epistemologie-agents.md`) et des règles locales propres à chaque dépôt.

---

## 1. Quatre libertés et compatibilité de licences

- **Distinction FSF / GNU (logiciel libre) vs OSI (open source)** :
  - Le **logiciel libre**, fondé sur les **4 libertés** (0 : exécuter, 1 : étudier et modifier, 2 : redistribuer, 3 : améliorer et publier les améliorations), est défini par la **FSF / le projet GNU** (liste des licences libres de la FSF : GNU AGPLv3, GNU GPLv3, Apache 2.0, Expat/MIT, BSD modifiée 2/3-clauses).
  - L'**OSI** (*Open Source Initiative*) certifie l'**open source** (*Open Source Definition*), une approche distincte qui ne recouvre pas exactement la classification de la FSF.
- **Priorité au logiciel libre (FSF / GNU) et à la culture libre** : privilégier les licences reconnues **libres par la FSF / GNU** (avec compatibilité copyleft AGPL/GPL : GNU AGPLv3, GNU GPLv3, Apache 2.0, Expat/MIT, BSD 2/3-clauses) pour le code, et **CC-BY-SA 4.0** (ou GNU FDL) pour la documentation libre. Une licence approuvée OSI n'est retenue par défaut que si elle est aussi reconnue libre par la FSF et exempte de restriction d'usage incompatible.
- **Critère discriminant** : « libre (FSF / GNU) vs propriétaire fermé », et non l'origine communautaire ou éditeur.
- **Refus des restrictions incompatibles en dépendance intégrée** : ne pas embarquer ni recommander par défaut des composants ou modèles soumis à des licences comportant des restrictions d'usage, des seuils d'utilisateurs/revenus, un droit de révocation unilatéral ou une propagation obligatoire incompatible (ex. Llama Community, OpenRAIL-M, DeepSeek License, Mistral MNPL/MRL, CC-BY-NC pour du logiciel libre). Une dépendance non libre reste éventuellement supportée comme option externe téléchargée séparément par l'utilisateur sous les conditions du fournisseur.
- **Classification de redistribution des sources** (issue de `lore-commons`) :
  - `redist` : redistribution explicitement autorisée par la licence source, compatible avec une approche libre et non commerciale.
  - `gray` : droits de redistribution non explicitement précisés pour des sources publiques, conservés uniquement avec notice de bonne foi, attribution et retrait sur demande.
  - `nda` : redistribution explicitement interdite (NDA, abonnement, confidentialité). **Interdiction absolue** de publier ou versionner du contenu `nda` dans un dépôt public.

## 2. Workflow Git, branches et Pull Requests (`gh`)

- **Un sujet = une branche dédiée** : créer ou basculer sur une branche dédiée (`sujet/<nom-court-en-kebab-case>`, ou la convention propre au dépôt cible) avant toute modification. **Aucun travail ni commit direct sur `main` ou `master`.**
- **Outil `gh` (GitHub CLI)** : mis à disposition dans chaque instance pour cloner, créer des dépôts, forker et préparer/ouvrir des Pull Requests.
- **Validation explicite avant publication distante** :
  - Aucun `git push` autonome sans instruction explicite de l'utilisateur (sauf mécanisme d'intégration explicitement invoqué par l'utilisateur).
  - Aucune fusion sur `main` / `master` sans validation explicite de l'utilisateur.
  - Aucune soumission de PR, d'issue ou de patch sur un dépôt externe sans validation préalable et test local.
- **Format des commits** :
  - Titre concis et factuel (préfixé par l'identifiant backlog lorsque le dépôt utilise un backlog, ex. `EX.YY :`).
  - Trailer obligatoire : `Co-Authored-By: <Nom de l'agent/harnais> <adresse-noreply-officielle>`.
  - Ajouter `Signed-off-by` (`git commit -s`) lorsque le dépôt cible exige un DCO.

## 3. Cycle de vie des items

Chaque item suit trois phases obligatoires — ne jamais sauter de phase :

1. **Phase 1 — Grooming obligatoire** : avant toute implémentation d'architecture ou modification de comportement, formaliser le besoin, la définition de terminé (DoD), les MVP, les dépendances et l'approche avec l'utilisateur. **Ne jamais implémenter sans accord explicite.**
2. **Phase 2 — Travail par MVP successifs** : livrer de façon incrémentale, tester et valider localement dans l'environnement avant toute soumission ou proposition de clôture.
3. **Phase 3 — Revue humaine et clôture** : ne jamais marquer un item terminé (`[x]`) sans revue et validation explicite de l'utilisateur. Tout changement demandé après revue fait l'objet d'un nouvel item.

## 4. Contenus publics assistés par IA et contributions upstream

Règles applicables à tout contenu public (PR, issues, documentation externe, commits sur des dépôts tiers), inspirées de la référence publique Red Hat (*AI-Assisted Development: Supercharging the Open Source Way*) :

1. **Revue humaine obligatoire** : tout contenu assisté par IA doit être relu, compris, testé et validé par un humain avant publication (pas de « vibe coding »).
2. **Respect des politiques upstream** : lire le `CONTRIBUTING.md` du projet cible (DCO, CLA, format des commits, tests requis) et vérifier sa politique vis-à-vis des contributions assistées par IA. Si un projet interdit les contributions générées par IA, ne pas soumettre.
3. **Marquage et attribution** :
   - Signaler toute contribution substantielle assistée par IA (`Co-Authored-By` dans les commits, mention concise dans la PR ou l'article).
   - Distinguer les rôles `author`, `co-author`, `editor` et `reviewer`. **Ne jamais pré-remplir `reviewer`** : il n'est ajouté qu'après relecture humaine effective.
   - Ne pas apposer de notice de copyright sur un contenu substantiellement généré par IA sans apport créatif humain significatif.
   - Rester concis dans les descriptions de PR et de commits (pas de texte verbeux généré automatiquement).
   - **Convention de nommage `-ai`** : tout nouveau fichier généré à 100 % par IA (document `<titre>-ai-v<X.Y>[-dev].<ext>`, script `<nom>-ai.sh`, playbook `<nom>-ai.yml`, hors noms imposés par un outil ou contrat comme `AGENTS.md`, `SKILL.md`, `service_pod.yaml`) porte le suffixe `-ai` avant son extension ; les fichiers humains ou co-écrits restent sans suffixe.
4. **Vérification de provenance** : ne pas incorporer de sortie IA semblant reproduire substantiellement du matériel préexistant sans en avoir vérifié la source et la licence. En cas de doute, ne pas utiliser.
5. **Sécurité et qualité** : appliquer les mêmes exigences qu'au code écrit manuellement (absence de vulnérabilités OWASP Top 10, fiabilité technique vérifiée, absence de biais).

## 5. Protection des données sensibles et privilèges

- **Zéro donnée sensible en entrée comme en sortie** : interdiction absolue de fournir, écrire ou commiter des mots de passe, tokens, clés API, clés SSH privées, certificats privés, pull secrets, chemins absolus personnels, emails personnels, identifiants privés, adresses IP ou noms d'hôtes privés, données clients/partenaires ou contenu `nda`.
- **Contrôle systématique avant commit** : inspecter `git diff --cached` avant chaque commit pour vérifier l'absence de toute donnée sensible.
- **Gestion des secrets** : utiliser exclusivement des variables d'environnement, montages de secrets en lecture seule ou coffres chiffrés (ex. Ansible Vault) hors des dépôts versionnés — jamais en dur ni en argument CLI.
- **Zéro élévation de privilège autonome** : ne jamais exécuter `sudo`, `su`, `pkexec` ou tout mécanisme équivalent. Fournir le cas échéant la commande exacte en bloc monoligne à l'utilisateur.

## 6. Documentation et formats livrables

- **Sources versionnées** : documentation maintenue en Markdown avec front matter YAML standard (`title`, `subtitle`, `identifier`, `author`, `date`, `rights`, `lang`) compatible `pandoc` pour la génération **EPUB et PDF**.
- **Diagrammes** : lorsque le rendu PDF est ciblé, fournir des images PNG (ex. générées depuis `.mmd`) et éviter de laisser des blocs Mermaid bruts dans le Markdown final si le moteur PDF ne les rend pas.
- **Fiabilité technique** : ne jamais inventer ni deviner une commande, un module, un paquet ou une syntaxe ; consulter la documentation officielle ou vérifier par outil avant de conclure.
- **Format de sortie** :
  - Commandes utilisateur en bloc de code monoligne.
  - Tableaux Markdown pour les comparaisons et arbitrages.
  - Indiquer explicitement ce qui est fait et ce qui reste à faire.
  - Ne jamais prétendre une tâche terminée sans vérification effective.
