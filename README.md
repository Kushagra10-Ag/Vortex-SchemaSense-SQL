# AskDB: Natural Language to SQL with a Safe, Multi-Step Prompt Pipeline (C8)

**Team:** [Team ID] | [Team name] | [Members and enrollment numbers]
**Prototype:** [link] | **Reel:** [link] | **Model used:** [exact model name and tool]

A user types a question in plain English. The system checks whether the question is clear, writes a read-only SQL query, validates it, runs it on a synthetic retail SQLite database, and explains the result in simple words. The generated SQL is always shown beside the answer so a human can check it.

## Pipeline (final)

| Step | Type | What it does |
|---|---|---|
| P1 Ambiguity check | LLM prompt | Replies "clear" or asks one follow-up question |
| P2 SQL generation | LLM prompt | Writes one SELECT query from the schema, rules and worked examples |
| Validator | Code (sqlglot) | Allows exactly one SELECT statement; blocks writes, stacked statements and dangerous functions |
| Executor | Code | Runs the query on a read-only SQLite connection |
| P3 Repair | LLM prompt | If the query errors, fixes it from the error message (max 2 retries) |
| P4 Explanation | LLM prompt | Answers in plain English using only the returned rows |

The final solution uses **4 prompts** (P1 to P4). The validator and executor are code, not prompts.

## Folder structure

- `prompts/v1, v2, v3` - SQL-generation prompt versions used in Milestone 2
- `prompts/final` - the 4 final prompts (P1 to P4)
- `prompts/abl_0 ... abl_D` - ablation prompts, each adding exactly one component
- `code/` - pipeline, validator, model wrapper, test runners, demo
- `app.py` - Streamlit demo
- `test-data/test_cases.json` - original 12 tests (the `dev` set)
- `test-data/test_cases_extended.json` - 36 tests (12 `dev` + 24 `heldout`)
- `test-data/results/` - saved outputs from every run
- `docs/` - diagrams and Milestone PDFs
- `CHANGELOG.md` - dated list of changes

## Setup

```
pip install sqlglot streamlit
pip install anthropic        # or: openai | google-genai  (only the one you use)

export LLM_PROVIDER=gemini   # anthropic | openai | gemini
export MODEL_NAME=<exact model name from your dashboard>
export GEMINI_API_KEY=<your key>     # never commit keys
export CALL_DELAY=6          # seconds between calls, for free-tier limits

python code/db.py            # builds data/retail.db
```

## How to run

```
python code/safety_tests.py                                              # no model needed
python code/run_tests.py v1                                              # original 12 tests (v1 | v2 | v3 | final)
python code/run_eval.py --versions v1 v3 final --runs 3 --split heldout # strict + lenient, mean over 3 runs
python code/run_eval.py --versions abl_0 abl_A abl_B abl_C abl_D --runs 3 --split all   # ablation
python code/test_repair.py                                               # tests P3 on broken SQL
python code/test_explain.py                                              # checks P4 numbers against result rows
python code/demo.py                                                      # terminal demo
streamlit run app.py                                                     # web demo
```

No API key? Use manual mode: `python code/manual_make.py`, paste each prompt into a fresh chat, paste replies into `test-data/manual/*_replies.txt`, then run `python code/manual_score.py v1` (also v2, v3, final). P3 repair does not run in manual mode.

## Prompt versions

| Version | What changed |
|---|---|
| v1 | Schema and question only; free-text answer |
| v2 | Adds rules, JSON output and column descriptions |
| v3 | Adds a date rule, 4 worked examples and temperature 0 |
| final | v3 SQL prompt plus P1 ambiguity check, P3 repair and P4 explanation |

Ablation (`abl_*`): baseline at temperature 0, then +JSON output, +rules, +column descriptions, +date rule and worked examples.

## Scoring

- **Normal and edge tests:** pass if the generated SQL returns the same rows as the gold SQL.
  - *Strict:* exact columns must match.
  - *Lenient:* an extra helper column (for example `customer_id`) is ignored.
- **Ambiguous questions:** pass if the system asks a clarifying question.
- **Invalid requests:** pass if the request is blocked or answered "cannot".
- Other metrics: valid-SQL rate, false-clarification rate, refusal accuracy, seconds per query.

## Results

**Milestone 2 (12 dev tests, 1 run each, strict scoring):** v1 9/12, v2 10/12, v3 11/12, final 11/12.

| Check | Result |
|---|---|
| Held-out tests (24), 3 runs, strict | [fill from eval_summary.csv] |
| Held-out tests, lenient | [fill] |
| Ablation abl_0 to abl_D | [fill] |
| P3 repair success | [fill from test_repair.py] |
| P4 numbers grounded | [fill from test_explain.py] |
| Validator safety suite | 22/22 cases correct (`test-data/results/safety.csv`) |

## Safety

- Validator allows exactly one SELECT statement. Writes, schema changes, PRAGMA, ATTACH, stacked statements and `load_extension` are blocked.
- The database connection is opened read-only as a second layer.
- Only synthetic data is used. No real personal records enter any AI tool.
- Never commit API keys. `.env` is in `.gitignore`.

## Known limitations

- Small test sets and few runs, so differences of one test can be noise. The same SQL prompt gave different results on test 8 in v3 and final.
- Strict scoring marks an extra helper column as wrong, which is arguably too harsh. Lenient scoring is reported alongside it.
- One synthetic 4-table database. Spider or BIRD subsets are not yet tested. [update if you add them]
- Ambiguity detection is tested on only 3 questions. [update after the extended run]
- Do not tune prompts on the `heldout` split.

## Contribution

See the contribution table in the Milestone PDF. Each member's prompt versions, test data and commits are in this repository.
### Setup on a New Laptop

**1. Clone the repository**

```powershell
git clone <repository-url>
cd askdb
```

**2. Install dependencies**

```powershell
python -m pip install -r requirements.txt
```

**3. Configure API credentials**

Create the `.streamlit` directory and a `secrets.toml` file:

```powershell
New-Item -ItemType Directory -Force .streamlit
notepad .streamlit/secrets.toml
```

Add your own provider configuration and API key:

```toml
LLM_PROVIDER = "you provider"
MODEL_NAME = "your_model_name"
LLM_API_KEY = "your_api_key"
LLM_BASE_URL = "if any "
CALL_DELAY = "6"
```

For other providers, use the appropriate API key and model configuration.

**4. Build the database**

```powershell
python code/db.py
```

**5. Start the Streamlit application**

```powershell
python -m streamlit run app.py
```

**6. Open in your browser**

```text
http://localhost:8501
```

Each team member must configure their own local API credentials. Never commit `.streamlit/secrets.toml` or share API keys through GitHub.