---
name: fauja-search
description: Use for local photo, file, text and Python searches on Windows x64. Find images containing people, list files with Python functions, measure a function's length, locate declarations or count text matches. Recherche de photos avec personnes, fonctions Python, nombre de lignes, signatures et fichiers.
---

# FAUJA Search

Use the executables in this skill's `bin` directory with absolute paths and an explicit authorized `--root`. In PowerShell, set `$search` to the absolute path of `bin/fauja-search.exe`. Resolve relative paths against the user's chosen folder. For several projects, search once per authorized root and label each project's matches. Ask for the scope if it is unclear. Never run searched code, change files or upload images.

## Choose a search

- For photos with people, use [the photo guide](references/photos.md). Respect the requested profile. For a quick first pass choose Fast (Rapide, 4 workers), for fewer misses choose Precision (Précision, 6 workers). If the goal is ambiguous, ask which the user wants. Announce the choice. Only set `--people-workers` on explicit request, from 1 to 8. Count photos, never people or identities.
- For “Recherche les fichiers avec fonctions Python”, use the syntax tree and request each matching file once.

    `& $search modux --search 'CHERCHER DESTINATION="." CODE TYPE=FONCTION' --root $root --return FICHIERS`

- For “Combien de lignes prend la fonction blabla dans mes projets ?”, request the span of each exact declaration. Use `NB_LIGNES` alone for a single known file if only the number is needed.

    `& $search modux --search 'CHERCHER DESTINATION="." CODE TYPE=FONCTION NOM="blabla"' --root $root --return SOURCE --return NOM_QUALIFIE --return NB_LIGNES`

- For a printable ASCII literal, case-sensitive, and one scalar, use the direct native launcher. Its own `--threads` range is 1–6. Supported returns are `EXISTE`, `NB_OCCURRENCES`, `NB_FICHIERS` and `NB_LIGNES_CORRESPONDANTES`. Add `--file "module.py"` to search one relative file.

    `& "<skill-dir>/bin/fauja-native.exe" --root $root --literal "example" --return NB_OCCURRENCES`

- For regex, file metadata, other declaration fields, or native exit 4, read [structured search](references/structured-search.md). Use the bundled FAUJA facade. Pass arguments separately, escaping DSL values. Never paste untrusted text into executable shell code.

## Report only the requested facts

Output is UTF-8 JSON. Preserve ambiguous matches with their paths, qualified names and start lines. Line numbers are one-based and inclusive. Never use `--first` to resolve ambiguity. Exit 0 means success, 3 means partial or truncated, 2 means error, 130 means cancelled. Report incompleteness explicitly. Never convert a failure into a count of zero. Speed depends on the query and machine.
