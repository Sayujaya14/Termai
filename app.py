"""Launch the Termai web UI (delegates to web/app.py)."""
import importlib.util
import os
import sys

_root = os.path.dirname(os.path.abspath(__file__))
if _root not in sys.path:
    sys.path.insert(0, _root)

_path = os.path.join(_root, "web", "app.py")
_spec = importlib.util.spec_from_file_location("termai_web_app", _path)
_mod = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(_mod)
