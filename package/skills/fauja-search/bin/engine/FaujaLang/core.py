# SPDX-License-Identifier: MPL-2.0
"""Syntaxe de script FAUJA, indépendante de la palette et de la console."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from threading import Event
from time import perf_counter
from typing import Callable

from .choice_locales import resolve_choices
from ._accelerator import native
from .keyword_locales import ATTRIBUTE_NAMES, VERB_NAMES
from .chatgpt import ChatGPTConversation
from .script_forms import SCRIPT_FORMS
from .rule_locales import nested_name, rule_option
from .voice_execution import script_voice_commands, script_voice_scope

RETIRED_FILTER_VERBS = frozenset({"FILTER", "FILTRE", "FILTRER"})
RULE_DECLARATIONS = frozenset({"REGLE", "RULE", "DECISION", "QUAND", "ARBITRAGE",
                               "CONNAISSANCES", "ASSOCIATION", "MOTEUR_REGLES"})
RULE_QUERIES = frozenset({"DEDUIRE", "INFER", "EXPLIQUER", "EXPLAIN"})
RULE_VERBS = RULE_DECLARATIONS | RULE_QUERIES
_RULE_CONDITION_FIELDS = frozenset({"SI", "ET", "ET_NON", "OU", "CONTINU"})
_RULE_NAMES = {word: op for op in RULE_VERBS for _, word in VERB_NAMES.get(op, ())}
# Only declared top-level rule fields are language tokens. Fact keys and titles are user data.
_RULE_FIELDS = {word: key for key in (
    "NAME OWNER LIFETIME CONTEXT VERSION_RULE VERSION_SOFTWARE FAITS TEMPS PISTE SESSION RAPPORT "
    "SI ET ET_NON OU CONTINU PUIS PENDANT DANS ACTIF TYPE CANDIDAT DEFAUT ALORS DECLENCHEMENT SOURCE "
    "CRITERE SI_AMBIGUITE MOTEUR FOURNISSEUR MODE QUESTION TRANSMETTRE RESULTAT EVALUATION COMPILATION "
    "CACHE OPTIMISATION TRAITEMENT PERFORMANCES RACCOURCIS MUTUALISATION DECISION_MAKER RETURN"
).split() for _, word in ATTRIBUTE_NAMES[key]}
_BODY_NAMES = {"BODY", "CORPS", *(word for _, word in ATTRIBUTE_NAMES["BODY"])}
_IF_NAMES = {"IF", "SI", *(word for _, word in VERB_NAMES["IF"])}
_TEST_NAMES = {".TEST", *("." + word for _, word in ATTRIBUTE_NAMES["TEST"])}
VOICE_COMPARISONS = frozenset({"AMELIORER_VOIX", "AMELIORER_VOIX_AUTO"})
VOICE_FILE_OPERATIONS = VOICE_COMPARISONS | {"CLONER", "CONVERTIR_VOIX", "EXTRAIRE_VOIX"}


class FaujaError(ValueError):
    def __init__(self, line: int, column: int, message: str):
        self.line = line
        self.column = column
        self.message = message
        super().__init__(f"Ligne {line}, colonne {column} : {message}")


class ExecutionCancelled(RuntimeError):
    """L'exécution a atteint une limite sûre après une demande d'arrêt."""


def voice_trial_count(value, *, script=False):
    if script and isinstance(value, str):
        try:
            value = int(value)
        except ValueError:
            pass
    if type(value) is not int or value < 1:
        raise ValueError("ESSAIS exige un entier positif.")
    return value


def missing_voice_fields(verb, catalog, values):
    return [definition.canonical for definition in catalog.attributes(verb)
            if definition.required and (not isinstance(values.get(definition.canonical), str)
                                        or not values[definition.canonical].strip())]


class _UnprovidedSelection:
    """Marks executions without an interactive selection context."""


NO_ACTIVE_RESULT = _UnprovidedSelection()


@dataclass(frozen=True)
class _ContextualSubscript:
    """File branch that can inherit options from its caller at runtime."""

    execute: Callable[..., object]

    def __call__(self, reference: str, line: int) -> object:
        return self.execute(reference, line)


@dataclass
class ScriptVariables:
    """Named returns and their types shared by one interactive session."""

    values: dict[str, object] = field(default_factory=dict)
    types: dict[str, str] = field(default_factory=dict)
    rule_session: object = field(default=None, repr=False, compare=False, kw_only=True)
    chatgpt_conversation: ChatGPTConversation = field(default_factory=ChatGPTConversation, repr=False, compare=False)


@dataclass(frozen=True)
class Token:
    kind: str
    name: str
    value: str | None
    depth: int
    line: int
    column: int
    quoted: bool = False


@dataclass
class Attribute:
    name: str
    value: str | None
    line: int
    children: list[Attribute] = field(default_factory=list)
    quoted: bool = False
    instructions: list[Instruction] = field(default_factory=list)
    column: int = field(default=1, compare=False)


@dataclass
class Instruction:
    verb: str
    attributes: list[Attribute]
    line: int


def _read_value(raw: str, line: int, column: int) -> str | None:
    value = raw.strip()
    if not value:
        return None
    if value[0] not in "\"'":
        return value
    quote = value[0]
    if len(value) < 2 or value[-1] != quote:
        raise FaujaError(line, column, "chaîne citée non fermée")
    if native is not None and type(value) is str:
        decoded = native.script_string(value)
        if decoded is not None:
            return decoded
        # Keep the original error precedence and column on malformed input.
    slash_count = 0
    for char in reversed(value[1:-1]):
        if char != "\\":
            break
        slash_count += 1
    if slash_count % 2:
        raise FaujaError(line, column, "chaîne citée non fermée")
    result: list[str] = []
    position = 1
    while position < len(value) - 1:
        char = value[position]
        next_char = value[position + 1] if position + 1 < len(value) - 1 else ""
        if char == "\\" and next_char in {quote, "\\"}:
            result.append(next_char)
            position += 2
            continue
        if char == quote:
            raise FaujaError(line, column + position, "guillemet non échappé")
        result.append(char)
        position += 1
    return "".join(result)


def _valid_script_name(name: str) -> bool:
    """Accepte les références SCRIPT et les verbes qualifiés."""
    if name.isidentifier():
        return True
    parts = name.split(".")
    if parts[0].upper() == "SCRIPT":
        return len(parts) >= 2 and all(part.isidentifier() for part in parts[1:])
    if len(parts) == 3 and parts[1].upper() == "FTP":
        prefixes = {word.split(".", 1)[0] for _, word in VERB_NAMES["RESEAU.FTP.CONNECTER"] if word.count(".") == 2}
        if parts[0].upper() not in {"RESEAU", *prefixes}:
            return False
        return parts[2].isidentifier()
    return len(parts) == 2 and all(part.isidentifier() for part in parts)


def opens_context(line: str) -> bool:
    """Indique si une ligne complète ouvre un contexte d'attributs FAUJA."""
    prefix = line[:len(line) - len(line.lstrip(" \t"))]
    name, separator, value = line[len(prefix):].partition(":")
    if not separator or (value.strip() and (prefix or name.upper() not in RULE_VERBS and name.upper() not in _RULE_NAMES)):
        return False
    if prefix:
        return name.startswith(".") and _valid_script_name(name[1:])
    return _valid_script_name(name)


