# SPDX-License-Identifier: MPL-2.0
from __future__ import annotations
import sys
if __name__ == '__main__':
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.stdout.reconfigure(encoding="utf-8")
    args=sys.argv[1:]
    if args==['--version']:
        print('FAUJA Search v1.1.0b1 (FAUJA search contract 2, engine 6.135.0b631)')
        sys.exit(0)
    from FaujaLang.search_cli import main
    modux=args[:1]==['modux']
    sys.exit(main((args[1:] if modux else args) or ['--help'],modux=modux))
