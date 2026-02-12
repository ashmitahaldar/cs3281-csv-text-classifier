#!/usr/bin/env python3
import argparse
import csv
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List

try:
    from openai import OpenAI, RateLimitError
except ImportError:  # pragma: no cover
    OpenAI = None
    RateLimitError = Exception

ALLOWED_KEYWORDS = {
    "ai",
    "backend",
    "code",
    "cs2030",
    "database",
    "debugging",
    "desktop",
    "design",
    "documentation",
    "docker",
    "devops",
    "dsa",
    "frameworks",
    "git",
    "groupwork",
    "ide",
    "industry",
    "internships",
    "interest",
    "java",
    "large",
    "network",
    "orbital",
    "oop",
    "performance",
    "security",
    "soft",
    "se",
    "testing",
    "web",
    "workflow",
    "ui",
    "uml",
    "unsure",
    "pending",
}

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

RUBRIC = """You are validating keyword labels for a course expectations dataset.

Keyword definitions:
- ai: AI tools in SE
- backend: backend development, cloud services such as AWS/GCP/Azure, building servers
- code: coding skills, programming best practices, defensive programming, code complexity, maintainability
- cs2030: things related to CS2030 variants
- database: databases, SQL, data management
- debugging: debugging skills, troubleshooting
- desktop: desktop/frontend/gui/fullstack development
- design: software internal design, architecture, patterns, principles, feature/product design
- documentation: writing documentation
- docker: Docker/containerization
- devops: DevOps, CI/CD, deployment
- dsa: data structures and algorithms, CS2040 variants
- frameworks: software frameworks like React/Angular/Django/Flask/Spring
- git: git/version control/GitHub/GitLab/Bitbucket
- groupwork: team projects, teamwork, collaboration
- ide: IDEs such as VSCode/IntelliJ/Eclipse
- industry: industry practices, real-world software engineering
- internships: internships, resume/portfolio project value, interview relevance
- interest: gauging interest in SE as career path
- java: Java language
- large: explicitly large-scale software or large codebase
- network: networks/networking
- orbital: Orbital-related
- oop: object-oriented programming
- performance: optimization, efficiency, scalability
- security: security, secure coding
- soft: soft skills like communication/time management
- se: only general software engineering mention without specificity
- testing: software testing, TDD, unit/integration tests
- web: explicit web mention or known web framework mention
- workflow: workflow/SDLC/agile/project planning/management
- ui: UI/UX
- uml: UML diagrams
- unsure: unsure what to expect

Rules:
1) If expectation is empty or null-like (e.g., N/A, nil), keywords must be empty.
2) If expectation is non-null and no keyword matches, use pending.
3) Keywords are space-separated from the allowed list.
4) pending should not be mixed with other keywords.
"""

SYSTEM_PROMPT = (
    RUBRIC
    + """
Return STRICT JSON with keys:
- verdict: "pass" or "fail"
- suggested_keywords: string (space-separated keywords, empty string only for null-like expectation)
- reason: short reason
No additional keys.
"""
)

BATCH_SYSTEM_PROMPT = (
    RUBRIC
    + """
Return STRICT JSON with key:
- results: array of objects with keys:
  - row_number: integer
  - verdict: "pass" or "fail"
  - suggested_keywords: string
  - reason: short reason
No additional keys.
"""
)


def is_nullish(value: str) -> bool:
    normalized = re.sub(r"\s+", " ", value.strip().lower())
    return normalized in NULL_TOKENS


def parse_keywords(keywords: str) -> List[str]:
    return [k for k in keywords.strip().split() if k]


def deterministic_issues(expectation: str, keywords: str) -> List[str]:
    issues = []
    is_null = is_nullish(expectation)
    parts = parse_keywords(keywords)

    if is_null and keywords.strip():
        issues.append("null expectation should have empty keywords")
    if (not is_null) and (not keywords.strip()):
        issues.append("non-null expectation must have keywords or pending")
    if "pending" in parts and len(parts) > 1:
        issues.append("pending cannot be combined with other keywords")
    if len(parts) != len(set(parts)):
        issues.append("duplicate keywords")

    unknown = [k for k in parts if k not in ALLOWED_KEYWORDS]
    if unknown:
        issues.append("unknown keywords: " + ",".join(unknown))

    return issues


def safe_json_load(response_text: str) -> Dict[str, Any]:
    text = response_text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise


def extract_retry_after_seconds(error_message: str) -> float:
    match = re.search(r"try again in\s+(\d+)s", error_message, re.I)
    if match:
        return float(match.group(1))
    return 20.0


def create_response_with_retries(
    client: OpenAI, model: str, messages: List[Dict[str, str]], max_retries: int
) -> Any:
    attempts = 0
    while True:
        try:
            return client.responses.create(model=model, input=messages)
        except RateLimitError as e:
            attempts += 1
            if attempts > max_retries:
                raise
            wait_seconds = extract_retry_after_seconds(str(e)) + 1.0
            print(f"Rate limited. Retrying in {wait_seconds:.1f}s (attempt {attempts}/{max_retries}).")
            time.sleep(wait_seconds)


