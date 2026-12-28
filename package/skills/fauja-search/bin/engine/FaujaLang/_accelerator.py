# SPDX-License-Identifier: MPL-2.0
"""Optional CPython extension. Mobile and source-only installs use Python."""
import os

native = None
if os.environ.get("FAUJA_DISABLE_NATIVE") != "1":
    try:
        from . import _native as native
    except ImportError:
        pass
