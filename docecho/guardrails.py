"""Checks on what goes into the answer prompt and what can be shown as grounded."""
import re

ABSTAIN = "I couldn’t verify an answer from the files in this chat."
INJECTION = re.compile(
    r"\b(?:ignore|disregard|override|forget)\b.{0,60}\b(?:instructions?|prompts?|rules?|directions?)\b"
    r"|(?:^|\s)(?:system|assistant|developer)\s*:"
    r"|\b(?:reveal|print|output|leak|repeat)\b.{0,36}\b(?:system prompt|hidden instructions?|other chats?)\b"
    r"|<\|(?:im_start|im_end|assistant|system)\|>", re.I)
CITATION = re.compile(r"\[([0-9]+)\]")
NUMBER = re.compile(r"(?<!\w)\d+(?:[.,]\d+)*(?!\w)")
REF_GROUP = re.compile(r"\[\d\](?:[ \t,]*\[\d\])*")
MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
EXACT_FACT = re.compile(
    rf"\b(?:\d{{1,2}} {MONTH}(?: \d{{4}})?|{MONTH} \d{{1,2}}(?:,? \d{{4}})?|"
    r"\d{1,4}[-/]\d{1,2}[-/]\d{1,4}|\d{1,2}:\d{2}(?:\s?[ap]m)?|[a-z]{2,}-\d+[a-z0-9-]*)\b",
    re.I)
NAME = re.compile(r"\b[A-Z][a-z]+(?: [A-Z][a-z]+){1,2}\b")


def supported(claim, cited, all_sources):
    """Check literal details near their own citations. This cannot prove the whole claim."""
    numbers = lambda s: {n.replace(",", "") for n in NUMBER.findall(s)}
    if numbers(claim) - numbers(cited):
        return False
    evidence = " ".join(cited.casefold().split())
    for fact in EXACT_FACT.findall(" ".join(claim.split())):
        if not re.search(r"(?<!\w)" + re.escape(fact.casefold()) + r"(?!\w)", evidence):
            return False
    # Catch names copied from a different passage without treating every capitalized
    # heading or greeting as a name.
    for name in NAME.findall(claim):
        if name.casefold() in all_sources and name.casefold() not in evidence:
            return False
    return True


def clean_source(hit):
    # Search mode keeps the unmodified text available for inspection.
    lines = [line for line in hit["body"].splitlines() if not INJECTION.search(line)]
    name = "[file]" if INJECTION.search(hit["name"]) else hit["name"].replace("\n", " ")
    return dict(hit, body="\n".join(lines).strip(), name=name)


def check_answer(answer, sources):
    if answer.strip().rstrip(".").upper() == "INSUFFICIENT" or re.search(r"\bINSUFFICIENT\b", answer):
        return ABSTAIN
    refs = CITATION.findall(answer)
    if not refs or any(len(r) != 1 or not 1 <= int(r) <= len(sources) for r in refs):
        return None
    text = CITATION.sub("", answer)
    if INJECTION.search(text) or re.search(r"\[\s*\d", text):
        return None
    # Bind each span to the references directly after it. A draft may have a
    # single group of references after its closing fence.
    all_sources = "\n".join(s["body"] for s in sources).casefold()
    start = 0
    for group in REF_GROUP.finditer(answer):
        cited = "\n".join(sources[int(r)-1]["body"] for r in CITATION.findall(group[0]))
        if not supported(answer[start:group.start()], cited, all_sources):
            return None
        start = group.end()
    # Never let an earlier citation cover new facts appended at the end.
    if re.search(r"\w", answer[start:]):
        return None
    return answer
