# SPDX-License-Identifier: MPL-2.0
"""Recherche de motifs dans les sources de texte FAUJA."""

import ast
from bisect import bisect_left
from datetime import date
from html.parser import HTMLParser
from ipaddress import ip_address
import json
import re
import sqlite3
from contextlib import closing
from urllib.parse import urlsplit
from urllib.request import urlopen

from .core import FaujaError
from .environment import config_path
from .file_ops import _path
from .python_imports import _parameters
from .vocabulary import ATTRIBUTES, spellings
from .value_expressions import compile_value, is_expression


_IP = r"(?:[0-9]{1,3}\.){3}[0-9]{1,3}|[0-9a-f]{0,4}:[0-9a-f:]+|::[0-9a-f:]*"
_URL = r"""https?://[^\s<>"']+"""
_DATE = r"(?<!\d)(?:\d{4}-\d{2}-\d{2}|\d{2}[/.-]\d{2}[/.-]\d{4})(?!\d)"
_PATTERNS = {
    "EMAIL": r"[\w.!#$%&'*+/=?^`{|}~-]+@[\w-]+(?:\.[\w-]+)+",
    "IP": rf"(?<![\w:.])(?:{_IP})(?![\w:.])",
    "IP_PORT": rf"(?<![\w:.])(?:\[(?:{_IP})\]|(?:[0-9]{{1,3}}\.){{3}}[0-9]{{1,3}}):\d{{1,5}}(?!\d)",
    "URL": _URL,
    "URL_COMPLETE": _URL,
    "TELEPHONE": r"(?<!\w)(?:\+[1-9]\d{0,2}(?:[ .-]?\d){7,12}|0[1-9](?:[ .-]?\d{2}){4})(?!\d)",
    "ADRESSE_POSTALE": r"(?m)^[ \t]*\d{1,5}[ \t]+(?:rue|avenue|boulevard|place|chemin|route)[ \t]+[^\r\n,]+(?:,[ \t]*\d{5}[ \t]+[^\r\n]+)?",
    "DATE": _DATE,
    "DATE_NAISSANCE": rf"(?:date de naissance\s*[:=]?|né(?:e)? le)\s*(?P<date>{_DATE})",
}
PATTERN_TYPES = (*_PATTERNS, "FONCTION_PYTHON")
_FILTERS = {"STARTSWITH": str.startswith, "CONTAINS": str.__contains__, "ENDSWITH": str.endswith}
_FIELDS = {
    spelling: canonical
    for canonical in ("PATTERN", "SOURCE", "FILE", "FOLDER", "SITE", "RECURSIVE",
                      "TYPE", "NAME", "SAVE", "RETURN", *_FILTERS)
    for spelling in spellings(canonical, ATTRIBUTES)[0]
}


def _fields(nodes):
    return {_FIELDS.get(node.name, node.name): node for node in nodes}


def _scalar(node):
    if not isinstance(node.value, str) or not node.value or node.children:
        raise FaujaError(node.line, 1, f".{node.name} exige une valeur texte")
    return node.value


def _profile():
    return config_path().with_name("regex-patterns.sqlite")


def _saved_patterns():
    path = _profile()
    if not path.is_file():
        return {}
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as connection:
        rows = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='patterns'"
        )
        return dict(connection.execute("SELECT name, spec FROM patterns")) if rows.fetchone() else {}


def pattern_options(prefix, context):
    try:
        return (*PATTERN_TYPES, *sorted(_saved_patterns()))
    except (OSError, sqlite3.Error):
        return PATTERN_TYPES


def pattern_types(prefix, context):
    return PATTERN_TYPES


def _save(name, spec):
    path = _profile()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("CREATE TABLE IF NOT EXISTS patterns (name TEXT PRIMARY KEY, spec TEXT)")
        try:
            connection.execute("INSERT INTO patterns VALUES (?, ?)", (name, json.dumps(spec)))
        except sqlite3.IntegrityError as error:
            raise ValueError(f"motif déjà enregistré : {name}") from error


def _expression(node):
    value = _scalar(node)
    if not node.quoted:
        return value.upper(), None
    try:
        re.compile(value)
    except re.error as error:
        raise FaujaError(node.line, 1, f"expression régulière invalide : {error}") from error
    return "CUSTOM", value


