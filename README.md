# 🔎 FAUJA Search [SKILL]

**An AI agent skill for Codex and compatible local coding agents that reduces unnecessary code-search tokens.**

Give your AI agent the answer instead of a wall of search results. FAUJA Search uses a native C/C++ AVX2 search engine and FAUJA's structured queries to return precisely the fact the agent needs. Keep more of your context window for reasoning, editing and testing.

[**Download the AI agent skill for Windows x64**](https://github.com/JulienFAUJA/FAUJA-Search/releases/download/v1.0.0/FAUJA-Search-1.0.0-windows-x64.zip) · No cloud API · No separate FAUJA installation.

[![Version](https://img.shields.io/badge/version-1.0.0-blue)](https://github.com/JulienFAUJA/FAUJA-Search/releases/tag/v1.0.0)
[![Windows x64](https://img.shields.io/badge/platform-Windows%20x64-0078D6)](https://github.com/JulienFAUJA/FAUJA-Search/releases/tag/v1.0.0)
[![License](https://img.shields.io/badge/license-MPL--2.0-green)](LICENSE)

## Why install this AI agent skill?

An agent often needs **one answer**, not hundreds of lines returned by a search tool.

| Ask your AI agent | FAUJA Search can return |
|---|---|
| Where does the Python function `read` end in `module.py`? | `3` (inclusive end line in the test fixture) |
| Count occurrences of this text in a source directory. | `5120` (the measured synthetic directory count) |
| Does this literal exist? | `true` or `false` |
| Find a function's start/end lines or signature. | Only the requested fields |

**Measured example:** counting the same literal across 257 synthetic files returned **5 bytes instead of 773 bytes** of unaggregated Ripgrep output: **99.35% less output text by bytes**. Fewer output bytes can mean fewer context tokens; exact token savings depend on the tokenizer and query. Ripgrep can also compress its output with an aggregation step.

The skill tells the agent which search backend and return fields to choose, so it avoids dumping source code when an exact answer is sufficient.

## 🚀 Get started

1. Download the [Windows x64 release ZIP](https://github.com/JulienFAUJA/FAUJA-Search/releases/download/v1.0.0/FAUJA-Search-1.0.0-windows-x64.zip), not GitHub's automatic source archive.
2. Extract it and copy **skills/fauja-search** into your local coding agent's skills directory (for Codex, typically `$HOME/.codex/skills`, or the `skills` directory under your configured `CODEX_HOME`).
3. In a new agent session, select **fauja-search** or ask your AI agent to use the FAUJA Search skill for targeted code searches. No FAUJA installation, additional Python installation, MCP server or API key is required.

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

The native fast path uses C/C++, AVX2 and multithreading for compatible searches. Structured queries use the FAUJA engine and fall back when necessary. Actual speed depends on the query and corpus; Ripgrep was faster in the two standalone end-to-end literal tests. No blanket speedup or token-saving percentage is claimed.

See the [benchmark methodology and measurements](package/BENCHMARK.md) and the [raw synthetic measurements](docs/benchmark.json).

## 🛠️ Source and verification

Windows x64; native acceleration requires AVX2 and POPCNT. See [launcher build instructions](package/licenses/source/BUILD-LAUNCHERS.txt), [matching source](src/), [engine sources shipped with the skill](package/skills/fauja-search/bin/engine), [tests](tests/test_package.py), and [license notices](package/licenses/NOTICE.txt). Run the package tests with `python -B -m unittest discover -s tests -v` from the checkout.

FAUJA Search is based on [FAUJA](https://github.com/JulienFAUJA/FAUJA). Covered source is MPL-2.0; dependencies retain their respective licenses. This is an independent skill, not an OpenAI-endorsed product. Audio transcription is not included in v1.
