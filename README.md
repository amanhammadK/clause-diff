# clause-diff

Clause-level Markdown and plain-text comparator for contracts, Terms of Service, SLAs, and compliance policies.

`clause-diff` splits agreements into numbered sections or clauses, aligns matching clauses across renumbering and reordering using heading and TF-IDF token similarity with optimal bipartite assignment, and flags high-impact semantic edits:

- **Modal verb shifts:** detects obligation weakening (`shall` -> `may`, `must` -> `should`, `shall` -> `shall use commercially reasonable efforts to`), strengthening (`may` -> `shall`), and polarity flips (`shall` -> `shall not`).
- **Numeric, currency, duration, and percentage edits:** tracks liability caps (`$10,000` -> `$1,000`, `$2M` -> `$500k`), SLA targets (`99.95%` -> `99.5%`), and notice/cure deadlines (`30 days` -> `90 days`, `thirty (30) days` -> `ninety (90) days`).
- **Negation insertions and removals:** catches polarity reversals (`is liable` -> `is not liable`, `without prior written consent` -> `with prior written consent`).
- **Liability and policy keyword changes:** tracks additions and removals across auto-renewal, indemnification, termination for convenience, consequential damages, arbitration/class-action waivers, unilateral modification rights, and SLA/data-breach terms.
- **Zero runtime dependencies:** pure Python 3.10+ standard library. Exports Markdown redline reports, JSON, and compact plain-text summaries, with CI gate exit codes via `--fail-on`.

## Architecture

```
  baseline.md / revised.md
             |
             v
  +-----------------------+
  |  parser.py            |  Markdown headings, Section/Article headers,
  |  Clause Splitter      |  numbered inline clauses, ALL-CAPS headings
  +-----------------------+
             |
             v
  +-----------------------+
  |  aligner.py           |  Exact pass + TF-IDF cosine / Jaccard / heading
  |  Clause Aligner       |  similarity + Kuhn-Munkres bipartite matching
  |                       |  + LIS reordering & renumbering detection
  +-----------------------+
             |
             v
  +-----------------------+
  |  analyzer.py          |  Token-level diff hunks -> modal shifts,
  |  Semantic Analyzer    |  numeric/cap edits, negations, risk keywords
  +-----------------------+
             |
             v
  +-----------------------+
  |  reporter.py          |  GFM Markdown redline | JSON | Plain-text CLI
  +-----------------------+
```

## Installation

Install directly from GitHub (Python 3.10+ required, no third-party dependencies):

```bash
pip install git+https://github.com/amanhammadK/clause-diff.git
```

Or install in editable mode for local development:

```bash
git clone https://github.com/amanhammadK/clause-diff.git
cd clause-diff
pip install -e ".[dev]"
```

## Quick Start

### Compare two contract or policy versions

Generate a Markdown redline report:

```bash
clause-diff compare policy_v1.md policy_v2.md --format markdown -o redline.md
```

Print a compact terminal summary and fail CI (exit code `2`) if any high-severity change is detected:

```bash
clause-diff compare msa_v1.md msa_v2.md --format text --fail-on high
```

Sample terminal output:

```text
Clause Diff: msa_v1.md -> msa_v2.md
------------------------------------------------------------------------
Clauses: 3 -> 3 (modified: 2, added: 0, removed: 0, unchanged: 1)
Structure: renumbered=3, reordered=1 | Findings: high=5, medium=0, low=0

[UNCHANGED] [RENUMBERED] [REORDERED] 3 -> 1 Confidentiality (sim=1.00)
  - [INFO] Text unchanged; clause numbering or order changed.

[MODIFIED] [RENUMBERED] [HIGH] 1 -> 2 Payment Terms (sim=0.79)
  - [HIGH] modal_shift: Obligation weakened: 'shall' (mandatory) -> 'may' (permissive)
  - [HIGH] numeric_change: Duration increased: 30 days -> 60 days

[MODIFIED] [RENUMBERED] [HIGH] 2 -> 3 Liability Cap (sim=0.77)
  - [HIGH] numeric_change: Currency decreased: $50,000 -> $5,000
  - [HIGH] liability_keyword: Risk keyword added (liability_cap): 'consequential damages' (0 -> 1)
```

Export structured JSON (including optional token-level diff operations):

```bash
clause-diff compare msa_v1.md msa_v2.md --format json --include-word-diff
```

Inspect how a single agreement is split into clauses:

```bash
clause-diff parse msa_v1.md --format text
```

Inspect all built-in detection rules:

```bash
clause-diff rules --format json
```

## CLI Reference

| Command | Arguments / Flags | Description |
| --- | --- | --- |
| `clause-diff compare` | `<old_file> <new_file>` | Compare baseline and revised documents at the clause level |
| | `-f, --format {markdown,json,text}` | Output format (default: `markdown`) |
| | `-o, --output <path>` | Write report to a file instead of stdout |
| | `--threshold <float>` | Alignment similarity cutoff in `[0.0, 1.0]` (default: `0.30`) |
| | `--min-severity {low,medium,high}` | Filter findings below the given severity |
| | `--show-unchanged` | Include unchanged clauses in Markdown and text reports |
| | `--include-word-diff` | Include token-level `word_diff` entries in JSON output |
| | `--fail-on {none,low,medium,high}` | Exit with status `2` when findings meet or exceed severity |
| `clause-diff parse` | `<file> [-f {text,json}]` | Parse one file into structured clauses |
| `clause-diff rules` | `[-f {text,json}]` | Display built-in modal, negation, numeric, and keyword rules |

Exit codes:
- `0`: completed cleanly (and below `--fail-on` threshold if set).
- `1`: invalid arguments or file read/write error.
- `2`: `--fail-on` severity threshold triggered.

## Python API

```python
from clause_diff import compare_texts, format_markdown

report = compare_texts(
    "## 1. Liability\nProvider shall pay up to $10,000 within 30 days.\n",
    "## 1. Liability\nProvider may pay up to $1,000 within 90 days.\n",
)

print(report.summary())
print(format_markdown(report))
```

## Development

```bash
ruff format --check src tests
ruff check src tests
pytest -q
```

## License

MIT License. See [LICENSE](LICENSE).
