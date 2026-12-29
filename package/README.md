# FAUJA Search v1.1.0b1

Local code, text and photo search on Windows x64. Copy the complete [fauja-search](skills/fauja-search) directory into your agent's skills folder, start a new session and select `$fauja-search`. Specify a folder you are authorized to search.

| Try asking | Result |
|---|---|
| Recherche les images avec personnes. | Paths of photos likely to contain a person |
| Recherche les fichiers avec fonctions Python. | One path per matching file |
| Donne-moi le nombre de lignes que prend la fonction nommée "blabla" dans mes projets. | Length of each matching definition |
| Count occurrences of TODO in src. | A scalar count |

Choose Fast / Rapide (4 photo workers) or Precision / Précision (6). Ask for 1 to 8 if needed. The [photo guide](skills/fauja-search/references/photos.md) explains formats and limits. The detector estimates presence and can make mistakes. Review results before sorting.

The portable launcher uses isolated CPython, the FAUJA search facade and optionally LiteRT on CPU. The separate native text launcher uses AVX2 and POPCNT when supported. No FAUJA application, GPU, external inference service or account required. If the photo library cannot load, check the [Microsoft Visual C++ x64 Redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist). All searches are read-only.

[Instructions](skills/fauja-search/SKILL.md) · [Query reference](skills/fauja-search/references/structured-search.md) · [Text benchmark](BENCHMARK.md) · [Project](https://github.com/JulienFAUJA/FAUJA-Search) · [Notices](licenses/NOTICE.txt) · [Photo licenses](skills/fauja-search/bin/photos/NOTICE.md)

This software is based in part on the work of the Independent JPEG Group.
