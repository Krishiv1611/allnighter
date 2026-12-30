"""Hide passwords and keys before anything is saved."""
import re

# Keys with a well-known shape: OpenAI, GitHub, AWS, login tokens, Google, Slack,
# Stripe, Groq, Hugging Face, npm, Supabase, xAI and GitLab.
KEY_PATTERN = (
    r"(?:"
    r"sk-[A-Za-z0-9_-]{16,}"
    r"|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|github_pat_\w{20,}"
    r"|AKIA[A-Z0-9]{16}"
    r"|Bearer\s+(?!(?:(?i:your|my|the|example|placeholder|xxx)[A-Za-z_.-]*|[A-Z_]+)(?![A-Za-z0-9._-]))[A-Za-z0-9._-]{16,}"
    r"|eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]*"
    r"|AIza[\w-]{30,}"
    r"|xox[abprs]-[A-Za-z0-9-]{10,}"
    r"|[srp]k_(?:live|test)_\w{10,}"
    r"|gsk_\w{20,}"
    r"|hf_[A-Za-z0-9]{20,}"
    r"|npm_[A-Za-z0-9]{30,}"
    r"|sb_secret_[\w-]{20,}"
    r"|AQ\.[\w-]{35,}"
    r"|xai-[A-Za-z0-9]{40,}"
    r"|glpat-[\w-]{20,}"
    r")"
)

# A key normally starts a word, so "task-management" isn't one. In command
# output the preceding program may have printed text without a newline.
KNOWN_KEYS = re.compile(r"(?<![A-Za-z0-9])" + KEY_PATTERN)
OUTPUT_KEYS = re.compile(KEY_PATTERN)

# A secret name followed by its value, such as API_KEY=abc or password: abc.
NAMED_SECRETS = re.compile(
    r"(?<![A-Za-z0-9_])([A-Za-z0-9_]*(?:password|passwd|secret|api_?key|access_?token|auth_?token)[\"']?\s*[=:]\s*)"
    r"[^\s,;]+",
    re.IGNORECASE,
)

# Settings such as GITHUB_TOKEN=abc. Only capital letters, so code like "token = 1" stays.
SECRET_SETTINGS = re.compile(r"\b([A-Z0-9_]*(?:TOKEN|KEY|SECRET|PASS|PASSWORD|PWD|CREDENTIALS)=|DATABASE_URL=)[^\s=]\S*")

# A whole private key, from its first line to its last.
PRIVATE_KEY = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.DOTALL)

# The password in an address, such as postgres://name:password@server.
PASSWORD_IN_ADDRESS = re.compile(r"(?<!\w)(\w+://[^\s:/@]+:)[^\s/@]+@")


def hide_secrets(text, *, raw_output=False):
    """Replace likely secrets with [hidden]. This can't catch every secret."""
    text = PRIVATE_KEY.sub("[hidden]", text)
    text = (OUTPUT_KEYS if raw_output else KNOWN_KEYS).sub("[hidden]", text)
    text = SECRET_SETTINGS.sub(r"\1[hidden]", text)
    text = PASSWORD_IN_ADDRESS.sub(r"\1[hidden]@", text)
    return NAMED_SECRETS.sub(r"\1[hidden]", text)
