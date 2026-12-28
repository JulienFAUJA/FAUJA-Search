# 🔎 FAUJA Search

**Find the answer, not the entire file.** A standalone local search skill for coding agents, powered by FAUJA. Return an exact count, source location, signature or selected fields instead of sending verbose listings into the context.

[![Version](https://img.shields.io/badge/version-1.0.0-blue)](https://github.com/JulienFAUJA/FAUJA-Search/releases/tag/v1.0.0)
[![Windows x64](https://img.shields.io/badge/platform-Windows%20x64-0078D6)](https://github.com/JulienFAUJA/FAUJA-Search/releases/tag/v1.0.0)
[![License](https://img.shields.io/badge/license-MPL--2.0-green)](LICENSE)

## 🚀 Get started

1. Download the [Windows x64 release ZIP](https://github.com/JulienFAUJA/FAUJA-Search/releases/download/v1.0.0/FAUJA-Search-1.0.0-windows-x64.zip), not GitHub's automatic source archive.
2. Extract it and copy **skills/fauja-search** into your local coding agent's skills directory (for Codex, typically `$HOME/.codex/skills`, or the `skills` directory under your configured `CODEX_HOME`).
3. In a new agent session, select **fauja-search** or ask it to use FAUJA Search. No FAUJA installation, additional Python installation, MCP server or API key is required.

The same portable skill directory is available in [package/skills/fauja-search](package/skills/fauja-search). See its [SKILL.md](package/skills/fauja-search/SKILL.md) and [structured search reference](package/skills/fauja-search/references/structured-search.md).

## ✨ What it does

- Exact literal and regex search, with a native AVX2 fast path for compatible queries.
- Targeted scalar output: existence, occurrence count, matching files and matching lines.
- Python declaration search: start and end lines, ranges, signatures and selected fields.
- Preserves ambiguous matches. Falls back to the existing FAUJA search engine when the native path does not support a request.
- Searches authorized local directories only; no indexing service, account or telemetry.

### Example (PowerShell)

From the extracted package directory, count a literal in an authorized source folder:

```powershell
& ".\skills\fauja-search\bin\fauja-native.exe" --root "src" --literal "example" --return NB_OCCURRENCES
```

Find the inclusive end line of a Python function:

```powershell
& ".\skills\fauja-search\bin\fauja-search.exe" modux --search 'CHERCHER DESTINATION="module.py" CODE TYPE=FONCTION NOM="read"' --root "src" --return LIGNE_FIN
```

## ⚡ Performance and context savings

Output is targeted to the requested fact. This can reduce the tokens consumed by verbose search results. The native engine can accelerate compatible searches; actual performance depends on the query and corpus. In the two standalone end-to-end literal tests, Ripgrep was faster. The directory count returned 5 bytes instead of 773 bytes of per-file Ripgrep results; this is an output-size comparison, not a measured token percentage. Ripgrep can also aggregate results.

See the [benchmark methodology and measurements](package/BENCHMARK.md) and the [raw synthetic measurements](docs/benchmark.json).

## 🛠️ Source and verification

Windows x64; native acceleration requires AVX2 and POPCNT. See [launcher build instructions](package/licenses/source/BUILD-LAUNCHERS.txt), [matching source](src/), [engine sources shipped with the skill](package/skills/fauja-search/bin/engine), [tests](tests/test_package.py), and [license notices](package/licenses/NOTICE.txt). Run the package tests with `python -B -m unittest discover -s tests -v` from the checkout.

FAUJA Search is based on [FAUJA](https://github.com/JulienFAUJA/FAUJA). Covered source is MPL-2.0; dependencies retain their respective licenses. This is an independent skill, not an OpenAI-endorsed product. Audio transcription is not included in v1.
