---
name: fauja-search
description: Use when a Windows local coding or file-search task needs an exact count, match location, Python declaration range, signature, or selected result fields instead of a verbose listing.
---

# FAUJA Search

Windows x64 local only. Resolve the skill directory; invoke its executables with absolute paths and an explicit authorized directory as --root. Do not execute searched code, search outside scope, or upload results.

For a printable ASCII literal (case-sensitive) and one scalar, use the direct DLL launcher:

    & "<skill-dir>/bin/fauja-native.exe" --root "src" --literal "example" --return NB_OCCURRENCES

Scalar returns: EXISTE, NB_OCCURRENCES, NB_FICHIERS, NB_LIGNES_CORRESPONDANTES. Optional --file "module.py" relative to root; otherwise recursive. Optional --threads 1 through 6. Exit 4: retry using the standard engine; exit 2: invalid query. Never equate failure with zero.

For regex, Python declarations, or selected fields, read references/structured-search.md and use bin/fauja-search.exe. Example:

    & "<skill-dir>/bin/fauja-search.exe" modux --search 'CHERCHER DESTINATION="module.py" CODE TYPE=FONCTION NOM="read"' --root "src" --return LIGNE_FIN

Return only the requested fact. Preserve ambiguity. Exit 3 means partial; 0 means success. Lines are one-based, ending inclusively. Use the smallest output that answers the question. Native acceleration is workload-dependent; avoid universal speed claims.
