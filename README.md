# Expectations Keyword Labeling and Validation

This folder contains two scripts:

1. `fill_expectations_keywords.py`
Fills the `Keywords` column in a CSV based on rubric-driven keyword matching.

2. `validate_expectations_with_llm.py`
Validates existing labels using:
- deterministic rule checks
- LLM semantic audit (OpenAI API)

## Files

- Input CSV: `expectations.csv`
- Filled output CSV: `expectations.csv` (in-place by default)
- Validation report: `validation_report.csv`

## Prerequisites

- Python 3
- (For LLM validation) OpenAI API key

## Setup (Recommended: virtual environment)

From the project root folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install openai
```

Set API key in the same terminal session:

```bash
export OPENAI_API_KEY="your_api_key_here"
```

Optional check:

```bash
python -c "import openai; print(openai.__version__)"
```

## Script 1: Fill Keywords

Run in-place:

```bash
python fill_expectations_keywords.py \
  --input expectations.csv \
  --output expectations.csv
```

Write to a different file:

```bash
python fill_expectations_keywords.py \
  --input expectations.csv \
  --output expectations_filled.csv
```

## Script 2: Validate Output

### Deterministic checks only (no API usage)

```bash
python validate_expectations_with_llm.py \
  --input expectations.csv \
  --output validation_report.csv \
  --dry-run
```

### Full LLM validation

```bash
python validate_expectations_with_llm.py \
  --input expectations.csv \
  --output validation_report.csv \
  --model gpt-5-mini \
  --batch-size 40 \
  --max-retries 12
```

## Validator Output Format

`validation_report.csv` contains:

- `row_number`
- `expectation`
- `current_keywords`
- `deterministic_issues`
- `llm_verdict` (`pass` / `fail`)
- `llm_suggested_keywords`
- `llm_reason`

## Runtime Logs

The validator prints progress logs:

- load/start info
- configuration info
- deterministic scan summary
- per-batch LLM progress
- retry messages on rate limit
- final write summary

## Troubleshooting

### 1) `externally-managed-environment` when installing packages

Use a virtual environment (`python3 -m venv .venv`) and install inside it.

### 2) `OPENAI_API_KEY is not set`

Set key in current shell:

```bash
export OPENAI_API_KEY="your_api_key_here"
```

### 3) `Rate limit reached` / HTTP 429

The script automatically retries with wait time. You can reduce request pressure by:

- increasing `--batch-size`
- setting `--sleep-seconds` (e.g., `--sleep-seconds 2`)

### 4) `Unsupported parameter: temperature`

Already fixed in current validator script.

### 5) `zsh: bad pattern`

Do not paste comment lines (starting with `#`) that include parentheses into zsh.

## Notes

- `fill_expectations_keywords.py` is deterministic and regex/rubric-based.
- `validate_expectations_with_llm.py` does not change `expectations.csv`; it writes a separate report.
