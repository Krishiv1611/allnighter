"""Hide passwords and keys before anything is saved."""
import re

# Keys with a well-known shape, such as OpenAI, GitHub and AWS keys.
KNOWN_KEYS = re.compile(
    r"sk-[A-Za-z0-9_-]{16,}"
    r"|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|AKIA[A-Z0-9]{16}"
    r"|Bearer\s+[A-Za-z0-9._-]{16,}"
)

# A secret name followed by its value, such as API_KEY=abc or password: abc.
NAMED_SECRETS = re.compile(
    r"([A-Za-z0-9_]*(?:password|passwd|secret|api_?key|access_?token|auth_?token)[\"']?\s*[=:]\s*)"
    r"[^\s,;]+",
    re.IGNORECASE,
)


def hide_secrets(text):
    """Replace likely secrets with [hidden]. This can't catch every secret."""
    text = KNOWN_KEYS.sub("[hidden]", text)
    return NAMED_SECRETS.sub(r"\1[hidden]", text)
