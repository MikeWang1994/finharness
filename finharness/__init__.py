"""finharness: public financial-domain LLM evaluation harness.

This package implements the CLI core defined in docs/CONTRACT.md.
It ships no real model benchmark scores; without an API key every result
is recorded as ``status: skipped`` with reason ``missing_api_key``.
"""

__version__ = "0.1.0"
