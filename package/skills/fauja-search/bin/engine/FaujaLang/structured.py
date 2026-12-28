# SPDX-License-Identifier: MPL-2.0
"""Named Modux blocks. Keep list literals after '=' distinct from contexts."""

import re

from .command_words import CommandSyntaxError, lex_words, read_value

NAME = re.compile(r"[^\W\d]\w*(?:\.[^\W\d]\w*)*")


def parse_stage(source):
    from .core import Attribute, Instruction

    tokens = lex_words(source, pipes=True)
    i = 0

    def at(kind):
        return i < len(tokens) and tokens[i].kind == kind

    def fail(message):
        pos = tokens[i].start if i < len(tokens) else len(source)
        raise CommandSyntaxError(message, source, pos, pos + int(i < len(tokens)))

    def name():
        nonlocal i
        if not at("word") or not NAME.fullmatch(tokens[i].value):
            fail("nom attendu")
        i += 1
        return tokens[i - 1].value.upper()

    def fields(depth):
        nonlocal i
        if depth > 32:
            fail("trop de contextes imbriqués")
        items = []
        while i < len(tokens) and not at("]"):
            if items and tokens[i].start == tokens[i - 1].end:
                fail("espace attendu entre les attributs")
            column = tokens[i].start + 1
            key = name()
            if at("["):
                i += 1
                items.append(Attribute(key, None, 1, children=fields(depth + 1), column=column))
            elif at("="):
                i += 1
                quoted = at("string")
                if at("[") or at("{"):
                    value, i = read_value(tokens, i, source, enum_constants=True)
                elif quoted or at("word"):
                    value = tokens[i].value
                    i += 1
                else:
                    fail("valeur attendue")
                items.append(Attribute(key, value, 1, quoted=quoted, column=column))
            else:
                fail("= ou [ attendu")
        if depth:
            if not at("]"):
                fail("] attendu")
            if not items:
                fail("contexte vide")
            i += 1
        return items

    if "\n" in source.strip() or "\r" in source.strip():
        fail("Modux attend une ligne. Pour plusieurs lignes, utilisez VERBE: et .ATTRIBUT: en FAUJA")
    verb = name()
    if verb == "FAUJA":
        verb = name()
    wrapped = at("[")
    i += int(wrapped)
    attrs = fields(int(wrapped))
    if i != len(tokens):
        fail("fin de commande attendue")
    return Instruction(verb, attrs, 1)


def flatten(source):
    """Translate legacy catalog blocks to existing qualified arguments, verbatim values."""
    if "[" not in source:
        return source
    t = lex_words(source)
    if not any(
        k.kind == "[" and idx and t[idx - 1].kind == "word" and t[idx - 1].end == k.start
        for idx, k in enumerate(t)
    ):
        return source
    if len(t) < 3 or t[0].kind != "word" or t[1].kind != "word":
        return source
    if "\n" in source.strip() or "\r" in source.strip():
        raise CommandSyntaxError("bloc Modux sur une ligne attendu", source, 0, len(source))
    stack, out, literal = [], [source[: t[1].end]], 0
    i = 2
    while i < len(t):
        k = t[i]
        if literal or k.kind in ("[", "{") and i != 2:
            if k.kind in ("[", "{"):
                literal += 1
            elif k.kind in ("]", "}"):
                literal -= 1
            out.append(source[t[i - 1].end : k.end])
        elif k.kind == "[" and i == 2:
            stack.append(("", i))
        elif k.kind == "]":
            if not stack or stack.pop()[1] == i - 1:
                raise CommandSyntaxError("crochet inattendu ou contexte vide", source, k.start, k.end)
        elif k.kind == "word" and i + 1 < len(t) and t[i + 1].kind == "[" and k.end == t[i + 1].start:
            if len(stack) >= 32:
                raise CommandSyntaxError("imbrication trop profonde", source, k.start, k.end)
            stack.append((k.value + ".", i + 1))
            i += 1
        elif k.kind == "word" and i + 1 < len(t) and t[i + 1].kind == "=":
            out.append(" " + "".join(p for p, _ in stack) + k.value)
        else:
            out.append(source[t[i - 1].end : k.end])
        i += 1
    if stack:
        raise CommandSyntaxError("] attendu", source, len(source), len(source))
    return "".join(out)
