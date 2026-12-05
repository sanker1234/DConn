"""FastAPI REST layer exposing the DConn simulation engine, privacy scopes, and research datasets."""

from pathlib import Path
import sys

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from dconn_api.app import app, create_app

__all__ = ["app", "create_app"]
