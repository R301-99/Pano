"""Pano — A self-evolving coding agent system."""

from pathlib import Path

__version__ = "0.1.0"

PROJECT_ROOT: Path = Path(__file__).parent.parent.parent

try:
    import litellm
    litellm.ssl_verify = False
except ImportError:
    pass
