# SPDX-License-Identifier: MPL-2.0
from __future__ import annotations
import sys
from FaujaLang.search_cli import main
if __name__ == '__main__':
    args=sys.argv[1:]
    if args==['--version']:
        print('FAUJA Search 1.0.0 (FAUJA search contract 2, engine 6.135.0b631)')
        sys.exit(0)
    modux=args[:1]==['modux']
    sys.exit(main((args[1:] if modux else args) or ['--help'],modux=modux))
