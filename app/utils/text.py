"""
Text Processing Utilities for OpenStudio
"""

def count_words(text: str) -> int:
    """
    Central, deterministic word counting function used across OpenStudio.
    Splits on whitespace.
    """
    if not text or not text.strip():
        return 0
    return len(text.split())
