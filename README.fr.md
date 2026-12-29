# FAUJA Search

[English](README.md) · [Exemples de prompts](#exemples-de-prompts) · [Installation](#installation) · [Recherche de photos](#recherche-de-photos)

**Retrouvez les photos où figurent des personnes, les fonctions Python et les passages de texte dans vos dossiers.** Demandez à votre agent un nombre, une liste de fichiers ou quelques lignes précises. FAUJA Search s’exécute en local sous Windows x64, avec Python et les deux modèles photo inclus.

[**Télécharger la version actuelle sur GitHub**](https://github.com/JulienFAUJA/FAUJA-Search/archive/refs/heads/main.zip) · **v1.1.0b1** · [Licence](LICENSE)

## Exemples de prompts

Sélectionnez `$fauja-search` dans votre agent ou demandez-lui d’utiliser FAUJA Search. Indiquez le dossier autorisé, puis écrivez votre demande en français.

| Ce que vous pouvez demander | Réponse attendue |
|---|---|
| Recherche les images avec personnes. | Les chemins des images retenues |
| Fais un premier tri de cet album en mode Rapide. | Une liste de photos, avec 4 threads par défaut |
| Combien de photos contiennent une personne en mode Précision ? | Un nombre de fichiers, avec 6 threads par défaut |
| Utilise le mode Précision avec 8 threads pour retrouver les photos avec personnes. | Les chemins des photos retenues |
| Y a-t-il au moins une photo où une personne apparaît ? | Oui ou non, dès que le résultat est établi |
| Recherche les fichiers avec fonctions Python. | Un chemin par fichier contenant au moins une définition |
| Donne-moi le nombre de lignes que prend la fonction nommée "blabla" dans mes projets. | Une longueur par définition, avec son fichier et son nom qualifié |
| Où commence et où finit la fonction `blabla` dans `module.py` ? | La première et la dernière ligne incluses |
| Donne-moi uniquement la signature de `blabla`. | La signature, sans le corps de la fonction |
| Quels fichiers définissent la classe `Album` ? | Les chemins des fichiers |
| Combien de fois le texte `TODO` apparaît-il dans `src` ? | Le nombre d’occurrences |
| Liste les fichiers et les lignes contenant `TODO` ou `FIXME`. | Un chemin et un numéro de ligne pour chaque résultat |
| Donne-moi les dimensions des PNG de ce dossier. | Le chemin, la largeur et la hauteur |

FAUJA lit l’arbre syntaxique Python. Il distingue les déclarations des commentaires et des chaînes de caractères. Le calcul part de `def` ou `async def` et va jusqu’à la dernière ligne de la définition incluse. Il compte les commentaires et les lignes vides entre ces deux bornes, en excluant les décorateurs qui précèdent la déclaration.

Si une fonction et une méthode portent le même nom, l’agent présente les deux résultats séparément. Par exemple, `alpha.py` peut contenir `blabla` sur 4 lignes et `autre/été.py` peut contenir `A.blabla` sur 2 lignes.

## Installation

1. Téléchargez [l’archive de la branche principale](https://github.com/JulienFAUJA/FAUJA-Search/archive/refs/heads/main.zip) et décompressez-la. L’ancienne [version v1.0.0](https://github.com/JulienFAUJA/FAUJA-Search/releases/tag/v1.0.0) couvre uniquement le code et le texte.
2. Copiez le dossier complet [`package/skills/fauja-search`](package/skills/fauja-search) dans le répertoire des skills de votre agent. Pour Codex, vous pouvez utiliser `$HOME/.agents/skills/fauja-search`. Gardez les sous-dossiers `bin` et `references` ensemble.
3. Démarrez une nouvelle session et sélectionnez `$fauja-search`. Le programme s’utilise sans installation séparée de FAUJA, de Python ou d’un modèle. Aucune carte graphique n’est requise.

Le module photo utilise le [redistribuable Microsoft Visual C++ x64](https://learn.microsoft.com/fr-fr/cpp/windows/latest-supported-vc-redist). Si Windows signale qu’il manque, utilisez la version x64 actuelle fournie par Microsoft. La recherche de texte et de code reste indépendante de ce module.

## Recherche de photos

![Deux images avec des personnes sont cochées sur quatre scènes. Rapide utilise 4 threads, Précision 6 et les deux acceptent jusqu’à 8 threads.](docs/illustrations/fr-people.png)

| Mode | Usage | Par défaut | Modèle | Décodage des JPEG |
|---|---|---:|---|---|
| **Rapide** | Dégrossir un album volumineux | 4 threads | SSD MobileNet V2 INT8, 3,80 Mo | Quart de la largeur et de la hauteur sur les grands JPEG droits |
| **Précision** | Limiter les oublis et les fausses alertes | 6 threads | EfficientDet-Lite0 INT8, 4,48 Mo | Pleine résolution |

Vous pouvez choisir **de 1 à 8 threads** dans les deux modes. Si votre objectif n’est pas clair, l’agent vous propose les deux profils. Une recherche d’existence s’arrête au premier résultat confirmé et travaille alors sur un seul thread.

Le filtre estime si au moins une personne est visible. Il ne l’identifie pas et ne compte pas les individus. Sur **181 photos HD**, Rapide a retrouvé **100 des 104** photos positives et signalé à tort **27 des 77** autres. Précision en a retrouvé **103 sur 104**, avec **17 fausses alertes**. Vérifiez les résultats avant toute décision de tri. [Mesures de temps et de mémoire](docs/photo-benchmark.md)

Le module lit la première vue des JPEG, MPO, PNG, BMP, GIF et TIFF. La réduction concerne les JPEG sans rotation d’au moins 5 millions de pixels dont le petit côté atteint 2 000 pixels. Les limites sont de 64 Mio par fichier, 64 millions de pixels et 65 535 pixels par côté. Une image illisible peut rendre la liste partielle ou empêcher un comptage fiable.

## Vérification en ligne de commande

Dans PowerShell 7.3 ou ultérieur, depuis la racine du dépôt extrait, adaptez `$root` au dossier autorisé. Exécutez la commande correspondant à votre besoin.

```powershell
$search = (Resolve-Path '.\package\skills\fauja-search\bin\fauja-search.exe').Path
$root = (Resolve-Path '.').Path
$photos = 'IMAGE DESTINATION="." FICHIER EXTENSION=["jpg","jpeg","jpe","mpo","png","bmp","gif","tif","tiff"]'

& $search --version
& $search modux --search $photos --root $root --people rapide --return FICHIERS
& $search modux --search $photos --root $root --people precision --people-workers 8 --return NB_FICHIERS
& $search modux --search 'CHERCHER DESTINATION="." CODE TYPE=FONCTION' --root $root --return FICHIERS
& $search modux --search 'CHERCHER DESTINATION="." CODE TYPE=FONCTION NOM="blabla"' --root $root --return SOURCE --return NOM_QUALIFIE --return NB_LIGNES
```

Le résultat est en JSON UTF-8. Le code de sortie 3 indique une réponse partielle, 2 une erreur et 130 une annulation. [Guide photo](package/skills/fauja-search/references/photos.md) · [Commandes structurées](package/skills/fauja-search/references/structured-search.md) · [Sources](package/skills/fauja-search/bin/photos/src/) · [Licences](package/licenses/NOTICE.txt)

Ce logiciel repose en partie sur les travaux de l’Independent JPEG Group.
