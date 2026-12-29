# SPDX-License-Identifier: MPL-2.0
"""Compact, read-only search facade shared by the existing FAUJA launchers."""
from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path
import re
import sys

from .data_search import SearchReturn, capabilities, search_code, search_regex
from .search_contract import PROVIDERS, compact


def _inside(root, value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Chemin de recherche attendu")
    target = (root / Path(value).expanduser()).resolve(strict=True)
    if not target.is_relative_to(root):
        raise ValueError("Chemin extérieur à la racine autorisée")
    return target


def run_search(source, root, selection, *, console=False, check_cancelled=lambda: None, people=None):
    """A single read-only search. Only the skill's pinned photo models may run."""
    from .catalog import Catalog
    from .search import compile_search, search_instruction
    from .semantic import _attributes

    check_cancelled()
    root = Path(root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("La racine doit être un dossier existant")
    catalog = Catalog()
    item = search_instruction(source, catalog, console)
    verb = catalog.resolve_verb(item.verb)
    if not verb or verb.canonical not in {"REGEX", "SEARCH", "IMAGE", "VIDEO", "DOCUMENT"}:
        raise ValueError("Une recherche locale est attendue")
    if people is not None and verb.canonical != "IMAGE":
        raise ValueError("--people est réservé à IMAGE")
    subject = {"IMAGE": "image", "VIDEO": "video"}.get(verb.canonical, "file")
    errors = _attributes(catalog, verb, item.attributes, field_kind=subject, instruction_line=item.line)
    if errors:
        raise ValueError(errors[0]["message"])
    fields = {catalog.resolve_attribute(verb, (), a.name).canonical: a for a in item.attributes}
    if fields.keys() & {"RETURN", "NUDENET"}:
        raise ValueError("Les retours de session et les détecteurs exigent l’interpréteur")
    if verb.canonical == "REGEX":
        from .regex_search import prepare
        spec, saved, origin = prepare(item.attributes, item.line)
        if saved or not origin or origin[0] == "SITE":
            raise ValueError("Recherche locale sans enregistrement attendue")
        kind, path, recursive = origin
        target = _inside(root, path)
        if kind == "FILE" and not target.is_file():
            raise ValueError("Fichier ordinaire attendu")
        return search_regex((spec, None, (kind, str(target), recursive)), root, check_cancelled,
                            selection, result_root=root)
    folder = _inside(root, fields["DESTINATION"].value) if "DESTINATION" in fields else root
    if "CODE" in fields:
        from .code_search import prepare_code_search
        request = prepare_code_search(item.attributes, catalog, verb)
        return search_code(request, str(folder), root, selection=selection,
                           check_cancelled=check_cancelled, result_root=root)
    from .file_projection import project
    plan = compile_search(item.attributes, catalog, verb, base_dir=root)
    if plan.root.resolve(strict=True) != folder or plan.detection:
        raise ValueError("Requête de fichiers incompatible")
    if people is not None:
        from .photo_filter import project_people
        return project_people(replace(plan, root=folder), root, selection, check_cancelled, people)
    return project(replace(plan, root=folder), selection, check_cancelled, result_root=root)


def _token_counter(name):
    if name is None:
        return None
    try:
        import tiktoken
        encoding = tiktoken.get_encoding(name)
    except (ImportError, ValueError, OSError) as exc:
        raise ValueError(f"Tokenizer indisponible : {name}") from exc
    return lambda text: len(encoding.encode_ordinary(text))


def _emit(payload, stream):
    if hasattr(stream, "buffer"):
        stream.buffer.write(payload)
        stream.buffer.flush()
    else:
        stream.write(payload.decode("utf-8"))


def main(argv=None, *, modux=False):
    parser = argparse.ArgumentParser(prog="modux" if modux else "fauja", allow_abbrev=False,
                                     description="Recherche locale FAUJA · contrat v2 · JSON UTF-8")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--search", metavar="COMMANDE" if modux else "FICHIER",
                       help="Recherche unique, ou - pour lire l’entrée standard")
    group.add_argument("--search-capabilities", nargs="?", const=True, choices=tuple(PROVIDERS),
                       help="Inventaire complet ou champs d’un seul fournisseur")
    parser.add_argument("--root", type=Path, help="Dossier autorisé pour les sources")
    parser.add_argument("--return", dest="fields", action="append", help="Champ ou agrégation, répétable")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--first", action="store_true")
    parser.add_argument("--max-bytes", type=int)
    parser.add_argument("--max-tokens", type=int)
    parser.add_argument("--tokenizer", choices=["o200k_base"])
    parser.add_argument("--group", dest="groups", action="append", default=[])
    parser.add_argument("--context", type=int, default=0)
    parser.add_argument("--diagnostics", action="store_true")
    parser.add_argument("--people", metavar="MODE", help="IMAGE : rapide (4 threads) ou precision (6)")
    parser.add_argument("--people-workers", type=int, metavar="N", help="Threads photo, de 1 à 8")
    args = parser.parse_args(argv)
    try:
        if args.people_workers is not None and args.people is None:
            raise ValueError("--people-workers nécessite --people")
        if args.search_capabilities is not None:
            if args.people is not None:
                raise ValueError("--people nécessite une recherche IMAGE")
            name = None if args.search_capabilities is True else args.search_capabilities
            _emit(compact(capabilities(provider=name)), sys.stdout)
            return 0
        if not args.root or not args.fields:
            raise ValueError("--root et --return sont obligatoires pour cette recherche")
        groups = tuple(int(g) if g.isdecimal() else g for g in args.groups)
        selection = SearchReturn(tuple(args.fields), limit=args.limit, first=args.first, groups=groups,
                                 context=args.context, max_bytes=args.max_bytes, max_tokens=args.max_tokens,
                                 count_tokens=_token_counter(args.tokenizer), diagnostics=args.diagnostics)
        if args.search == "-":
            source = sys.stdin.buffer.read(1_024_004).decode("utf-8-sig")
        elif modux:
            source = args.search
        else:
            with Path(args.search).open("rb") as stream:
                source = stream.read(1_024_004).decode("utf-8-sig")
        if len(source.encode()) > 1_024_000:
            raise ValueError("Requête trop longue")
        people = None
        if args.people is None:
            result = run_search(source, args.root, selection, console=modux)
        else:
            from .photo_filter import cli_diagnostics, configure
            people = configure(args.people, args.people_workers, selection)
            with cli_diagnostics():
                result = run_search(source, args.root, selection, console=modux, people=people)
        _emit(result.compact(), sys.stdout)
        if result.truncated or args.diagnostics:
            status = result.status(args.diagnostics)
            if people is not None and args.diagnostics:
                status["people_workers"] = people.workers
            _emit(compact(status) + b"\n", sys.stderr)
        return 3 if result.truncated else 0
    except (OSError, ValueError, SyntaxError, RuntimeError, LookupError, re.error, OverflowError,
            ImportError, AttributeError) as error:
        _emit((str(error) + "\n").encode("utf-8", "replace"), sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
