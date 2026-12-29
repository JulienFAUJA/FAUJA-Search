# Find photos with people

The local Windows x64 filter estimates whether the first frame contains **at least one person**. It cannot identify anyone, count individuals or guarantee that a photo contains no people. Never delete or exclude files permanently based on a prediction. No cloud API, GPU, separate model download or installed Python is needed.

| User goal | Option | Default photo workers | CPU detector |
|---|---|---:|---|
| “Fais un premier tri de mes photos.” | `--people rapide` or `--people fast` | 4 | SSD MobileNet V2 INT8 |
| “Je veux limiter les oublis.” | `--people precision` or `--people précision` | 6 | EfficientDet-Lite0 INT8 |

An explicit mode wins. If the goal is unclear, ask “Rapide pour un premier tri, ou Précision pour limiter les oublis ?” Use the agent's conversation language. Keep the profile for that query only. Leave `--people-workers` unset for the default. Accept 1 through 8 when requested, even on a large machine. An early-exit `EXISTE` or `--first` uses a single worker. These numbers concern photo workers, not the total number of OS threads in the process.

## Commands

In PowerShell 7.3+ set `$search` to the absolute path of this skill's `bin/fauja-search.exe` and `$root` to an authorized directory. Pass these as separate arguments. The search is recursive. This list explicitly selects the supported file extensions.

```powershell
$photos = 'IMAGE DESTINATION="." FICHIER EXTENSION=["jpg","jpeg","jpe","mpo","png","bmp","gif","tif","tiff"]'
& $search modux --search $photos --root $root --people rapide --return FICHIERS
& $search modux --search $photos --root $root --people precision --return NB_FICHIERS
& $search modux --search $photos --root $root --people precision --people-workers 8 --return FICHIERS
& $search modux --search $photos --root $root --people rapide --return EXISTE
```

Use only the one command that answers the question. For photo paths plus dimensions, request `--return SOURCE --return WIDTH --return HEIGHT`. Unsupported dimension metadata may be null. A path is relative to `$root`. A count is the number of matching files. `--limit` and `--max-bytes` bound list output. For diagnostics only, `--diagnostics` adds the CPU backend and selected worker limit to stderr.

The standard launcher also accepts a UTF-8 FAUJA query file, or `--search -` with these bytes on stdin. Keep the flags outside the query. This example restricts the scan to JPEGs.

```text
IMAGE:
    .DESTINATION: "."
    .FICHIER:
        .EXTENSION: ["jpg","jpeg"]
```

## What to report

- JPEG, JPE, MPO, PNG, BMP, GIF and TIFF use their first frame or page. The JPEG decoder accepts 8-bit RGB-compatible files. JPEG and TIFF EXIF orientation is applied. Mention the format scope when asked to search all photos, especially if other formats may be present.
- Fast requests quarter width and height in the JPEG decoder only for upright images with at least 5 million pixels and a shorter side of at least 2,000 pixels. Precision starts from the full decode. Each model samples its own fixed input size. Both profiles use a 0.12 presence threshold and can miss people or flag scenery.
- Each file is limited to 64 MiB compressed, 64 million pixels and 65,535 pixels per side. More workers can use substantially more RAM. For memory pressure, suggest a lower worker count.
- An unreadable or unsupported candidate makes lists partial (exit 3, at most eight sample paths in `skipped`). A count or negative existence check that cannot be established fails (exit 2). A confirmed hit proves existence. Never claim a complete count from a partial list.
- A missing or damaged module is an error. Keep the user's mode. On Windows check the complete skill folder and the current Microsoft Visual C++ x64 Redistributable. Do not fetch a model, install software, or switch modes silently.
