"""Small, shared normalizer for Greek and Latin product-name lookup."""

from __future__ import annotations

import re
import unicodedata


def words(value: str) -> list[str]:
    value = unicodedata.normalize("NFD", value.casefold())
    value = "".join(char for char in value if unicodedata.category(char) != "Mn")
    value = value.replace("ς", "σ")
    value = re.sub(r"(?<=\d)[χ×x](?=\d)", "x", value)
    value = re.sub(r"(?<!\w)mε(?!\w)", "με", value)
    return re.findall(r"[^\W_]+", value, flags=re.UNICODE)
