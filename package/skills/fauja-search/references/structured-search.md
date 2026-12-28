# Structured search reference

For regular expressions, declarations and structured returns, use fauja-search.exe. It embeds the public FAUJA read-only search facade, dispatches fully compatible regex projections to the DLL, and falls back to the established engine otherwise. Ask for capabilities of only the relevant provider when uncertain:

    & "<skill-dir>/bin/fauja-search.exe" --search-capabilities code
    & "<skill-dir>/bin/fauja-search.exe" --search-capabilities regex

Examples (PowerShell):

    & "<skill-dir>/bin/fauja-search.exe" modux --search 'CHERCHER DESTINATION="module.py" CODE TYPE=FONCTION NOM="read"' --root "src" --return LIGNE_FIN
    & "<skill-dir>/bin/fauja-search.exe" modux --search 'CHERCHER DESTINATION="module.py" CODE TYPE=FONCTION NOM="read"' --root "src" --return LIGNE_DEBUT --return LIGNE_FIN
    & "<skill-dir>/bin/fauja-search.exe" modux --search 'REGEX MOTIF="example" SOURCE DOSSIER="." RECURSIF="VRAI"' --root "src" --return NB_OCCURRENCES

Use single concrete root and one query per call. For simple literals unsupported by the native launcher, use a properly escaped regex literal with the standard engine. Do not concatenate untrusted input into shell code: pass arguments separately and escape DSL string values. Use FAUJA script notation on stdin with --search - (without modux) when quoting becomes complex; for example:

    CHERCHER:
        .DESTINATION: "module.py"
        .CODE:
            .TYPE: FONCTION
            .NOM: "read"

Use --max-bytes 8192 and a suitable --limit for lists where needed; scalar counts must not be truncated. Use --diagnostics only to troubleshoot backend selection (stderr). Output is UTF-8 JSON. Lines are one-based; end lines are inclusive. A unique declaration in an explicit file can return a number. For ambiguous names, retain the returned relative paths, qualified names and locations, and ask which if needed. Empty list is no match only on success. Exit 0 = success, 3 = incomplete/truncated (report this), 2 = error, 130 = cancelled. Never use an ambiguous first match as proof.

Compare speed only for equal queries and results. Compact fields reduce tokens relative to verbose output but other tools can also return compact outputs. Use native acceleration only for compatible requests; report limitations instead of inventing a speedup.
