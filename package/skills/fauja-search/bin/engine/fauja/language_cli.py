# SPDX-License-Identifier: MPL-2.0
"""Headless tools shared by the two installed launchers."""
import argparse
import json
from pathlib import Path
import sys


OPTIONS = {"--language-help", "--translate", "--reference", "--simulate", "--safe-run", "--stream", "--receipt",
           "--search", "--search-capabilities"}


def main(argv, *, modux=False, community=False):
    if argv and argv[0] in {"--search", "--search-capabilities"}:
        from FaujaLang.search_cli import main as search_main
        return search_main(argv, modux=modux)
    from FaujaLang import execute_restricted, simulate_script, stream_search, translate_script
    from .command_translation import translate_command
    from .command_simulation import simulate_command, simulate_local_command
    from .language_reference import reference

    target = "COMMANDE" if modux else "FICHIER"
    parser = argparse.ArgumentParser(prog="modux" if modux else "fauja",
                                     description="Outils du langage · sortie UTF-8",
                                     epilog="Recherche locale : --search --help · --search-capabilities")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--reference", type=str.upper, choices=["FR", "EN"], help="Référence Markdown")
    from FaujaLang.languages import LANGUAGES
    group.add_argument("--translate", nargs=2, metavar=("|".join(LANGUAGES), target), help="Traduire sans modifier la source")
    group.add_argument("--simulate", metavar=target, help="Simuler les mutations de fichiers ordinaires")
    if community:
        parser.set_defaults(stream=None, receipt=None)
        parser.allow_abbrev = False
    else:
        group.add_argument("--stream", metavar=target, help="Recherche sans tri, un lot JSON par ligne")
        group.add_argument("--receipt", help="Relire un reçu SoftHUB sans soumettre le plan")
    if not modux:
        group.add_argument("--safe-run", metavar=target, help="Texte et calculs simples sans accès aux fichiers")
    if argv == ["--language-help"]:
        parser.print_help()
        return 0
    args = parser.parse_args(argv)

    def emit(value):
        if not isinstance(value, str):
            value = json.dumps(value, ensure_ascii=False, allow_nan=False) + "\n"
        if hasattr(sys.stdout, "buffer"):
            sys.stdout.buffer.write(value.encode("utf-8"))
            sys.stdout.buffer.flush()
        else:
            print(value, end="", flush=True)

    def read(path):
        return Path(path).read_bytes().decode("utf-8-sig")

    try:
        if args.receipt is not None:
            from softhub_client import HubError
            from .remote_command import authenticated_client, lookup_plan
            try:
                job = lookup_plan(authenticated_client(), args.receipt)
            except HubError as error:
                raise ValueError("Reçu inaccessible dans cette session SoftHUB") from error
            emit({"id": job["id"], "state": job["state"]})
        elif args.reference:
            emit(reference(args.reference))
        elif args.translate:
            lang, value = args.translate
            if modux:
                emit(translate_command(value, lang) + "\n")
            else:
                data = Path(value).read_bytes()
                bom = "\ufeff" if data.startswith(b"\xef\xbb\xbf") else ""
                emit(bom + translate_script(data.decode("utf-8-sig"), lang))
        elif args.simulate is not None:
            if modux:
                preview = simulate_local_command if community else simulate_command
                result = preview(args.simulate)
            else:
                result = simulate_script(Path(args.simulate))
            emit(result)
            if result["blocked"]:
                return 1
        elif args.stream is not None:
            source = args.stream if modux else read(args.stream)
            base = Path.cwd() if modux else Path(args.stream).resolve().parent
            stream_search(source, base, emit, console=modux)
        else:
            with Path(args.safe_run).open("rb") as stream:
                raw = stream.read(1_024_004)
            if len(raw) >= 1_024_004:
                raise ValueError("Script trop long en mode restreint")
            emit(execute_restricted(raw.decode("utf-8-sig")))
    except (OSError, ValueError, RuntimeError) as error:
        print(str(error), file=sys.stderr)
        return 2
    return 0
