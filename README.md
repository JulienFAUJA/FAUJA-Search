# FAUJA Search

[Français](README.fr.md) · [Try a prompt](#prompts-to-try) · [Install](#install-on-windows-x64) · [Photo search](#find-photos-with-people) · [Benchmarks](#measurements)

**Find photos with people, Python declarations and text in local folders.** Ask your agent in plain language. FAUJA Search can return just the paths, a count, a line range or a signature. It runs locally on Windows x64 with its own Python runtime and both photo models.

[**Download the current skill from main**](https://github.com/JulienFAUJA/FAUJA-Search/archive/refs/heads/main.zip) · **v1.1.0b1** · [MPL-2.0](LICENSE) · [Third-party notices](package/licenses/NOTICE.txt)

## Prompts to try

Select `$fauja-search` in your agent, or ask it to use FAUJA Search. Point it at a folder you can search. These are **prompts for the agent**. You can paste them directly into chat.

| Français | English | Result |
|---|---|---|
| Recherche les images avec personnes. | Find images with people. | Matching image paths |
| Fais un premier tri de mes photos en mode Rapide. | Do a first pass over my photos in Fast mode. | Paths, 4 workers |
| Combien de photos contiennent une personne en mode Précision ? | How many photos show someone in Precision mode? | Photo count, 6 workers |
| Recherche les photos avec personnes en mode Précision avec 8 threads. | Find photos with people in Precision mode using 8 threads. | Paths, 8 workers |
| Y a-t-il au moins une photo avec une personne ? | Is there at least one photo with a person? | Yes or no |
| Recherche les fichiers avec fonctions Python. | List files that define Python functions. | One path per file |
| Donne-moi le nombre de lignes que prend la fonction nommée "blabla" dans mes projets. | How many lines does the function `blabla` span in my projects? | One length per definition |
| Où commence et où finit `blabla` dans `module.py` ? | Where does `blabla` start and end in `module.py`? | Inclusive lines |
| Donne-moi uniquement la signature de `blabla`. | Show only the signature of `blabla`. | Signature |
| Quels fichiers définissent la classe `Album` ? | Which files define the class `Album`? | File paths |
| Combien de fois le texte `TODO` apparaît-il dans `src` ? | Count occurrences of `TODO` under `src`. | Occurrence count |
| Donne-moi les fichiers et les lignes contenant `TODO` ou `FIXME`. | Show paths and line numbers for `TODO` or `FIXME`. | Locations |
| Affiche les dimensions des PNG de ce dossier. | Show the dimensions of the PNGs in this folder. | Path, width and height |

Python queries use the syntax tree. A comment or string containing `def blabla` does not count. A function's span runs from `def` or `async def` through the last line of the definition, including intervening blank lines and comments. Decorators above it are excluded. If several definitions share a name, keep their paths, qualified names and start lines separate.

## Install on Windows x64

1. Download the [current source ZIP](https://github.com/JulienFAUJA/FAUJA-Search/archive/refs/heads/main.zip) or clone this repository. The older [v1.0.0 release](https://github.com/JulienFAUJA/FAUJA-Search/releases/tag/v1.0.0) contains code and text search only.
2. Extract the archive. From the extracted folder, copy the complete [`package/skills/fauja-search`](package/skills/fauja-search) directory into your agent's skills directory. For Codex you can use `$HOME/.agents/skills/fauja-search`. Keep `bin` and `references` together. Keep the [package license notices](package/licenses/NOTICE.txt) with any redistribution.
3. Start a new agent session and select `$fauja-search`. For a direct check, run the following from the repository root in PowerShell.

```powershell
$search = (Resolve-Path '.\package\skills\fauja-search\bin\fauja-search.exe').Path
& $search --version
```

No separate FAUJA app, Python installation, GPU, account or API key is required. Photo search uses the [Microsoft Visual C++ x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist). If Windows reports a missing runtime, install the current x64 Redistributable from Microsoft. Text and code searches do not load the photo module.

## Find photos with people

![FAUJA Search selects two illustrated photos with people. Fast uses 4 workers and Precision uses 6. Either can use up to 8.](docs/illustrations/en-people.png)

| Profile | Suggested use | Default | Model | JPEG decode |
|---|---|---:|---|---|
| Fast / Rapide | First pass through a large album | 4 workers | SSD MobileNet V2 INT8, 3.80 MB | Quarter width and height for large upright JPEGs |
| Precision / Précision | Reduce missed photos and false alarms | 6 workers | EfficientDet-Lite0 INT8, 4.48 MB | Full size |

Choose **1–8 photo workers**. If your goal is unclear, the agent asks which profile to use. The models estimate whether at least one person is visible. They do not identify people or count individuals. Review matches before taking action.

The filter reads the first frame of JPEG, MPO, PNG, BMP, GIF and TIFF files. Fast reduces upright JPEGs of at least 5 megapixels with both sides at least 2,000 pixels. Both profiles flag unreadable candidates. See the [photo guide](package/skills/fauja-search/references/photos.md) for limits and partial results.

## Direct examples

From the repository root in PowerShell 7.3+, set `$root` to a folder you are authorized to search. Run the line that answers your question.

```powershell
$search = (Resolve-Path '.\package\skills\fauja-search\bin\fauja-search.exe').Path
$root = (Resolve-Path '.').Path
$photos = 'IMAGE DESTINATION="." FICHIER EXTENSION=["jpg","jpeg","jpe","mpo","png","bmp","gif","tif","tiff"]'

& $search modux --search $photos --root $root --people rapide --return FICHIERS
& $search modux --search $photos --root $root --people precision --people-workers 8 --return NB_FICHIERS
& $search modux --search 'CHERCHER DESTINATION="." CODE TYPE=FONCTION' --root $root --return FICHIERS
& $search modux --search 'CHERCHER DESTINATION="." CODE TYPE=FONCTION NOM="blabla"' --root $root --return SOURCE --return NOM_QUALIFIE --return NB_LIGNES
```

The CLI emits UTF-8 JSON. Exit 3 means the answer is partial, 2 means an error, and 130 means cancellation. See the [skill instructions](package/skills/fauja-search/SKILL.md) and [structured query examples](package/skills/fauja-search/references/structured-search.md).

## Measurements

On a labeled set of **181 HD JPEGs**, Fast found **100 of 104** photos with people and flagged **27 of 77** negatives. Precision found **103 of 104** and flagged **17 of 77** negatives. These are results on one set. [See the CPU times, memory use and method](docs/photo-benchmark.md).

For compatible text queries, the native path uses AVX2 and POPCNT. Other queries use the bundled FAUJA engine. In a separate synthetic test on 257 files, a scalar count took 5 output bytes, compared with 773 bytes for per-file Ripgrep counts. Aggregation can make either tool concise. Ripgrep was faster in both end-to-end literal tests. [Method](package/BENCHMARK.md) · [Raw data](docs/benchmark.json)

## Source and verification

Run `python -B -m unittest discover -s tests -v` from the repository root on Windows x64. See [launcher source](src/), [build instructions](package/licenses/source/BUILD-LAUNCHERS.txt), [FAUJA engine](package/skills/fauja-search/bin/engine), [photo source and build](package/skills/fauja-search/bin/photos/src/README.md) and [model provenance](package/skills/fauja-search/bin/photos/NOTICE.md).

Based on [FAUJA](https://github.com/JulienFAUJA/FAUJA). Covered source uses MPL-2.0. Dependencies retain their own licenses. This software is based in part on the work of the Independent JPEG Group.