def llm_validate_batch(
    client: OpenAI, model: str, batch: List[Dict[str, Any]], max_retries: int
) -> Dict[int, Dict[str, str]]:
    payload = {
        "rows": [
            {
                "row_number": item["row_number"],
                "expectation": item["expectation"],
                "current_keywords": item["current_keywords"],
            }
            for item in batch
        ],
        "allowed_keywords": sorted(ALLOWED_KEYWORDS - {"pending"}) + ["pending"],
    }
    response = create_response_with_retries(
        client,
        model,
        [
            {"role": "system", "content": BATCH_SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
        max_retries=max_retries,
    )
    parsed = safe_json_load(response.output_text)
    results = parsed.get("results", [])
    by_row: Dict[int, Dict[str, str]] = {}
    for result in results:
        row_number = int(result.get("row_number", 0))
        if row_number <= 0:
            continue
        by_row[row_number] = {
            "verdict": str(result.get("verdict", "")).strip().lower(),
            "suggested_keywords": str(result.get("suggested_keywords", "")).strip(),
            "reason": str(result.get("reason", "")).strip(),
        }
    return by_row


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate expectation keyword labels with deterministic checks + LLM.")
    parser.add_argument("--input", default="expectations.csv", help="Input CSV")
    parser.add_argument("--output", default="validation_report.csv", help="Output report CSV")
    parser.add_argument("--model", default="gpt-5-mini", help="LLM model name")
    parser.add_argument("--max-rows", type=int, default=0, help="Maximum rows to validate (0 means all)")
    parser.add_argument("--sleep-seconds", type=float, default=0.0, help="Sleep between LLM calls")
    parser.add_argument("--batch-size", type=int, default=20, help="Rows per LLM request")
    parser.add_argument("--max-retries", type=int, default=8, help="Max retries for rate limit errors")
    parser.add_argument("--dry-run", action="store_true", help="Skip LLM calls; only run deterministic checks")
    args = parser.parse_args()

    input_csv = Path(args.input)
    output_csv = Path(args.output)
    print(f"[start] input={input_csv} output={output_csv} model={args.model} dry_run={args.dry_run}")

    with input_csv.open(newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))

    if not rows:
        raise ValueError(f"{input_csv} is empty.")
    print(f"[load] total rows (excluding header): {len(rows) - 1}")

    if not args.dry_run:
        if OpenAI is None:
            raise RuntimeError("Missing dependency: install with `pip install openai`.")
        if not os.getenv("OPENAI_API_KEY"):
            raise RuntimeError("OPENAI_API_KEY is not set.")
        client = OpenAI()
        print("[init] OpenAI client initialized.")
    else:
        client = None
        print("[init] Dry run mode: skipping OpenAI calls.")

    data_rows = rows[1:]
    if args.max_rows > 0:
        data_rows = data_rows[: args.max_rows]
    print(f"[config] rows_to_process={len(data_rows)} batch_size={args.batch_size} max_retries={args.max_retries}")

    records: List[Dict[str, Any]] = []
    issue_count = 0
    for i, row in enumerate(data_rows, start=2):
        expectation = row[0] if len(row) > 0 else ""
        current_keywords = row[1] if len(row) > 1 else ""
        issues = deterministic_issues(expectation, current_keywords)
        if issues:
            issue_count += 1
        records.append(
            {
                "row_number": i,
                "expectation": expectation,
                "current_keywords": current_keywords,
                "deterministic_issues": "; ".join(issues),
                "llm_verdict": "",
                "llm_suggested_keywords": "",
                "llm_reason": "",
            }
        )
    print(f"[scan] deterministic checks complete. rows_with_issues={issue_count}")

    if not args.dry_run:
        total_batches = (len(records) + args.batch_size - 1) // args.batch_size
        print(f"[llm] starting batched validation. total_batches={total_batches}")
        for start in range(0, len(records), args.batch_size):
            batch = records[start : start + args.batch_size]
            batch_index = (start // args.batch_size) + 1
            start_row = batch[0]["row_number"] if batch else -1
            end_row = batch[-1]["row_number"] if batch else -1
            print(f"[llm] batch {batch_index}/{total_batches} rows={len(batch)} row_numbers={start_row}-{end_row}")
            results_by_row = llm_validate_batch(client, args.model, batch, args.max_retries)
            for item in batch:
                result = results_by_row.get(item["row_number"])
                if result is None:
                    item["llm_verdict"] = "fail"
                    item["llm_reason"] = "missing result from LLM response"
                else:
                    item["llm_verdict"] = result["verdict"]
                    item["llm_suggested_keywords"] = result["suggested_keywords"]
                    item["llm_reason"] = result["reason"]
            batch_failures = sum(1 for item in batch if item["llm_verdict"] == "fail")
            print(f"[llm] batch {batch_index} complete. fails={batch_failures}")
            if args.sleep_seconds > 0:
                print(f"[llm] sleeping for {args.sleep_seconds:.2f}s")
                time.sleep(args.sleep_seconds)

    report_rows = [[
        "row_number",
        "expectation",
        "current_keywords",
        "deterministic_issues",
        "llm_verdict",
        "llm_suggested_keywords",
        "llm_reason",
    ]]
    for item in records:
        report_rows.append(
            [
                item["row_number"],
                item["expectation"],
                item["current_keywords"],
                item["deterministic_issues"],
                item["llm_verdict"],
                item["llm_suggested_keywords"],
                item["llm_reason"],
            ]
        )

    with output_csv.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(report_rows)
    print(f"[write] report rows written: {len(report_rows) - 1}")

    processed = len(records)
    fail_count = sum(1 for item in records if item["llm_verdict"] == "fail")
    print(f"Report written to {output_csv}")
    print(f"Rows processed: {processed}")
    print(f"Rows with deterministic issues: {issue_count}")
    if not args.dry_run:
        print(f"Rows failed by LLM: {fail_count}")


if __name__ == "__main__":
    main()
