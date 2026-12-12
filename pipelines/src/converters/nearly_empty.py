# Shorter than this after conversion, a page is a shell: script-rendered, or a frameset.
MIN_MARKDOWN_CHARS = 200


def is_nearly_empty(markdown: str) -> bool:
    return len(markdown.strip()) < MIN_MARKDOWN_CHARS
