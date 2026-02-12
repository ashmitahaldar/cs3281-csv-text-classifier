#!/usr/bin/env python3
import argparse
import csv
import re
from pathlib import Path

NULL_TOKENS = {
    "",
    "-",
    "na",
    "n/a",
    "nil",
    "none",
    "n.a.",
    "#name?",
    "no",
    "nope",
    ".",
    "null",
}

# Ordered keyword checks. Match order determines output keyword order.
RULES = [
    ("ai", [r"\bai\b", r"artificial intelligence", r"ai agents?", r"ai tools?"]),
    (
        "backend",
        [
            r"\bbackend\b",
            r"cloud (computing )?(tools?|services?)",
            r"\baws\b",
            r"azure",
            r"\bgcp\b",
            r"hosting backend",
            r"build(ing)? servers?",
        ],
    ),
    (
        "code",
        [
            r"coding skills?",
            r"programming best practices?",
            r"clean(,| and)? (readable|maintainable|modular)? ?code",
            r"better code",
            r"code maintainability",
            r"good quality code",
            r"write (better |good )?code",
            r"code review",
            r"defensive programming",
            r"code complexity",
            r"coding ability",
        ],
    ),
    ("cs2030", [r"cs2030"]),
    ("database", [r"database", r"\bsql\b", r"data management"]),
    ("debugging", [r"debug", r"troubleshoot", r"bugs? in my code"]),
    ("desktop", [r"\bdesktop\b", r"\bfrontend\b", r"\bfullstack\b", r"\bgui\b", r"front end"]),
    (
        "design",
        [
            r"design patterns?",
            r"software architecture",
            r"system design",
            r"api design",
            r"feature design",
            r"product design",
            r"internal design",
            r"design principles",
            r"architectures?",
        ],
    ),
    ("documentation", [r"documentation", r"user guide", r"server guide", r"proper user guide"]),
    ("docker", [r"docker", r"containeri[sz]ation"]),
    ("devops", [r"\bdevops\b", r"\bci\s*/\s*cd\b", r"ci-cd", r"deployment", r"github actions", r"pipelines?"]),
    ("dsa", [r"data structures?", r"algorithms?", r"cs2040"]),
    ("frameworks", [r"frameworks?", r"\breact\b", r"angular", r"django", r"flask", r"\bspring\b", r"\blibraries\b"]),
    ("git", [r"\bgit\b", r"github", r"gitlab", r"bitbucket", r"pull requests?", r"version control", r"\bpr\b", r"\bprs\b"]),
    ("groupwork", [r"team work", r"teamwork", r"work in teams?", r"teammates?", r"collaborat", r"group", r"team setting"]),
    ("ide", [r"\bvscode\b", r"\bintellij\b", r"\beclipse\b", r"\bide\b"]),
    ("industry", [r"industry", r"real[- ]world", r"professional world", r"industrial standard"]),
    ("internships", [r"internship", r"interview prep", r"portfolio", r"resume", r"job interviews?"]),
    (
        "interest",
        [
            r"whether .*software engineering.*for me",
            r"potential career path",
            r"want to pursue se",
            r'role\s+"?software engineer"?\s+really do',
            r"gauge interest",
        ],
    ),
    ("java", [r"\bjava\b"]),
    ("large", [r"large[- ]scale", r"large codebases?", r"larger scale projects", r"big groups?", r"more than 2 team members"]),
    ("network", [r"network", r"networking"]),
    ("orbital", [r"orbital"]),
    ("oop", [r"\boop\b", r"object[- ]oriented"]),
    ("performance", [r"performance", r"efficien", r"scalab", r"optimization", r"concurrency", r"multithreading"]),
    ("security", [r"security", r"secure coding", r"safe software engineering"]),
    ("soft", [r"communication", r"time management", r"soft skills?"]),
    ("testing", [r"test(ing)?", r"tdd", r"test[- ]driven", r"unit tests?", r"integration tests?"]),
    ("web", [r"\bweb\b", r"website", r"web applications?", r"web interface", r"\breact\b", r"angular", r"django", r"flask"]),
    (
        "workflow",
        [
            r"workflow",
            r"\bsdlc\b",
            r"\bagile\b",
            r"\bscrum\b",
            r"\bjira\b",
            r"\bconfluence\b",
            r"project management",
            r"\bplanning\b",
            r"\bplan\b",
            r"lifecycle",
            r"from[- ]design[- ]to[- ]deployment",
            r"steps to take",
        ],
    ),
    ("ui", [r"\bui\b", r"user interface", r"user experience", r"\bux\b"]),
    ("uml", [r"\buml\b"]),
    ("unsure", [r"not sure", r"unsure", r"hard for me to specify", r"anything and everything"]),
]

COMPILED = [(k, [re.compile(p, re.I) for p in pats]) for k, pats in RULES]


def is_nullish(value: str) -> bool:
    normalized = re.sub(r"\s+", " ", value.strip().lower())
    return normalized in NULL_TOKENS


def classify(expectation: str) -> str:
    text = expectation.strip()
    if is_nullish(text):
        return ""

    matches = []
    for keyword, patterns in COMPILED:
        if any(p.search(text) for p in patterns):
            matches.append(keyword)

    low = text.lower()
    has_swe_ref = bool(re.search(r"\b(swe|software engineering|se)\b", low))
    specific = [k for k in matches if k not in {"industry", "internships", "interest", "soft", "unsure"}]
    if has_swe_ref and not specific:
        matches.append("se")

    # Enforce explicit size cue for 'large'.
    if "large" in matches and not re.search(r"large|larger|big|more than 2", low):
        matches = [k for k in matches if k != "large"]

    deduped = []
    seen = set()
    for keyword in matches:
        if keyword not in seen:
            deduped.append(keyword)
            seen.add(keyword)

    return " ".join(deduped) if deduped else "pending"


def run(input_csv: Path, output_csv: Path) -> None:
    with input_csv.open(newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))

    if not rows:
        raise ValueError(f"{input_csv} is empty.")

    output_rows = [["Expectations", "Keywords"]]
    for row in rows[1:]:
        expectation = row[0] if row else ""
        output_rows.append([expectation, classify(expectation)])

    with output_csv.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(output_rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Fill keyword labels for expectations.csv")
    parser.add_argument("--input", default="expectations.csv", help="Input CSV path")
    parser.add_argument("--output", default="expectations.csv", help="Output CSV path")
    args = parser.parse_args()

    input_csv = Path(args.input)
    output_csv = Path(args.output)
    run(input_csv, output_csv)
    print(f"Updated {output_csv}")


if __name__ == "__main__":
    main()
