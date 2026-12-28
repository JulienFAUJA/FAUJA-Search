# FAUJA Search
**Native-accelerated local search with compact, targeted results.**
A standalone Windows x64 skill for code and text searches, based on the open FAUJA language search engine. No FAUJA installation or MCP server required.

## Use
Install the skill in a supported local agent; explicitly select fauja-search. See skills/fauja-search/SKILL.md for exact arguments and examples. The native executable calls the AVX2 DLL directly for supported ASCII literal scalars. The standard executable embeds an isolated Python runtime and uses the existing FAUJA facade, including native regex projections and Python AST search. It does not expose the ordinary script interpreter. The supported root must be selected by the user or already part of the authorized workspace.

## Performance
Returns only the requested fact or fields, such as a function's inclusive end line, with no verbose source dump. The standalone direct literal launcher is measured end-to-end including startup. It does not beat Ripgrep on every workload; see the benchmark evidence. For an ambiguous name, a short list preserves disambiguating identity. Other tools may also produce concise output. No universal speed or token-saving percentage is claimed.

## Platform and privacy
Windows x64, AVX2+POPCNT for native acceleration. On an unsupported processor or rejected native input, use the standard launcher (classic search). Nothing here installs FAUJA, uses the web, uploads files, or opens media. The host agent's normal permissions apply. No account or telemetry needed by the search tools. Use only authorized local files.

## Source and licenses
FAUJA search components: MPL 2.0, matching source included; native PCRE2, runtime and compiler notices retained (see licenses/ and skills/fauja-search/bin/runtime/LICENSE.txt). Learn more: https://github.com/JulienFAUJA/FAUJA.