def _script_comparison(raw, prefix, line, column):
    """Recognize a symbolic comparison in one FAUJA condition line."""
    from .command_words import RULE_OPERATORS
    import re

    parts = raw.split(None, 2)
    if len(parts) >= 2 and parts[0].startswith(prefix):
        from .value_expressions import is_expression, quoted_expression

        rhs = raw.split(None, 1)[1]
        if parts[1] in {"==", "!="} and len(parts) == 3:
            rhs = parts[2]
        if (quoted_expression(rhs) if rhs.startswith(('"', "'")) else is_expression(rhs)):
            left = parts[0][len(prefix):]
            if not all(name.isidentifier() for name in left.split(".")):
                raise FaujaError(line, column, "Nom de l'observation ou de la variable invalide")
            if len(parts) == 3 and parts[1] in {"<", ">", "<=", ">="} and not is_expression(parts[2]):
                pass  # Keep the existing AST for a single symbolic comparison.
            else:
                return left, "DIFFERENT" if parts[1] == "!=" else "EGAL", rhs, False
    if len(parts) < 2 or not parts[0].startswith(prefix) or parts[1] not in RULE_OPERATORS:
        return None
    left = parts[0][len(prefix):]
    if not all(name.isidentifier() for name in left.split(".")):
        raise FaujaError(line, column, "Nom de l'observation ou de la variable invalide")
    if len(parts) != 3:
        raise FaujaError(line, column, "Valeur de comparaison attendue")
    raw_value = parts[2]
    quoted = raw_value.startswith((chr(34), chr(39)))
    if not quoted and not re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]+)?|VRAI|FAUX", raw_value, re.IGNORECASE):
        raise FaujaError(line, column, "Nombre, booléen ou texte cité attendu sans accolades")
    return left, RULE_OPERATORS[parts[1]], _read_value(raw_value, line, column), quoted


def _comparison_tokens(tree, depth, line, column, end):
    """Lower a symbolic comparison to the same tokens as the legacy block."""
    name, value, quoted, children = tree
    yield Token("attribute", name, value, depth, line, column, quoted)
    yield Token("newline", "", None, depth, line, end)
    if children:
        yield Token("indent", "", None, depth + 1, line, column)
        for child in children:
            yield from _comparison_tokens(child, depth + 1, line, column, end)
        yield Token("dedent", "", None, depth + 1, line, column)


def lex(source: str) -> tuple[Token, ...]:
    """Émet les jetons et changements de contexte comme le Lexer historique."""
    tokens: list[Token] = []
    depth = 0
    previous_opens_context = False
    contexts: list[tuple[str, str]] = []
    line_number = 0
    for line_number, raw in enumerate(source.splitlines(), 1):
        text = raw.strip()
        if not text or text.startswith("#"):
            continue
        prefix = raw[: len(raw) - len(raw.lstrip(" \t"))]
        spaces = len(prefix.expandtabs(4))
        if spaces % 4:
            raise FaujaError(line_number, 1, "retrait de quatre espaces ou d'une tabulation attendu")
        next_depth = spaces // 4
        if next_depth > depth:
            if next_depth != depth + 1 or not previous_opens_context:
                raise FaujaError(line_number, 1, "nouveau contexte sans parent")
            tokens.append(Token("indent", "", None, next_depth, line_number, 1))
        while next_depth < depth:
            tokens.append(Token("dedent", "", None, depth, line_number, 1))
            depth -= 1
        depth = next_depth
        del contexts[depth:]
        name, separator, raw_value = text.partition(":")
        symbolic = None
        if depth == 1 and contexts[0][1] in RULE_VERBS and name.startswith("."):
            name = "." + _RULE_FIELDS.get(name[1:].upper(), name[1:])
        if depth == 2 and contexts[0][1] in RULE_VERBS and name.startswith("."):
            name = "." + nested_name(contexts[0][1], contexts[1][1], name[1:].upper())
        if depth and contexts[0][1] in {"REGLE", "RULE"}:
            inline = depth == 1 and name.startswith(".") and name[1:].upper() in _RULE_CONDITION_FIELDS
            nested = (depth == 2 and contexts[-1][1] in _RULE_CONDITION_FIELDS
                      and not text.split(None, 1)[0].endswith(":"))
            if inline or nested:
                expression = raw_value.strip() if inline else text
                comparison = _script_comparison(expression, ".", line_number, spaces + 1)
                if comparison is not None:
                    field, op, expected, quoted = comparison
                    symbolic = (field.upper(), None, False, [(op, expected, quoted, ())])
                    if inline:
                        symbolic = (name[1:].upper(), None, False, [symbolic])
        if depth == 1 and contexts[0][1] in _IF_NAMES and name.upper() in _TEST_NAMES:
            comparison = _script_comparison(raw_value.strip(), "%", line_number, spaces + 1)
            if comparison is not None:
                ref, op, expected, quoted = comparison
                op = {"EGAL": "EQUALS", "DIFFERENT": "NOT_EQUALS",
                      "INFERIEUR": "LESS_THAN", "INFERIEUR_OU_EGAL": "LESS_OR_EQUAL",
                      "SUPERIEUR": "GREATER_THAN", "SUPERIEUR_OU_EGAL": "GREATER_OR_EQUAL"}[op]
                symbolic = ("TEST", None, False, [("VALUE", "%" + ref, False, ()), (op, expected, quoted, ())])
        if symbolic is not None:
            tokens.extend(_comparison_tokens(symbolic, depth, line_number, spaces + 1, len(raw) + 1))
            previous_opens_context = False
            continue
        if not separator:
            raise FaujaError(line_number, spaces + 1, "':' attendu")
        if depth == 0:
            upper_name = _RULE_NAMES.get(name.upper(), name.upper())
            named = upper_name in RULE_VERBS
            if not _valid_script_name(name) or (raw_value and not named):
                raise FaujaError(line_number, 1, "VERBE: attendu")
            if "." in name and not upper_name.startswith("SCRIPT."):
                namespace, verb_name = upper_name.split(".", 1)
                tokens.append(Token("namespace", namespace, None, 0, line_number, 1))
                tokens.append(Token("verb", verb_name, None, 0, line_number, len(namespace) + 2))
            else:
                title = _read_value(raw_value, line_number, len(name) + 2) if named else None
                tokens.append(Token("verb", upper_name, title, 0, line_number, 1))
            # The root name and optional rule title have already been checked.
            previous_opens_context = not raw[0].isspace()
            if previous_opens_context:
                contexts.append(("verb", upper_name))
        else:
            if name.startswith(".") and _valid_script_name(name[1:]):
                token_kind, token_name = "attribute", name[1:].upper()
            elif any(kind == "attribute" and context_name in _BODY_NAMES
                     for kind, context_name in contexts) and _valid_script_name(name):
                token_kind, token_name = "body_verb", name.upper()
            else:
                raise FaujaError(line_number, spaces + 1, "attribut .NOM: attendu")
            value_column = raw.index(":") + 2
            raw_value = raw_value.lstrip()
            quoted = raw_value.startswith(("\"", "'"))
            try:
                value = _read_value(raw_value, line_number, value_column)
            except FaujaError:
                from .value_expressions import quoted_expression

                if not quoted_expression(raw_value):
                    raise
                quoted, value = False, raw_value
            if not quoted and token_name in {"LISTER_PHRASES", "FILTER", "FILTRE", "EXT", "EXTENSION"}:
                from .value_expressions import ExpressionSource, is_expression

                if is_expression(value):
                    value = ExpressionSource(value)
            if contexts[0][1] in RULE_VERBS and not quoted and depth <= 2:
                path = (token_name,) if depth == 1 else (contexts[1][1], token_name)
                if choice := rule_option(contexts[0][1], path, value):
                    value = choice[0]
            tokens.append(Token(token_kind, token_name, value, depth, line_number,
                                spaces + 1, quoted))
            # Dans .CORPS, un verbe sans point ouvre le contexte de ses attributs
            # même si opens_context ne reconnaît que les verbes racine et .ATTR.
            previous_opens_context = value is None and (
                token_kind == "body_verb" or raw[len(prefix)] == "."
            )
            if previous_opens_context:
                contexts.append((token_kind, token_name))
        tokens.append(Token("newline", "", None, depth, line_number, len(raw) + 1))
    final_line = line_number + 1
    while depth:
        tokens.append(Token("dedent", "", None, depth, final_line, 1))
        depth -= 1
    tokens.append(Token("eof", "", None, 0, final_line, 1))
    return tuple(tokens)


