# Structured search

Use the bundled `bin/fauja-search.exe` for regular expressions, declarations and file projections. It exposes the read-only FAUJA search facade. Run a single search per authorized root. In these PowerShell 7.3+ examples, `$search` is the absolute executable path and `$root` is the authorized folder.

Inspect one provider when you need its supported fields.

```powershell
& $search --search-capabilities code
& $search --search-capabilities regex
& $search --search-capabilities files
```

## Python declarations

```powershell
& $search modux --search 'CHERCHER DESTINATION="." CODE TYPE=FONCTION' --root $root --return FICHIERS
& $search modux --search 'CHERCHER DESTINATION="." CODE TYPE=FONCTION NOM="blabla"' --root $root --return SOURCE --return NOM_QUALIFIE --return NB_LIGNES
& $search modux --search 'CHERCHER DESTINATION="module.py" CODE TYPE=FONCTION NOM="blabla"' --root $root --return LIGNE_DEBUT --return LIGNE_FIN
& $search modux --search 'CHERCHER DESTINATION="module.py" CODE TYPE=FONCTION NOM="blabla"' --root $root --return SIGNATURE
& $search modux --search 'CHERCHER DESTINATION="." CODE TYPE=CLASSE NOM="Album"' --root $root --return FICHIERS
```

`TYPE=FONCTION` includes Python functions, async functions, nested definitions and methods. Search each authorized project and keep its identity with the result. A unique match in an explicit file can be a scalar. Ambiguous results include disambiguating fields. Do not select the first homonym. `NB_LIGNES` is `LIGNE_FIN - LIGNE_DEBUT + 1`. The span starts on the declaration line, excludes preceding decorators and counts blank lines and comments within the span.

## Text and files

```powershell
& $search modux --search 'REGEX MOTIF="TODO|FIXME" SOURCE DOSSIER="." RECURSIF="VRAI"' --root $root --return SOURCE --return LIGNE
& $search modux --search 'REGEX MOTIF="example" SOURCE DOSSIER="." RECURSIF="VRAI"' --root $root --return NB_OCCURRENCES
& $search modux --search 'IMAGE DESTINATION="." FICHIER EXTENSION=["png"]' --root $root --return SOURCE --return WIDTH --return HEIGHT
```

Route compatible literal scalars to `fauja-native.exe` first. If it returns 4, use the standard executable with a properly escaped regex literal and the same scope. Pass arguments separately and escape DSL string values. Never concatenate untrusted input into shell code. Use [the photo filter](photos.md) only to check person presence.

## FAUJA file or stdin

For complex quoting, provide one UTF-8 query via `--search -` on stdin or `--search query.fauja` without `modux`. Pass `--root` and `--return` on the command line. In a FAUJA script, use the indented form.

```text
CHERCHER:
    .DESTINATION: "module.py"
    .CODE:
        .TYPE: FONCTION
        .NOM: "blabla"
```

Use `--max-bytes 8192` or an appropriate `--limit` for lists. Never truncate a scalar count. Exit 0 indicates success, 3 partial output, 2 an error and 130 cancellation. Report partial results. Use `--diagnostics` only for troubleshooting. A compact result can reduce output tokens. Any speed comparison requires equal queries and results.
