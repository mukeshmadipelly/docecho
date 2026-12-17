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
    evidence = "\n".join(sources[int(r)-1]["body"] for r in refs)
    # Reject unsupported numerical claims, including citations to unrelated amounts.
    normalize = lambda t: {n.replace(",", "") for n in NUMBER.findall(t)}
    if normalize(text) - normalize(evidence):
        return None
    return answer