def _script_instruction(verb: str, attributes: list[Attribute], line: int) -> Instruction:
    from .map_commands import SHARED, geo_verb
    geo = geo_verb(verb, [a.name for a in attributes])
    if geo in SHARED:
        return Instruction("GEO."+geo, attributes, line)
    forms = SCRIPT_FORMS.get(verb, {})
    selector = next((attr for attr in attributes if attr.name in forms), None)
    if selector is None:
        return Instruction(verb, attributes, line)
    if selector.value is not None:
        raise FaujaError(selector.line, 1, f".{selector.name} attend un bloc indenté")
    sibling = next((attr for attr in attributes if attr is not selector), None)
    if sibling is not None:
        raise FaujaError(sibling.line, 1, f".{sibling.name} doit être dans le bloc .{selector.name}")
    return Instruction(forms[selector.name], selector.children, line)


def parse(source: str) -> tuple[Instruction, ...]:
    """Construit l'AST en entrant et sortant des contextes INDENT/DEDENT."""
    tokens = lex(source)
    position = 0

    def take(kind: str) -> Token:
        nonlocal position
        token = tokens[position]
        if token.kind != kind:
            raise FaujaError(token.line, token.column, f"{kind.upper()} attendu")
        position += 1
        return token

    def body_in_context() -> list[Instruction]:
        nonlocal position
        instructions: list[Instruction] = []
        while tokens[position].kind == "body_verb":
            token = take("body_verb")
            take("newline")
            attributes: list[Attribute] = []
            if tokens[position].kind == "indent":
                take("indent")
                attributes = attributes_in_context()
                take("dedent")
            instructions.append(_script_instruction(token.name, attributes, token.line))
        return instructions

    def attributes_in_context() -> list[Attribute]:
        nonlocal position
        attributes: list[Attribute] = []
        while tokens[position].kind == "attribute":
            token = take("attribute")
            take("newline")
            attribute = Attribute(token.name, token.value, token.line, quoted=token.quoted, column=token.column)
            if tokens[position].kind == "indent":
                take("indent")
                if token.name in _BODY_NAMES:
                    attribute.instructions = body_in_context()
                else:
                    attribute.children = attributes_in_context()
                take("dedent")
            attributes.append(attribute)
        return attributes

    instructions: list[Instruction] = []
    while tokens[position].kind != "eof":
        namespace = take("namespace").name if tokens[position].kind == "namespace" else None
        verb = take("verb")
        take("newline")
        attributes: list[Attribute] = []
        if tokens[position].kind == "indent":
            take("indent")
            attributes = attributes_in_context()
            take("dedent")
        if verb.value is not None:
            attributes.insert(0, Attribute("NOM", verb.value, verb.line))
        instructions.append(_script_instruction(f"{namespace}.{verb.name}" if namespace else verb.name,
                                                attributes, verb.line))
    return tuple(instructions)


def _attribute_result(attribute: Attribute) -> dict[str, object]:
    return {"name": attribute.name, "value": attribute.value, "line": attribute.line,
            "children": [_attribute_result(child) for child in attribute.children],
            "instructions": [_instruction_result(item) for item in attribute.instructions]}


def _instruction_result(item: Instruction) -> dict[str, object]:
    return {"verb": item.verb, "line": item.line,
            "attributes": [_attribute_result(attr) for attr in item.attributes]}


def analyze(source: str) -> dict[str, object]:
    instructions = parse(source)
    return {"valid": True, "instruction_count": len(instructions),
            "instructions": [_instruction_result(item) for item in instructions]}