def _pattern(node):
    if node.value is not None:
        kind, expression = _expression(node)
        return (kind, expression, {}), None
    fields = _fields(node.children)
    if ("NAME" in fields) == ("TYPE" in fields):
        raise FaujaError(node.line, 1, ".MOTIF exige une valeur ou un bloc avec un seul .NOM ou .TYPE")
    named = fields.get("NAME")
    kind, expression = (_scalar(named).upper(), None) if named is not None else _expression(fields["TYPE"])
    if named is None and kind not in PATTERN_TYPES and expression is None:
        raise FaujaError(fields["TYPE"].line, 1, f"type de motif inconnu : {kind}")
    filters = {key: _scalar(fields[key]) for key in _FILTERS if key in fields}
    for key, raw in filters.items():
        if is_expression(raw, fields[key].quoted):
            try:
                compile_value(raw, "STRING")
            except ValueError as error:
                raise FaujaError(fields[key].line, 1, str(error)) from error
            # Saved patterns retain a distinction between literal and expression.
            filters[key] = {"expression": raw}
    name = _scalar(fields["SAVE"]).upper() if "SAVE" in fields else None
    if named is not None and kind not in PATTERN_TYPES and (name is not None or filters):
        raise FaujaError(named.line, 1, "un motif enregistré s’utilise avec ses filtres d’origine")
    if name is not None and (not name.isidentifier() or name in PATTERN_TYPES or name == "CUSTOM"):
        raise FaujaError(fields["SAVE"].line, 1, "nom de motif invalide ou réservé")
    return (kind, expression, filters), name


def prepare(nodes, line):
    fields = _fields(nodes)
    if "PATTERN" not in fields:
        raise FaujaError(line, 1, ".MOTIF obligatoire")
    spec, name = _pattern(fields["PATTERN"])
    source = fields.get("SOURCE")
    if source is None:
        if name is None:
            raise FaujaError(line, 1, ".SOURCE obligatoire pour la recherche")
        return spec, name, None
    if name is not None:
        raise FaujaError(source.line, 1, ".SAUVER s'utilise dans une déclaration sans .SOURCE")
    choices = _fields(source.children)
    selected = choices.keys() & {"FILE", "FOLDER", "SITE"}
    if source.value is not None or len(selected) != 1:
        raise FaujaError(source.line, 1, ".SOURCE exige un seul .FICHIER, .DOSSIER ou .SITE")
    kind, = selected
    recursive = choices.get("RECURSIVE")
    if recursive is not None and kind != "FOLDER":
        raise FaujaError(recursive.line, 1, ".RECURSIF exige .DOSSIER")
    recurse = recursive is not None and _scalar(recursive).upper() in {"TRUE", "VRAI"}
    return spec, None, (kind, _scalar(choices[kind]), recurse)


def _resolve(spec):
    kind, expression, filters = spec
    if kind in PATTERN_TYPES or (kind == "CUSTOM" and expression is not None):
        return spec
    saved = _saved_patterns().get(kind)
    if saved is None:
        raise ValueError(f"motif inconnu : {kind}")
    return json.loads(saved)


def _normalized(kind, value):
    if kind in {"IP", "IP_PORT"}:
        address, _, port = value.rpartition(":") if kind == "IP_PORT" else (value, "", "")
        try:
            ip_address(address.strip("[]"))
        except ValueError:
            return None
        if port and not 1 <= int(port) <= 65535:
            return None
    if kind in {"URL", "URL_COMPLETE"}:
        value = value.rstrip(".,;!?)")
        try:
            parsed = urlsplit(value)
            if not parsed.hostname:
                return None
        except ValueError:
            return None
        if kind == "URL":
            return f"{parsed.scheme}://{parsed.netloc}"
    if kind in {"DATE", "DATE_NAISSANCE"}:
        parts = re.split(r"[/.-]", value)
        try:
            date(*map(int, parts if len(parts[0]) == 4 else reversed(parts)))
        except ValueError:
            return None
    return value


def _accepts(spec):
    kind, expression, filters = spec
    conditions = [(key, compile_value(value["expression"], "STRING") if isinstance(value, dict)
                   else compile_value(value, "STRING", quoted=True)) for key, value in filters.items()]

    def accepts(candidate):
        for key, condition in conditions:
            compare = _FILTERS[key]
            if not condition.matches(candidate, lambda actual, term:
                                     compare(actual, term.casefold() if kind == "EMAIL" else term)):
                return False
        return True

    return accepts


