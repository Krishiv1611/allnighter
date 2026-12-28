"""The kinds of proof that a hackathon project can show, and how to find them in a README.

No AI is used, so we can look at every rival. These are the rivals' own claims,
and nobody has checked them.
"""
import re

KINDS = {
    "users": "real people used it",
    "expert": "an expert checked it",
    "merged": "strangers accepted its work",
    "run": "it ran for hours without help",
    "benchmark": "it was measured",
    "tests": "it was tested hard",
}
COUNT = r"(?<![\d.])\d[\d,]*(?:\.\d+)?\s?[k+]*(?![.\d])"
PEOPLE = (
    r"(?:users|people|students|patients|parents|teachers|farmers|customers|testers|participants|volunteers|developers|engineers|teams|families"
    r"|clinics|schools|shops|businesses|companies|households)"
)
USED = r"(?:tried|tested|used|piloted|interviewed|surveyed|asked|onboarded|signed up|feedback|pilot|beta)"
RESULT = r"(?:accuracy|accurate|precision|recall|f1|auc|success rate|pass rate|win rate|error rate|resolved|solved|benchmark\w*|swe-bench|baseline|faster|cheaper|fewer)"
EXPERT = r"(?:doctors?|physicians?|clinicians?|nurses?|pharmacists?|lawyers?|teachers?|professors?|scientists?|auditors?|domain experts?|experts?)"
PATTERNS = {
    "users": rf"\b{USED}\b[^.]{{0,40}}{COUNT} (?:[\w-]+ ){{0,2}}{PEOPLE}\b|{COUNT} (?:[\w-]+ ){{0,2}}{PEOPLE}\b[^.]{{0,40}}\b{USED}\b|{COUNT} (?:downloads|installs|active users|sign-?ups)\b",
    "expert": rf"\b(?:reviewed|validated|checked|verified|approved|rated|confirmed) (?:by|with) (?:[\w-]+ ){{0,3}}{EXPERT}\b",
    "merged": rf"\bmerged\b[^.]{{0,40}}\b(?:pull requests?|prs?)\b[^.]{{0,40}}\d|{COUNT} (?:[\w-]+ ){{0,3}}(?:pull requests?|prs?)\b[^.]{{0,30}}\bmerged\b"
              rf"|{COUNT} merged (?:upstream )?(?:pull requests?|prs?)\b|\bmerged (?:upstream|into)\b[^.]{{0,60}}github\.com",
    "run": rf"\b(?:ran|run|running|runs|unattended|autonomously|alone|uptime|nonstop|non-stop|continuously)\b[^.]{{0,30}}{COUNT}[ -]?(?:hours?|hrs?|days?)\b"
           rf"|{COUNT}[ -]?(?:hours?|hrs?|days?)\b[^.]{{0,30}}\b(?:unattended|autonomously|uptime|nonstop|non-stop|continuously|without (?:a )?(?:crash|stop|help|intervention))|\d\d\.\d+ ?% uptime",
    "benchmark": rf"\b{RESULT}\b[^.\n]{{0,40}}\b\d[\d,.]*\s?(?:%|x\b|/ ?\d)|\b\d[\d,.]*\s?(?:%|x) (?:[\w-]+ ){{0,3}}{RESULT}\b|\b0\.\d+ (?:f1|auc|precision|recall)\b|\b(?:f1|auc|precision|recall)\b\W{{1,6}}0\.\d+",
    "tests": rf"{COUNT} (?:[\w-]+ ){{0,3}}(?:tests|test cases|assertions|scenarios)\b(?! will)|\b\d+ ?/ ?\d+ (?:tests )?pass|\d+ ?% (?:[\w-]+ )?coverage|\b(?:red[- ]teamed|(?:load|stress|penetration)[- ]tested|fuzzed)\b",
}
# What a project plans or could do is no proof. Neither are price lists, schedules and merges into its own branch.
PLANNED = re.compile(
    r"\b(?:will|would|plan(?:s|ned)?|future|goals?|roadmap|next steps?|could|targets?|aims?|to-?do|coming soon|up to|supports?|weight|minimum|at least|must"
    r"|every \d+|free (?:forever|tier|plan)|retention|streak|(?:to|into) `?(?:main|master|dev)\b|feature branch\w*|contributions)\b|/(?:month|account)|\[ \]", re.IGNORECASE)
LINK_LIST = re.compile(r"\W*[\w.-]+/[\w.-]+ \(github\.com")  # this line is about somebody else's project
MANY_TESTS = 10  # files. A few come with every template
MAX_QUOTE = 160
MAX_SENTENCE = 400


def shorten(text):
    return text if len(text) <= MAX_QUOTE else text[:MAX_QUOTE] + "..."


def find_proof(readme, files):
    """{kind: the sentence that claims it}. `readme` is the whole text, because results often stand far down."""
    found = {}
    for line in readme.splitlines():
        for sentence in re.split(r"(?<=[.!?])\s+", line):
            sentence = sentence[:MAX_SENTENCE]
            if PLANNED.search(sentence) or LINK_LIST.match(sentence):
                continue
            for kind, pattern in PATTERNS.items():
                if kind not in found and re.search(pattern, sentence, re.IGNORECASE):
                    found[kind] = shorten(sentence.strip(" -*#>|\t"))
    tests = sum(bool(re.search(r"(^|/)(tests?|__tests__|spec)/.*\.\w+$|\.(test|spec)\.|(^|/)test_\w+\.", file)) for file in files)
    if tests >= MANY_TESTS:
        found.setdefault("tests", f"{tests} test files")
    if any(re.search(r"(^|/)(benchmarks?|evals?)/", file) for file in files):
        found.setdefault("benchmark", "a folder with benchmarks")
    return found


def get_kind(item):
    """Which kind of proof one of our own pieces of evidence is, or ""."""
    if item.get("kind") in KINDS:
        return item["kind"]
    if re.match(r"https://github\.com/[^/]+/[^/]+/pull/\d+", item["proof"]):
        return "merged"
    if "run" in item:
        return "run"
    return next((kind for kind, pattern in PATTERNS.items() if re.search(pattern, item["claim"], re.IGNORECASE)), "")