@script_voice_scope()
def execute(source: str, catalog=None, *,
            session_variables: ScriptVariables | None = None,
            chatgpt_conversation: ChatGPTConversation | None = None,
            on_chatgpt_text: Callable[[str], None] | None = None,
            subscript_executor: Callable[[str], object] | None = None,
            subscript_executor_with_line: Callable[[str, int], object] | None = None,
            file_origin: Callable[[int], Path] | None = None,
            cancel_event: Event | None = None,
            external_client=None,
            on_face_selection=None,
            on_reference_progress=None,
            script_command_client_factory=None,
            voice_commands=None,
            on_search_results=None,
            search_return=None,
            on_detection_progress=None,
            active_result: Mapping[str, object] | None | _UnprovidedSelection = NO_ACTIVE_RESULT,
            on_active_result: Callable[[dict[str, object]], Mapping[str, object]] | None = None,
            _program: tuple[Instruction, ...] | None = None,
            _voice_inventory: bool = False,
            _initial_variables: dict[str, object] | None = None,
            _script_commands=None,
            _function_depth: int = 0,
            _python_callables: dict[str, Callable[..., object]] | None = None,
            _python_interpreter: Path | None = None) -> dict[str, object]:
    """Exécute les capacités locales et les retours nommés du script courant."""
    from .catalog import Catalog
    from .runtime_values import VALUE_OPERATIONS, evaluate_value, FILE_OPERATIONS, run_file_operation
    from .network_catalog import EXECUTABLES as NETWORK_EXECUTABLES
    from .semantic import _attributes, execute_set
    from .return_values import (
        ACTIVE_RESULT_FIELD_TYPES, ACTIVE_RESULT_MODE, ACTIVE_RESULT_REQUIRED,
        FILE_SELECTION_OPERATIONS, active_file_field, active_result_value,
        active_return_instruction, active_return_options, apply_return, resolve_attributes, return_options,
    )
    from .predicates import compile_direct_conditions, compile_predicate, evaluate
    from pathlib import Path

    catalog = catalog or Catalog()
    results: list[object] = []
    result_subjects: list[str | None] = []
    result_sources: list[str | None] = []
    skipped_python_files: dict[str, str] = {}
    search_status = {}
    source_by_value: dict[int, tuple[object, str]] = {}
    if session_variables is None:
        session_variables = ScriptVariables(dict(_initial_variables or {}))
    if chatgpt_conversation is None:
        chatgpt_conversation = session_variables.chatgpt_conversation
    variables = session_variables.values
    variable_types = session_variables.types
    verb_results: dict[str, object] = {}
    verb_subjects: dict[str, str] = {}
    current_names: tuple[str, ...] = ()
    python_callables: dict[str, Callable[..., object]] = dict(_python_callables or {})
    python_interpreter: Path | None = _python_interpreter
    timers: dict[str, tuple[float, int]] = {}
    used_active_result = False
    selection_result_count = 0

    def result_state() -> dict[str, object]:
        state = {"results": list(results), "result_subjects": list(result_subjects),
                 "result_sources": list(result_sources), "instruction_count": len(results)}
        if rule_program is not None and rule_program.events:
            state["rule_events"] = list(rule_program.events)
        if used_active_result:
            state["used_active_result"] = True
        if skipped_python_files:
            state["skipped_python_files"] = dict(skipped_python_files)
        if search_status:
            state["search_status"] = dict(search_status)
        return state

    def with_prior_results(child: dict[str, object]) -> dict[str, object]:
        state = {**result_state(), **child}
        for key, prior in (("results", results), ("result_subjects", result_subjects),
                           ("result_sources", result_sources)):
            state[key] = [*prior, *child[key]]
        state["instruction_count"] = len(state["results"])
        return state

    def choose_for_call(child: dict[str, object]) -> Mapping[str, object]:
        nonlocal active_result
        active_result = on_active_result(with_prior_results(child))
        return active_result

    def check_cancelled() -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise ExecutionCancelled("Exécution annulée")

    def record(value: object, mode: str = "NORMAL", name: str | None = None,
               subject: str | None = None, source_path: str | None = None) -> None:
        if source_path is not None and isinstance(value, dict):
            source_by_value[id(value)] = (value, source_path)
        elif isinstance(value, dict):
            previous = source_by_value.get(id(value))
            if previous is not None and previous[0] is value:
                source_path = previous[1]
        verb_results["VERBE_PRECEDENT"] = value
        for spelling in current_names:
            verb_results[spelling.upper()] = value
            if subject is not None:
                verb_subjects[spelling.upper()] = subject
        results.append(apply_return(mode, name, value, variables))
        result_subjects.append(subject)
        result_sources.append(source_path)

    def record_search(result, selection, mode, name):
        search_status[len(results)] = result.status(selection.diagnostics)
        record(result.value, mode, name)
        if name and mode in {"STORE", "RETURN_STORE"}:
            variable_types[name.upper()] = {bool: "BOOLEAN", int: "INTEGER", list: "ARRAY",
                                            str: "STRING"}.get(type(result.value), "ANY")

    def record_selection(field: str, name: str | None, line: int, *,
                         paths: list[str] | None = None, subject: str | None = None):
        nonlocal active_result, used_active_result, selection_result_count

        gallery = paths
        if gallery is None and isinstance(active_result, Mapping) and selection_result_count < len(results):
            from .result_presentation import latest_file_result

            latest = latest_file_result(result_state(), start=selection_result_count)
            if latest is not None:
                gallery = latest.paths or ([latest.path] if latest.path is not None else [])

        def belongs_to_gallery(selection: Mapping[str, object]) -> bool:
            if gallery is None:
                return True
            selected = selection.get("FILEPATH")
            if not isinstance(selected, (str, Path)):
                return False
            selected_path = Path(selected)
            return any(selected_path == Path(path) for path in gallery)

        if active_result is NO_ACTIVE_RESULT and on_active_result is None:
            raise FaujaError(line, 1, ACTIVE_RESULT_REQUIRED)
        if gallery is not None and not gallery:
            raise FaujaError(line, 1, "Aucun résultat à sélectionner pour CONSOLE_ACTIF")
        if not isinstance(active_result, Mapping) or not belongs_to_gallery(active_result):
            preview = {**result_state(), "awaiting_active_result": True, "active_result_field": field}
            if paths is not None:
                preview["results"].append(paths)
                preview["result_subjects"].append(subject)
                preview["result_sources"].append(None)
                preview["instruction_count"] += 1
            if on_active_result is None:
                return preview
            active_result = on_active_result(preview)
            check_cancelled()
            if not isinstance(active_result, Mapping):
                raise FaujaError(line, 1, ACTIVE_RESULT_REQUIRED)
            if not belongs_to_gallery(active_result):
                raise FaujaError(line, 1, "Le fichier sélectionné ne fait pas partie de ces résultats")
        value = active_result_value(active_result, field, line)
        record(value, "RETURN_STORE" if name else "NORMAL", name)
        for spelling in current_names:
            verb_subjects.pop(spelling.upper(), None)
        if name:
            variable_types[name.upper()] = ACTIVE_RESULT_FIELD_TYPES.get(field, "ANY")
        used_active_result = True
        selection_result_count = len(results)
        return None

    instructions = _program if _program is not None else parse(source)
    if catalog.extensions is not None:
        catalog.extensions.preflight(instructions, catalog)
    rule_program = None
    if any(item.verb in RULE_VERBS for item in instructions):
        from .rule_program import RuleProgram
        rule_program = RuleProgram(instructions, session_variables, cancel_event, file_origin)
    if active_result is NO_ACTIVE_RESULT and on_active_result is None:
        pending = active_return_instruction(instructions, catalog)
        if pending is not None:
            raise FaujaError(pending.line, 1, ACTIVE_RESULT_REQUIRED)
    from .runtime_preflight import prepare_execution
    catalog, _script_commands = prepare_execution(
        instructions, catalog, file_origin, external_client, _script_commands,
        script_command_client_factory, cancel_event, _function_depth)

    from .script_metrics import measured
    from .map_commands import geo_verb, options as map_options
    map_session = None
    from .operations import SCRIPT_TOOLS
    for item in measured(instructions, file_origin):
        check_cancelled()
        if item.verb in RULE_DECLARATIONS:
            continue
        if item.verb in RULE_QUERIES:
            from .rule_program import query_return
            current_names = catalog.resolve_verb(item.verb).names
            returned, mode, name = query_return(item, catalog)
            attributes = resolve_attributes([a for a in item.attributes if a is not returned],
                                            variables, None, verb_results)
            record(rule_program.query(item, attributes), mode, name, subject="rule" if mode != "STORE" else None)
            if name and mode in {"STORE", "RETURN_STORE"}:
                variable_types[name.upper()] = "ANY"
            continue
        if item.verb in RETIRED_FILTER_VERBS:
            raise FaujaError(item.line, 1, "FILTER remplacé par .WHERE, SELECT ou IF")
        verb = catalog.resolve_verb(item.verb)
        if verb is None or not verb.executable:
            raise FaujaError(item.line, 1, f"verbe {item.verb} non implémenté")
        item = resolve_choices(catalog, verb, item)
        operation = verb.based_on or verb.canonical
        current_names = (*verb.names, verb.canonical, operation, item.verb)
        if verb.canonical == "SET":
            try:
                record(execute_set(item, catalog))
            except ValueError as error:
                raise FaujaError(item.line, 1, str(error)) from error
            continue

        if verb.canonical == "CONFIGURE":
            environment = next((attr.value for attr in item.attributes
                                if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None
                                and definition.canonical == "ENVIRONMENT"), None)
            if not isinstance(environment, str) or not environment.strip():
                raise FaujaError(item.line, 1, "CONFIGURER exige .ENVIRONNEMENT: dossier_du_venv")
            base = file_origin(item.line).parent if file_origin is not None else Path.cwd()
            try:
                from .python_runtime import resolve_venv_interpreter
                environment_root, python_interpreter = resolve_venv_interpreter(environment, base)
            except (OSError, ValueError) as error:
                raise FaujaError(item.line, 1, str(error)) from error
            current_names = (*verb.names, verb.canonical, item.verb)
            record(str(environment_root))
            continue

        if verb.canonical == "TIMER":
            errors = _attributes(catalog, verb, item.attributes)
            if errors:
                raise FaujaError(int(errors[0]["line"]), int(errors[0]["column"]),
                                 str(errors[0]["message"]))
            name_attr = next(attr for attr in item.attributes
                             if catalog.resolve_attribute(verb, (), attr.name).canonical == "NAME")
            timers[name_attr.value.strip().upper()] = (perf_counter(), item.line)
            continue

        if verb.canonical == "FIN_TIMER":
            errors = _attributes(catalog, verb, item.attributes)
            if errors:
                raise FaujaError(int(errors[0]["line"]), int(errors[0]["column"]),
                                 str(errors[0]["message"]))
            name_attr = next(attr for attr in item.attributes
                             if catalog.resolve_attribute(verb, (), attr.name).canonical == "NAME")
            reference = name_attr.value.strip()
            name = reference[1:].upper()
            started_at, _start_line = timers.pop(name)
            elapsed_ms = max(0.0, perf_counter() - started_at) * 1000
            variables[name] = elapsed_ms
            record(elapsed_ms)
            continue

        if verb.canonical == "IMPORT":
            base = file_origin(item.line).parent if file_origin is not None else Path.cwd()
            from .runtime_python import bind_import
            definitions = bind_import(item, catalog, base, python_interpreter, python_callables, cancel_event)
            current_names = ("IMPORT", "IMPORTER")
            record(tuple(definition.alias for definition in definitions))
            continue

        def attribute_named(name: str) -> Attribute | None:
            return next((attr for attr in item.attributes
                         if catalog.resolve_attribute(verb, (), attr.name).canonical == name), None)

        subject = {"IMAGE": "image", "PYTHON": "image", "VIDEO": "video"}.get(operation, "file")
        if operation == "SEARCH" and attribute_named("NUDENET") is not None:
            subject = "image"
        if operation == "SELECT":
            source_attr = attribute_named("SOURCE")
            if source_attr is not None and isinstance(source_attr.value, str):
                reference = source_attr.value.removeprefix("%").upper()
                subject = (variable_types.get(reference, "file") if reference in variables
                           else verb_subjects.get(reference, "file"))
        errors = _attributes(catalog, verb, item.attributes, field_kind=subject)
        if errors:
            raise FaujaError(int(errors[0]["line"]), int(errors[0]["column"]), str(errors[0]["message"]))
        if operation == "RETURN":
            field, name = active_return_options(item.attributes, catalog, verb, item.line)
            if (preview := record_selection(field, name, item.line)) is not None:
                return preview
            continue
        if operation in {"SELECT", "IF"}:
            required = {"SELECT": ("SOURCE", "WHERE"), "IF": ("THEN",)}[operation]
            for name in required:
                if attribute_named(name) is None:
                    raise FaujaError(item.line, 1, f".{name} obligatoire")
        where = attribute_named("WHERE")
        if where is not None:
            compile_predicate(where, subject)

        if operation == "IF":
            condition_nodes = [attr for attr in item.attributes
                               if catalog.resolve_attribute(verb, (), attr.name).canonical
                               in {"TEST", "ALL", "ANY", "NOT"}]
            condition = compile_direct_conditions(condition_nodes, item.line, "value")
            for name in ("THEN", "ELSE"):
                branch_ref = attribute_named(name)
                if branch_ref is None:
                    continue
                target = branch_ref.value
                if (not isinstance(target, str) or not target.upper().startswith("SCRIPT.")
                        or not _valid_script_name(target)):
                    raise FaujaError(branch_ref.line, 1, "branche : référence SCRIPT.<chemin> attendue")
            references = {**verb_results, **variables}
            branch = attribute_named("THEN") if evaluate(condition, None, references) else attribute_named("ELSE")
            if branch is None:
                record(None)
                continue
            target = branch.value
            if subscript_executor is None and subscript_executor_with_line is None:
                raise FaujaError(branch.line, 1, "exécuteur de sous-scripts manquant")
            contextual_branch = isinstance(subscript_executor_with_line, _ContextualSubscript)
            try:
                if contextual_branch:
                    branch_result = subscript_executor_with_line.execute(
                        target.upper(), branch.line, active_result=active_result,
                        on_active_result=choose_for_call if on_active_result else None)
                elif subscript_executor_with_line is not None:
                    branch_result = subscript_executor_with_line(target.upper(), branch.line)
                else:
                    branch_result = subscript_executor(target.upper())
            except (KeyError, ValueError) as error:
                raise FaujaError(branch.line, 1, f"sous-script indisponible : {target}") from error
            selected_in_branch = False
            if contextual_branch and isinstance(branch_result, dict):
                if branch_result.get("awaiting_active_result") is True:
                    return with_prior_results(branch_result)
                selected_in_branch = branch_result.get("used_active_result") is True
            record(branch_result)
            if selected_in_branch:
                used_active_result = True
                selection_result_count = len(results)
            continue
        if operation == "SOFTHUB.LIST":
            fields = {catalog.resolve_attribute(verb, (), attr.name).canonical: attr.value
                      for attr in item.attributes}
            category = fields.get("OBJECT")
            if not category or not category.strip():
                raise FaujaError(item.line, 1, "SOFTHUB.LISTER exige .OBJET: catégorie")
            from .verbs.SOFTHUB.list import list_actions, list_resources

            try:
                if category.strip() == "ACTIONS":
                    record(list_actions(fields.get("TARGET"), fields.get("FILTER"), cancel_event=cancel_event))
                else:
                    record(list_resources(category.strip()))
            except (ImportError, RuntimeError, ValueError) as error:
                raise FaujaError(item.line, 1, str(error)) from error
            continue
        if operation == "SOFTHUB.RUN":
            target = next((attr.value for attr in item.attributes
                           if catalog.resolve_attribute(verb, (), attr.name).canonical == "TARGET"), None)
            if not target or not target.strip():
                raise FaujaError(item.line, 1, "SOFTHUB.LANCER exige .CIBLE: nom du logiciel")
            from .verbs.SOFTHUB.run import launch_software

            try:
                record(launch_software(target.strip()))
            except (ImportError, RuntimeError, ValueError) as error:
                raise FaujaError(item.line, 1, str(error)) from error
            continue
        returned = next((attr for attr in item.attributes
                         if (definition := catalog.resolve_attribute(verb, (), attr.name)) is not None
                         and definition.canonical == "RETURN"), None)
        mode, name = return_options(returned, catalog, verb, item.line)
        attributes = resolve_attributes(item.attributes, variables, returned, verb_results)
        operation = verb.based_on or verb.canonical
        selection = None
        if search_return is not None and mode != ACTIVE_RESULT_MODE:
            from .search_contract import SearchReturn
            selection = search_return.get(item.line) if isinstance(search_return, Mapping) else search_return
            if selection is not None and not isinstance(selection, SearchReturn):
                raise FaujaError(item.line, 1, "Sélecteur SearchReturn attendu")

        if catalog.extensions is not None and catalog.extensions.handles(operation):
            fields = {catalog.resolve_attribute(verb, (), a.name).canonical: a.value
                      for a in attributes if a is not returned}
            target = catalog.extensions.resolve(operation, fields)
            if target:
                base = file_origin(item.line).parent if file_origin else Path.cwd()
                try:
                    value = catalog.extensions.invoke(target, fields, base, cancel_event)
                    if selection is not None and operation == "SEARCH":
                        from .data_search import project_records
                        rows = value if isinstance(value, (list, tuple)) else (value,)
                        projected = project_records(rows, selection, check_cancelled=check_cancelled)
                        record_search(projected, selection, mode, name)
                        continue
                except ExecutionCancelled:
                    raise
                except (ImportError, ValueError, OSError, RuntimeError) as error:
                    raise FaujaError(item.line, 1, str(error)) from error
                record(value, mode, name)
                continue
        if operation in {"MICRO", "EXTRAIRE"}:
            from .media_steps import script_plan
            from fauja.scene_pipeline import run_local
            fields = {catalog.resolve_attribute(verb, (), a.name).canonical: a.value
                      for a in attributes if a is not returned}
            try:
                plan = script_plan(operation, fields)
                base = file_origin(item.line).parent if file_origin else Path.cwd()
                value = run_local(plan, base, cancel_event, client=external_client, voices=voice_commands)
            except ExecutionCancelled:
                raise
            except (ImportError, ValueError, OSError, RuntimeError) as error:
                raise FaujaError(item.line, 1, str(error)) from error
            record(value, mode, name)
            continue

        if geo := geo_verb(operation, ()):
            from fauja.map_runtime import MapSession
            try:
                args = map_options(geo, [a for a in attributes if a is not returned], script=True)
                map_session = map_session or MapSession()
                base = file_origin(item.line).parent if file_origin else Path.cwd()
                value = map_session.execute(((geo,args),), base, cancel_event)
            except (ValueError, OSError, RuntimeError) as error:
                raise FaujaError(item.line, 1, str(error)) from error
            record(value, mode, name)
            continue

        if operation == "SOFTHUB.COMMAND":
            if _script_commands is None:
                raise FaujaError(item.line, 1, "commande SoftHUB absente du précontrôle du script")
            record(_script_commands(item, verb), mode, name)
            continue

        if operation == "MODUX.COMMAND":
            from fauja.command_pipeline import execute_pipeline
            from .script_command import prepare_local_script_command

            stages, folder = prepare_local_script_command(catalog, verb, item.attributes, item.line)
            try:
                base = file_origin(item.line).parent if file_origin is not None else Path.cwd()
                if folder is not None:
                    base = base / Path(folder).expanduser()
                result = execute_pipeline(stages, catalog, base_dir=base, cancel_event=cancel_event,
                                          on_search_results=on_search_results,
                                          chatgpt_conversation=chatgpt_conversation, on_chatgpt_text=on_chatgpt_text)
            except (OSError, ValueError) as error:
                diagnostic = error.message if isinstance(error, FaujaError) else str(error)
                raise FaujaError(item.line, 1, diagnostic) from error
            subject = result["result_subjects"][-1]
            record(result["results"][-1], mode, name, subject, result["result_sources"][-1])
            if subject and name and mode in {"STORE", "RETURN_STORE"}:
                variable_types[name.upper()] = subject
            continue

        if operation in catalog.personal_builtins:
            from .personal_builtins import call_builtin, script_value

            values = {}
            supplied = (attribute for attribute in item.attributes if attribute is not returned)
            for original, attribute in zip(supplied, attributes, strict=True):
                field = catalog.resolve_attribute(verb, (), attribute.name)
                if field is None or field.canonical in values or attribute.children:
                    raise FaujaError(attribute.line, 1, f"attribut inconnu, répété ou non scalaire : .{attribute.name}")
                if attribute.value is None:
                    raise FaujaError(attribute.line, 1, f"valeur manquante : .{attribute.name}")
                value = attribute.value
                if (isinstance(value, str) and isinstance(original.value, str)
                        and not original.quoted and not original.value.startswith("%")):
                    value = script_value(value)
                values[field.canonical] = value
            try:
                target = catalog.resolve_verb(operation)
                cwd = file_origin(item.line).parent if file_origin is not None else None
                result = call_builtin(catalog.personal_builtins[operation], target, values, cancel_event, cwd=cwd)
                record(result, mode, name)
            except ExecutionCancelled:
                raise
            except (OSError, RuntimeError, ValueError) as error:
                raise FaujaError(item.line, 1, f"échec de {verb.canonical} : {error}") from error
            continue

        if operation == "REGEX":
            from sqlite3 import Error as SQLiteError
            from .regex_search import prepare, search

            base_dir = file_origin(item.line).parent if file_origin is not None else None
            try:
                check_cancelled()
                prepared = prepare(attributes, item.line)
                if prepared[1] is not None:
                    selection = None  # Saving a pattern is not a search.
                result = search(prepared, base_dir, check_cancelled, selection=selection)
            except FaujaError:
                raise
            except (OSError, ValueError, SyntaxError, SQLiteError, LookupError) as error:
                raise FaujaError(item.line, 1, str(error)) from error
            if selection is None:
                record(result, mode, name)
            else:
                record_search(result, selection, mode, name)
            continue

        if operation in NETWORK_EXECUTABLES:
            from .network_catalog import options

            try:
                parameters = options(catalog, verb, attributes, item.line)
                if operation.startswith("RESEAU.FTP."):
                    from .ftp import execute_ftp

                    base_dir = file_origin(item.line).parent if file_origin is not None else Path.cwd()
                    result = execute_ftp(operation.removeprefix("RESEAU.FTP."),
                                         parameters, base_dir, check_cancelled)
                elif operation == "RESEAU.CAPTURER":
                    from .network_capture import execute_capture

                    base_dir = file_origin(item.line).parent if file_origin is not None else Path.cwd()
                    result = execute_capture(parameters, base_dir, check_cancelled)
                else:
                    from .network_diagnostics import execute_diagnostic

                    result = execute_diagnostic(operation.removeprefix("RESEAU."), parameters, check_cancelled)
            except (ExecutionCancelled, FaujaError):
                raise
            except (OSError, RuntimeError, ValueError) as error:
                raise FaujaError(item.line, 1, str(error)) from error
            record(result, mode, name)
            continue

        if operation == "IDENTIFIER":
            from .reference_sdk import identify_reference
            from .identifier import identifier_options, require_supported_identifier, resolve_identifier_presets
            identifier_verb = resolve_identifier_presets(verb, variables, verb_results, item.line)
            options = identifier_options(attributes, identifier_verb, catalog, line=item.line)
            require_supported_identifier(options, item.line)
            source = options.get("reference", {}).get("file")
            base_dir = file_origin(item.line).parent if file_origin is not None else Path.cwd()
            record(identify_reference(options, external_client, item.line,
                                 base_dir=base_dir, cancel_event=cancel_event,
                                 on_face_selection=on_face_selection,
                                 on_progress=on_reference_progress), mode, name,
                   source_path=str((base_dir / Path(source).expanduser()).resolve()) if source else None)
            continue

        if verb.origin == "software":
            raise FaujaError(item.line, 1,
                             f"verbe réservé aux commandes, non aux scripts : {item.verb}")
            continue

        if verb.origin == "user-function":
            definition = catalog.user_functions.get(verb.canonical)
            if definition is None:
                raise FaujaError(item.line, 1, f"fonction FAUJA introuvable : {verb.canonical}")
            if _function_depth >= 64:
                raise FaujaError(item.line, 1, "profondeur maximale d'appel de fonction dépassée")
            from .runtime_values import bind_arguments
            arguments = bind_arguments(definition, attributes, item)
            try:
                call_result = execute("", catalog, file_origin=file_origin,
                                      cancel_event=cancel_event, _program=definition.body,
                                      chatgpt_conversation=chatgpt_conversation, on_chatgpt_text=on_chatgpt_text,
                                      external_client=external_client,
                                      on_face_selection=on_face_selection,
                                      on_reference_progress=on_reference_progress,
                                      _script_commands=_script_commands,
                                      voice_commands=voice_commands,
                                      on_search_results=on_search_results,
                                      on_detection_progress=on_detection_progress,
                                      active_result=active_result,
                                      on_active_result=choose_for_call if on_active_result else None,
                                      _initial_variables=arguments,
                                      _function_depth=_function_depth + 1,
                                      _python_callables=python_callables,
                                      _python_interpreter=python_interpreter)
            except FaujaError as error:
                raise FaujaError(error.line, error.column,
                                 f"dans {definition.name} appelée ligne {item.line} : {error.message}") from error
            if call_result.get("awaiting_active_result") is True:
                return with_prior_results(call_result)
            value = call_result["results"][-1] if call_result["results"] else None
            from .types import check_result
            try:
                check_result(value, verb.result_type)
            except ValueError as error:
                raise FaujaError(item.line, 1, f"{definition.name} · {error}") from error
            sources = call_result.get("result_sources", [])
            record(value, mode, name, source_path=sources[-1] if sources else None)
            if call_result.get("used_active_result") is True:
                used_active_result = True
                selection_result_count = len(results)
            continue

        if operation == "PYTHON_CALL":
            from .runtime_python import invoke
            record(invoke(item, verb, attributes, catalog, python_callables), mode, name)
            continue

        if operation in FILE_SELECTION_OPERATIONS:
            if operation == "SEARCH" and attribute_named("CODE") is not None:
                from .code_search import prepare_code_search, search_code

                if mode == ACTIVE_RESULT_MODE:
                    raise FaujaError(item.line, 1, ".CODE produit des déclarations Python")
                try:
                    request = prepare_code_search(attributes, catalog, verb)
                    destination = next((attr.value for attr in attributes
                                        if catalog.resolve_attribute(verb, (), attr.name).canonical
                                        == "DESTINATION"), None)
                    base_dir = file_origin(item.line).parent if file_origin is not None else None
                    value = search_code(
                        request, destination, base_dir, check_cancelled=check_cancelled, selection=selection,
                        on_skipped=lambda path, error: skipped_python_files.update({str(path): str(error)}))
                except (ValueError, OSError) as error:
                    raise FaujaError(item.line, 1, str(error)) from error
                if selection is None:
                    record(value, mode, name, "code")
                else:
                    record_search(value, selection, mode, name)
                continue
            if operation == "PYTHON":
                from .runtime_python import filter_images

                fields = {catalog.resolve_attribute(verb, (), attr.name).canonical: attr.value
                          for attr in attributes if attr is not returned}
                fields.update({path[0]: value for path, value in verb.presets if len(path) == 1})
                base = file_origin(item.line).parent if file_origin is not None else Path.cwd()
                try:
                    value = filter_images(fields, base, python_interpreter, cancel_event)
                except ExecutionCancelled:
                    raise
                except (OSError, RuntimeError, ValueError) as error:
                    raise FaujaError(item.line, 1, str(error)) from error
            elif operation == "SELECT":
                source_attr = attribute_named("SOURCE")
                source = next(attr.value for attr in attributes
                              if catalog.resolve_attribute(verb, (), attr.name).canonical == "SOURCE")
                if not isinstance(source, list) or any(not isinstance(path, str) or not Path(path).is_file()
                                                        for path in source):
                    raise FaujaError(source_attr.line, 1, ".SOURCE attend une liste de chemins de fichiers existants")
                predicate = compile_predicate(attribute_named("WHERE"), subject)
                value = [path for path in source if evaluate(predicate, path)]
            else:
                from .search import search_files
                try:
                    base_dir = file_origin(item.line).parent if file_origin is not None else None
                    value = search_files(attributes, catalog, verb, base_dir=base_dir,
                                         check_cancelled=check_cancelled if cancel_event is not None else None,
                                         on_results=on_search_results, on_detection_progress=on_detection_progress,
                                         selection=selection)
                except (ValueError, OSError) as error:
                    raise FaujaError(item.line, 1, str(error)) from error
                if selection is not None:
                    record_search(value, selection, mode, name)
                    continue
            if selection is not None:
                from .file_projection import project_paths
                root = file_origin(item.line).parent if file_origin is not None else Path.cwd()
                try:
                    projected = project_paths(value, root, selection, check_cancelled)
                except (ValueError, OSError) as error:
                    raise FaujaError(item.line, 1, str(error)) from error
                record_search(projected, selection, mode, name)
            elif mode == ACTIVE_RESULT_MODE:
                field = active_file_field(returned, catalog, verb, item.line)
                if (preview := record_selection(field, name, item.line, paths=value, subject=subject)) is not None:
                    return preview
            else:
                record(value, mode, name, subject)
                if name and mode in {"STORE", "RETURN_STORE"}:
                    variable_types[name.upper()] = subject
            continue
        values = {catalog.resolve_attribute(verb, (), attr.name).canonical: attr.value
                  for attr in attributes}
        values.update({path[0]: value for path, value in verb.presets if len(path) == 1})
        if operation in ("COMPARER_VOIX","EXPORTER_VOIX") or (operation == "LIST_AUDIO_PHRASES" and (
                str(values.get("TYPE","")).upper() == "VOIX" or "ETAT" in values or "VOIX" in values)):
            from fauja.voice_bank import bank_command
            from sqlite3 import Error as SqliteError
            try:
                result = bank_command(operation, values, catalog, script_voice_commands(voice_commands))
                record(result, mode, name, subject="audio_phrases" if isinstance(result,list) else None)
            except (OSError,ValueError,RuntimeError,SqliteError) as error:
                raise FaujaError(item.line, 1, str(error)) from error
            continue
        if operation == "LIST_AUDIO_PHRASES":
            from sqlite3 import Error as SqliteError
            from fauja.voice_phrases import select_phrases

            if str(values.get("TYPE", "")).upper() != "PHRASES_AUDIO":
                raise FaujaError(item.line, 1, "LISTER exige TYPE=PHRASES_AUDIO.")
            selector = values.get("LISTER_PHRASES", "Toutes")
            if not isinstance(selector, str) or not selector.strip():
                raise FaujaError(item.line, 1, "LISTER_PHRASES exige un filtre textuel.")
            try:
                record(list(select_phrases(selector, catalog)), mode, name, subject="audio_phrases")
            except (OSError, ValueError, SqliteError) as error:
                raise FaujaError(item.line, 1, str(error)) from error
            continue
        if operation == "LECTURE":
            from sqlite3 import Error as SqliteError
            from fauja.voice_commands import PreparedReadings, read_from_profile
            from .voice_reading import prepare_reading

            base_dir = file_origin(item.line).parent if file_origin is not None else Path.cwd()
            try:
                request = prepare_reading(values, script=True)
                options = {"inventory": True} if _voice_inventory else {}
                reading = read_from_profile(request, cancel_event or Event(), base_dir,
                                            voices=script_voice_commands(voice_commands), **options)
                value = [str(path) for path in reading.paths] if isinstance(reading, PreparedReadings) else reading
                subject = "audio_playback" if request.phrases is not None or request.selector is not None else None
                record(value, mode, name, subject=subject)
            except ExecutionCancelled:
                raise
            except (OSError, ValueError, RuntimeError, SqliteError) as error:
                raise FaujaError(item.line, 1, str(error)) from error
            continue
        if operation in VOICE_FILE_OPERATIONS:
            base_dir = file_origin(item.line).parent if file_origin is not None else Path.cwd()
            try:
                missing = missing_voice_fields(verb, catalog, values)
                if missing:
                    raise ValueError(f".{missing[0]} exige une valeur texte.")
                limit = voice_trial_count(values["ESSAIS"], script=True) if "ESSAIS" in values else None
                for field in ("AUDIO", "SORTIE", "ECHANTILLON", "FOLDER", "EXTRAITS", "ORIGINAL"):
                    if field in values:
                        if not isinstance(values[field], str) or not values[field].strip():
                            raise ValueError(f".{field} exige un chemin.")
                        values[field] = str(base_dir / Path(values[field]).expanduser())
                cancel = cancel_event or Event()
                voices = script_voice_commands(voice_commands)
                if operation == "EXTRAIRE_VOIX":
                    value = str(voices.extract_to_file(values["AUDIO"], values["VOIX"], values["SORTIE"], cancel).path)
                elif operation == "CONVERTIR_VOIX":
                    converted = voices.convert_sources(values["SOURCE"], values["VOIX"], values["SORTIE"], cancel,
                                                       kind=values.get("TYPE_SOURCE"), base_dir=base_dir)
                    outputs = list(map(str, converted.paths))
                    value = outputs[0] if len(outputs) == 1 else outputs
                elif operation == "CLONER":
                    value = voices.clone_voice(values["NOM_VOIX"], values["ECHANTILLON"], cancel)
                else:
                    fields = {field.lower(): values[field] for field in ("VOIX", "NOM_VOIX", "EXTRAITS", "ORIGINAL")
                              if field in values}
                    if "FOLDER" in values:
                        fields["dossier"] = values["FOLDER"]
                    value = voices.improve_voice(fields, cancel, limit=limit)
                record(value, mode, name)
            except ExecutionCancelled:
                raise
            except (OSError, ValueError, RuntimeError) as error:
                raise FaujaError(item.line, 1, str(error)) from error
            continue
        if operation in {"CREATE", "MODIFY"}:
            from .file_editing import run_file_action
            import json

            base_dir = file_origin(item.line).parent if file_origin is not None else None
            try:
                action_node = next((attr for attr in attributes
                                    if catalog.resolve_attribute(verb, (), attr.name).canonical == "ACTION"), None)
                if action_node is not None and action_node.children:
                    values["ACTIONS"] = [(
                        catalog.resolve_attribute(verb, ("ACTION",), child.name).canonical,
                        child.value,
                        {catalog.resolve_attribute(verb, ("ACTION",
                                                    catalog.resolve_attribute(verb, ("ACTION",), child.name).canonical),
                                                   option.name).canonical: option.value
                         for option in child.children},
                    ) for child in action_node.children]
                if values.get("ANNOTATION") is not None:
                    values["ANNOTATION"] = json.loads(str(values["ANNOTATION"]))
                value = run_file_action(operation, values, base_dir, check_cancelled,
                                        external_client=external_client, line=item.line)
            except (OSError, TypeError, ValueError, json.JSONDecodeError) as error:
                raise FaujaError(item.line, 1, str(error)) from error
            record(value, mode, name)
            continue
        if operation in SCRIPT_TOOLS:
            from .script_tools import run_tool
            base = file_origin(item.line).parent if file_origin else Path.cwd()
            try:
                value = run_tool(operation, values, base, catalog, cancel_event)
            except (OSError, ValueError) as error:
                raise FaujaError(item.line, 1, str(error)) from error
            record(value, mode, name)
            continue
        if operation in VALUE_OPERATIONS:
            try:
                raw = attribute_named("VALUE") if operation == "LEN" else None
                value = evaluate_value(operation, values, quoted=bool(raw and raw.quoted))
            except ValueError as error:
                raise FaujaError(item.line, 1, str(error)) from error
            record(value, mode, name)
            continue
        if operation == "WAIT":
            from .basic_ops import wait_seconds

            try:
                value = wait_seconds(values.get("DURATION"), cancel_event)
            except ValueError as error:
                raise FaujaError(item.line, 1, str(error)) from error
            record(value, mode, name)
            continue
        if operation in FILE_OPERATIONS:
            base_dir = file_origin(item.line).parent if file_origin is not None else None
            try:
                value = run_file_operation(operation, values, base_dir, check_cancelled)
            except ValueError as error:
                raise FaujaError(item.line, 1, str(error)) from error
            record(value, mode, name)
            continue
        if operation == "CONCATENATE_WAV":
            from .wav_files import concatenate_wav

            base_dir = file_origin(item.line).parent if file_origin is not None else None
            try:
                value = concatenate_wav(values.get("SOURCE"), values.get("DESTINATION"),
                                        base_dir=base_dir, check_cancelled=check_cancelled)
            except (OSError, ValueError) as error:
                raise FaujaError(item.line, 1, str(error)) from error
            record(str(value), mode, name, "file")
            continue
        if operation == "DISPLAY":
            has_text = "TEXT" in values
            has_file = "FILEPATH" in values
            if set(values) - {"TEXT", "FILEPATH", "RETURN"} or has_text == has_file:
                raise FaujaError(item.line, 1,
                                 "DISPLAY exige un seul .TEXT ou un seul .FILEPATH")
            if has_file:
                if (not isinstance(values["FILEPATH"], str)
                        or not values["FILEPATH"].strip()):
                    raise FaujaError(item.line, 1, ".FILEPATH doit désigner un fichier texte")
                try:
                    value = Path(values["FILEPATH"]).read_text(encoding="utf-8")
                except UnicodeDecodeError as error:
                    raise FaujaError(item.line, 1, ".FILEPATH doit désigner un fichier texte UTF-8") from error
                except OSError as error:
                    raise FaujaError(item.line, 1, f"fichier .FILEPATH inaccessible : {error}") from error
            else:
                value = values["TEXT"]
        else:
            allowed = {"TEXT", "RETURN", "MODE"} if operation == "CHATGPT" else {"TEXT", "RETURN"}
            if set(values) - allowed or values.get("TEXT") is None:
                raise FaujaError(item.line, 1, "une propriété .TEXT ou .TEXTE est requise")
            if not isinstance(values["TEXT"], str):
                raise FaujaError(item.line, 1, f"{operation} exige un texte")
            value = None
        if operation == "CHATGPT":
            try:
                chat_mode = values.get("MODE")
                if chat_mode not in (None, "SUIVI"):
                    raise ValueError("CHATGPT attend SUIVI pour .MODE.")
                value = chatgpt_conversation.ask(values["TEXT"], follow_up=chat_mode == "SUIVI",
                                                 check_cancelled=check_cancelled, on_text=on_chatgpt_text)
            except ValueError as error:
                raise FaujaError(item.line, 1, str(error)) from error
        elif operation != "DISPLAY":
            raise FaujaError(item.line, 1, f"verbe {item.verb} non implémenté")
        record(value, mode, name)
    if timers:
        _started_at, start_line = next(iter(timers.values()))
        raise FaujaError(start_line, 1, "TIMER doit être fermé par FIN_TIMER")
    if rule_program is not None:
        rule_program.commit()
    return result_state()