def _text_hits(spec, text, *, need_value=True, check_cancelled=None):
    """Keep normalisation and predicate semantics identical for all return shapes."""
    kind, expression, filters = spec
    accepts = _accepts(spec) if filters else None
    flags = 0 if kind == "CUSTOM" else re.IGNORECASE
    group = "date" if kind == "DATE_NAISSANCE" else 0
    for match in re.finditer(expression if kind == "CUSTOM" else _PATTERNS[kind], text, flags):
        if check_cancelled is not None:
            check_cancelled()
        if kind == "CUSTOM" and not need_value and not accepts:
            yield match, group, None
            continue
        value = _normalized(kind, match[group])
        if value is not None and (not accepts or accepts(value.casefold() if kind == "EMAIL" else value)):
            yield match, group, value


def _matches(spec, text):
    if spec[0] == "FONCTION_PYTHON":
        accepts = _accepts(spec)
        tree = ast.parse(text)
        for node in sorted(ast.walk(tree), key=lambda item: getattr(item, "lineno", 0)):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if accepts(node.name):
                    yield {"valeur": node.name, "ligne": node.lineno,
                           "parametres": [parameter.name for parameter in _parameters(node, bound=False)]}
        return
    breaks = [match.start() for match in re.finditer("\n", text)]
    for match, group, value in _text_hits(spec, text):
        yield {"valeur": value, "position": match.start(group),
               "ligne": bisect_left(breaks, match.start(group)) + 1,
               "groupes": match.groupdict()}


class _PageText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = None

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "head"}:
            self.hidden = tag

    def handle_endtag(self, tag):
        if tag == self.hidden:
            self.hidden = None

    def handle_data(self, data):
        if self.hidden is None:
            self.parts.append(data)


def _sources(source, base_dir, python, check_cancelled, *, files=None):
    kind, value, recursive = source
    if kind == "SITE":
        if python or urlsplit(value).scheme not in {"http", "https"}:
            raise ValueError(".SITE exige une URL HTTP(S) et un motif de texte")
        with urlopen(value, timeout=10) as response:
            content = response.read(5_000_001)
            if len(content) > 5_000_000:
                raise ValueError("page HTML trop volumineuse")
            page = _PageText()
            page.feed(content.decode(response.headers.get_content_charset() or "utf-8",
                                     errors="replace"))
        yield value, "\n".join(page.parts)
        return
    path = _path(value, base_dir, kind)
    if kind == "FOLDER" and not path.is_dir():
        raise ValueError(f"dossier introuvable : {path}")
    pattern = "*.py" if python else "*"
    known_files = files is not None
    if not known_files:
        files = (path,) if kind == "FILE" else (path.rglob(pattern) if recursive else path.glob(pattern))
    for file in files:
        check_cancelled()
        if not known_files and kind == "FOLDER" and not file.is_file():
            continue
        try:
            text = file.read_text(encoding="utf-8-sig")
        except UnicodeError:
            if kind == "FOLDER":
                continue
            raise
        if kind == "FILE" or "\0" not in text:
            yield str(file), text


def search(prepared, base_dir, check_cancelled, *, selection=None):
    if selection is not None:
        from .data_search import search_regex
        return search_regex(prepared, base_dir, check_cancelled, selection)
    spec, name, source = prepared
    if name is not None:
        _save(name, spec)
        return name
    spec = _resolve(spec)
    from . import regex_native
    native_result = regex_native.try_search(spec, source, base_dir, check_cancelled)
    if native_result is not None:
        return native_result
    results = []
    for origin, text in _sources(source, base_dir, spec[0] == "FONCTION_PYTHON", check_cancelled):
        for match in _matches(spec, text):
            check_cancelled()
            results.append({"source": origin, **match})
    return results


def text_pattern(node):
    if node.value is not None or len(node.children) != 1 or node.children[0].name != "REGEX":
        raise FaujaError(node.line, 1, "bloc .REGEX avec .MOTIF attendu")
    regex = node.children[0]
    if regex.value is not None or len(regex.children) != 1 or "PATTERN" not in _fields(regex.children):
        raise FaujaError(regex.line, 1, "bloc .REGEX avec .MOTIF attendu")
    pattern = regex.children[0]
    spec, name = _pattern(pattern)
    if name is not None or spec[0] == "FONCTION_PYTHON":
        raise FaujaError(pattern.line, 1, "motif de texte requis dans ce filtre")
    return spec


def matches_filter(spec, text, operator):
    resolved = _resolve(spec)
    if resolved[0] == "FONCTION_PYTHON":
        raise ValueError("motif de texte requis dans ce filtre")
    for match in _matches(resolved, text):
        start = match["position"]
        if (operator == "CONTAINS" or (operator == "STARTSWITH" and start == 0)
                or (operator == "ENDSWITH" and start + len(match["valeur"]) == len(text))):
            return True
    return False
