"""Tiny {{placeholder}} renderer for email, SMS and reply templates."""

from __future__ import annotations

import re

PLACEHOLDER = re.compile(r"\{\{\s*([a-z_.]+)\s*\}\}")


def render(text: str, values: dict[str, str]) -> str:
    """Replace known placeholders; unknown ones stay visible so nobody sends a blank."""
    return PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), text)


def placeholders(text: str) -> list[str]:
    return sorted(set(PLACEHOLDER.findall(text)))
