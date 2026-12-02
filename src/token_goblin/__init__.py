"""Compare LLM token usage against a shared answer contract."""

from .engine import Case, compare, summarize
from .providers import Provider
from .store import Store

__all__ = ["Case", "Provider", "Store", "compare", "summarize"]
__version__ = "0.1.0"
