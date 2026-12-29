# Photo search on 181 HD JPEGs

FAUJA Search v1.1.0b1 · Windows x64 · AMD Ryzen 5 2600 · CPU only

**The two profiles make different trade-offs.** On this set, Fast shortened the first pass and Precision reduced the number of missed photos and false alarms. Changing the worker limit left every file decision and the output order unchanged within a profile.

## Labeled results

The set contains 181 full-size JPEGs from the [WordPress Photo Directory](https://wordpress.org/photos/), individually checked for [CC0](https://creativecommons.org/publicdomain/zero/1.0/) and verified against their recorded SHA-256 values. Total compressed size was 840,130,433 bytes. The local labels mark 104 photos with at least one person and 77 without. The unit is a photo. A group counts as one positive.

| Profile | True positives | Misses | False positives | True negatives | Returned paths |
|---|---:|---:|---:|---:|---:|
| Fast | 100 | 4 | 27 | 50 | 127 |
| Precision | 103 | 1 | 17 | 60 | 120 |

The 0.12 threshold favors recall. The profiles were chosen using earlier measurements on this collection. These numbers describe this set and are not an independent estimate for other albums.

## Elapsed time and memory

Three fresh CLI processes per configuration on a shared machine, alternating forward and reverse order across rounds. Each process loaded its selected model, enumerated the same directory, read and decoded the files, ran inference and wrote the matching relative paths as JSON. OS caches were not purged. The first run includes process startup but does not establish a cold disk cache. All 12 outputs were checked file by file against the corresponding MediaPipe reference. The benchmark reports peak Windows process working set, including runtime and decoder memory. The worker setting limits concurrent photo jobs. Windows can create additional system threads.

| Profile | Workers | Seconds per pass | Median | Highest peak | JSON bytes |
|---|---:|---|---:|---:|---:|
| Fast | **4** | 13.761 / 15.133 / 17.535 | 15.133 s | 423 MiB | 1,249 |
| Fast | 8 | 12.538 / 10.752 / 13.378 | 12.538 s | 604 MiB | 1,249 |
| Precision | **6** | 18.569 / 16.893 / 18.923 | 18.569 s | 761 MiB | 1,180 |
| Precision | 8 | 17.197 / 16.164 / 16.398 | 16.398 s | 799 MiB | 1,180 |

These timings are specific to the machine and workload. The two profiles use different models and decoding policies. The table cannot isolate the effect of JPEG downscaling. Output size varies with the actual names and paths.

## Try it on an authorized folder

From the repository root, set `$root` to a local JPEG directory and time the full launcher. Keep the same files, output fields and order checks when comparing worker counts. No test photos or user paths ship in this repository.

```powershell
$search = (Resolve-Path '.\package\skills\fauja-search\bin\fauja-search.exe').Path
$query = 'IMAGE DESTINATION="." FICHIER EXTENSION=["jpg","jpeg"]'
foreach ($mode in 'rapide','precision') {
    $reference = $null
    foreach ($override in 0,8) {
        $options = @()
        if ($override) { $options = @('--people-workers', $override) }
        $timer = [Diagnostics.Stopwatch]::StartNew()
        $json = & $search modux --search $query --root $root --people $mode --return FICHIERS @options
        $timer.Stop()
        if ($LASTEXITCODE -ne 0) { throw 'Incomplete search' }
        if ($null -ne $reference -and $json -cne $reference) { throw 'Different paths' }
        $reference = $json
        [pscustomobject]@{ Mode=$mode; Workers=if ($override) { 8 } else { 'default' }; Seconds=$timer.Elapsed.TotalSeconds }
    }
}
```

See [profile selection and limits](../package/skills/fauja-search/references/photos.md) and [model provenance](../package/skills/fauja-search/bin/photos/NOTICE.md).
