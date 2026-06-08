from __future__ import annotations

import re

_TOKEN_RE = re.compile(r"\w+|[^\w\s]", re.UNICODE)


def estimate_tokens(text: str) -> int:
    """Rough token estimate without external dependencies.

    This intentionally overweights symbols/code a bit because code tends to
    tokenize less compactly than prose in common LLM tokenizers.
    """
    if not text:
        return 0
    words_and_symbols = _TOKEN_RE.findall(text)
    line_count = max(1, text.count("\n") + 1)
    code_bonus = 0
    if any(marker in text for marker in ["{", "}", "=>", "function", "class ", "def ", "import ", "export "]):
        code_bonus += int(len(words_and_symbols) * 0.15)
    if line_count > 30:
        code_bonus += int(line_count * 0.5)
    return max(1, int(len(words_and_symbols) * 0.75) + code_bonus)
