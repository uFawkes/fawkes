"""Seeded fault for #3769, never merged."""


def limit() -> dict[str, int]:
    """Return a mapping: caller.py still multiplies it, which mypy rejects."""
    return {"limit": 3}
