Synthetic benchmark, Windows x64, 6 alternating fresh process runs for native/Ripgrep, 3 for standard. Shared computer, OS caches not purged. Same literal, same scalar, no personal data. Ripgrep output per file is summed by the measurement harness; a separate shell aggregation can also return a scalar.

| Corpus | Native | Ripgrep | Standard facade | Native/Ripgrep output |
|---|---:|---:|---:|---:|
| single (1 files; 5131264 bytes) | 26.06 ms | 11.39 ms | 1734.03 ms | 5 / 5 bytes |
| directory (257 files; 25656320 bytes) | 87.95 ms | 37.21 ms | 1762.42 ms | 5 / 773 bytes |

The native executable returned the same count in all comparisons. In these two end-to-end tests, Ripgrep was faster. The direct full-search path returned only the requested fact; a compact Ripgrep pipeline can also achieve similar output. Results depend on workload.
