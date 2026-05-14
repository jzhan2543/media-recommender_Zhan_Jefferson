"""Test fixtures + sys.modules stubs for graph tests.

Stream C owns `src/llm/parse_brief.py`, `src/llm/ask_followup.py`, and
`src/llm/compose.py`. Those modules may not exist yet when this test runs.
We register stub modules in `sys.modules` so:

  1. Lazy imports inside graph node bodies resolve without ImportError.
  2. `unittest.mock.patch("src.llm.<name>.<fn>", ...)` works because the
     module object exists with the named attribute.

If Stream C's real modules ARE present at import time, we leave them alone.
"""

from __future__ import annotations

import sys
import types
from unittest.mock import MagicMock


def _ensure_stub_module(module_name: str, attr_name: str) -> None:
    """Register a stub module with one named attribute if not already imported."""
    if module_name in sys.modules:
        return
    module = types.ModuleType(module_name)
    setattr(module, attr_name, MagicMock(name=f"{module_name}.{attr_name}"))
    sys.modules[module_name] = module


_ensure_stub_module("src.llm.parse_brief", "parse_brief")
_ensure_stub_module("src.llm.ask_followup", "ask_followup")
_ensure_stub_module("src.llm.compose", "compose")
