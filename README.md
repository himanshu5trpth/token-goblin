<p align="center"><img src="assets/logo.png" width="160" alt="Token Goblin mascot holding a gold token"></p>

# Token Goblin

[![Tests](https://img.shields.io/github/actions/workflow/status/himanshu5trpth/token-goblin/tests.yml?branch=main&label=tests&logo=github&style=flat)](https://github.com/himanshu5trpth/token-goblin/actions/workflows/tests.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white&style=flat)](https://github.com/himanshu5trpth/token-goblin/blob/main/pyproject.toml)
[![License MIT](https://img.shields.io/github/license/himanshu5trpth/token-goblin?color=97CA00&style=flat)](LICENSE)
[![GitHub stars](https://img.shields.io/github/stars/himanshu5trpth/token-goblin?style=flat&logo=github&color=E5B567)](https://github.com/himanshu5trpth/token-goblin/stargazers)
[![Good first issues](https://img.shields.io/github/issues/himanshu5trpth/token-goblin/good%20first%20issue?label=good%20first%20issues&color=7057ff&style=flat)](https://github.com/himanshu5trpth/token-goblin/issues?q=is%3Aissue%20is%3Aopen%20label%3A%22good%20first%20issue%22)

**Measure token savings with answer quality checks.**

Token Goblin is a Python library and terminal app for measuring LLM token savings. Compare shorter outputs or smaller document contexts with the same model, inspect input and output tokens, and evaluate both answers against your task requirements.

[Quick start](#quick-start) · [Use your API](#test-your-api) · [Bring your cases](#bring-your-own-cases) · [Verification](#verification-status)

![Token Goblin terminal showing token comparisons, quality checks and prompt changes](assets/terminal-preview.gif)

*Captured CLI output and real slash-command results, presented as a terminal replay. The offline demo uses synthetic token counts. See verification status for provider test coverage.*

## Why try it?

| Your question | What you can inspect |
| --- | --- |
| Will a shorter answer save tokens? | Input and output counts for both requests |
| How did the request change? | Prompt diff, expected facts, and both answers |
| Can I test my own workload? | JSON cases and a Python scoring callback |
| Can I compare GPT, Claude, or Hugging Face requests? | Separate provider adapters with the same report format |

Both optimization methods run locally and add zero optimizer API calls. The report keeps negative savings, failed requests, and quality regressions visible.

## Quick start

```bash
git clone https://github.com/himanshu5trpth/token-goblin.git token-goblin
cd token-goblin
pip install -e .
apicc
```

Requires Python 3.11 or newer. The first screen runs offline without an API key. Prefer Conda? Run `conda env create -f environment.yml`, then `conda activate apicc`.

For plain text or machine-readable output, run `apicc demo` or `apicc demo --json`. Type `/quality` to inspect answer checks and `/diff` to inspect the prompt changes.

The live test campaign has a persistent limit of 50 call reservations. Each paired comparison reserves two attempts, including failures.

## Slash commands

| Command | Action |
| --- | --- |
| `/demo` | Open the offline example |
| `/compare` | Preview the configured dataset, model and export path |
| `/compare run` | Run the previewed live comparison |
| `/tokens` | Inspect input and output token counts |
| `/quality` | Inspect expected answers and failed checks |
| `/diff` | Read the prompt changes |
| `/history` | Read saved summaries |
| `/budget` | Check the remaining live call allowance |
| `/help` | List commands |
| `/quit` | Close the app |

Use the mouse wheel or focus the report pane and press Page Up or Page Down to scroll. The app wraps text in narrow terminals. Live requests run in a worker thread so the command input remains responsive.

## Test your API

For Hugging Face, set `HF_TOKEN` or place one key in `HF-API.txt` in the working directory. You can supply a different path with `--key-file`. Credential files are excluded from Git. The model value may include a Hugging Face provider suffix so both requests use the same backend.

Start with one pair. A normal run writes prompts, answers and usage to `.goblin/report.json`. That file can contain the document you supplied. Local history stores summary counts and scores.

```bash
apicc benchmark --provider hf --model Qwen/Qwen2.5-7B-Instruct:featherless-ai --limit 1
apicc budget
```

To run the same dataset through the TUI, pass the flags before entering `/compare` and `/compare run`.

```bash
apicc --provider hf --model Qwen/Qwen2.5-7B-Instruct:featherless-ai --cases examples/cases.json --limit 2
```

Choose a model supported by your account and provider. Set `OPENAI_API_KEY` for GPT or `ANTHROPIC_API_KEY` for Claude, then pass `--provider openai` or `--provider anthropic` and the model identifier available to your account. The OpenAI adapter calls Chat Completions with temperature zero, which requires a model supporting that setting.

```bash
apicc benchmark --provider openai --model YOUR_MODEL --limit 2 --output .goblin/gpt.json
apicc benchmark --provider anthropic --model YOUR_MODEL --limit 2 --output .goblin/claude.json
```

Resume an interrupted run with the same dataset and settings. Completed case IDs retain their original results, including failures. A change to the dataset, model or settings requires a fresh report. A fresh report still uses the existing call ledger.

```bash
apicc benchmark --provider hf --model YOUR_MODEL --output .goblin/hf.json --resume
```

## What the goblin changes

**Compact output** adds a label-only instruction to a classification request. Both versions ask for the same label and retain the original instruction. The baseline allows the model to choose response length. Use this mode when the application needs a label. Explicit requirements in a user instruction take precedence and should stay in the reference checks.

**Context selection** ranks paragraphs by word overlap with the question. It keeps the selected paragraphs, their neighbors, and passages marked with terms such as “exception,” “unless,” or “override.” The original document remains available in `/diff` and the JSON report. A condition without those terms can still be removed. Review the answers and required facts for your workload.

Both methods run locally. They add zero optimizer API calls. The included examples test the techniques separately.

## Bring your own cases

Save a JSON array and pass `--cases path/to/cases.json`. Compact cases need a correct label. Context cases need required fact groups, with acceptable text alternatives inside each group.

```json
[
  {
    "id": "duplicate-charge",
    "mode": "compact",
    "question": "I was charged twice.",
    "labels": ["billing", "technical", "account"],
    "expected": "billing"
  },
  {
    "id": "refund-conditions",
    "mode": "context",
    "question": "What is the refund deadline? Are final sale items eligible?",
    "context": "Refunds\nRequests must arrive within 30 days.\n\nException\nFinal sale items are ineligible.",
    "required": [["30 days"], ["final sale"], ["ineligible", "not eligible"]],
    "forbidden": ["all items are eligible"],
    "keep": 1
  }
]
```

You can add `instruction` to either case type. Keep trusted requirements there and put source text in `context`. The context format uses blank lines to separate paragraphs.

The built-in quality checks extract labels or match required substrings. They can miss a wrong claim containing the required words. Each report names the scoring method. For application-specific checks, pass a callback through the Python interface.

```python
from token_goblin import Case, Provider, Store, compare, summarize
from token_goblin.providers import read_key

case = Case(
    id="billing-1", mode="compact", question="Charged twice.",
    labels=["billing", "technical"], expected="billing",
)
provider = Provider("hf", "YOUR_MODEL", Store(), read_key("hf"))
try:
    result = compare(case, provider)
    print(summarize([result]))
finally:
    provider.close()
```

A custom scorer has the signature `scorer(case, response) -> bool`. Call `compare(case, provider, scorer=my_scorer)`. The response includes text, completion status, usage and latency. Handle incomplete outputs in your scorer.

## Read the numbers

Token savings equal the sum of original input and output tokens minus the sum of optimized input and output tokens. The percentage uses the summed original counts as the denominator. The report keeps negative savings.

Only pairs with complete answers and known input and output usage enter aggregate savings. Quality losses remain visible even when a pair saves tokens. Excluded pairs and request errors appear in the summary. Missing usage appears as unknown. Native usage fields preserve cache and reasoning categories for inspection.

Tokens have different prices across models and between input and output. The terminal reports token savings. Consult provider billing for actual charges.

The JSON report records the dataset hash, version, model, generation settings, request order, per-case prompts and answers, token counts, latency and finish reason. Pair order alternates across cases. Temperature is zero and the output budget is identical for both versions. Truncated and refused responses fail built-in quality checks. The benchmark stops after a pair with an API error so a configuration failure consumes at most two attempts.

## Verification status

| Provider | Interface | Release verification |
| --- | --- | --- |
| Hugging Face | Chat Completions router | Offline adapter tests, live status recorded in `benchmarks/status.json` |
| OpenAI GPT | Chat Completions | Offline response and request fixtures |
| Anthropic Claude | Messages | Offline response and request fixtures, including cache counts |

The 20 bundled cases are hand-authored development examples. They cover ticket labels and policy conditions, including distant exceptions. Published measurements should name the dataset, model, sample size and quality checks. The illustrative demo counts establish the terminal layout. A live report establishes usage for the cases and configuration recorded in that report.

Live provider measurements are pending. The release includes offline adapter tests and the illustrative terminal demo. See `benchmarks/status.json` for the measurement status.

## Use it with an agent

The repository includes `skills/token-goblin/SKILL.md`, a root `SKILL.md` copy, `skill.skill`, and a portable `plugin.json`. The `.skill` file is a ZIP archive containing the skill folder. The plugin loads the skill from `skills/token-goblin/`. Install the Python package in the environment used by your agent before asking it to run comparisons.

## Contribute a case

Contribute a ticket classification example, a policy question, or a short usage tutorial. Include the expected answer and a short explanation so another contributor can run the example. Remove private documents and API keys before sharing. The launch review includes proposed beginner tasks and feature additions.

If Token Goblin helps you evaluate your API usage, consider starring the repository so other developers can find it.

## Development

```bash
pip install -e ".[dev]"
python -m pytest -q
python scripts/make_examples.py
python scripts/package_skill.py
python -m build
```

Offline tests use mocked HTTP transports. They check budget contention, failures, missing usage, cache accounting, scoring, resume behavior and slash commands. They spend zero inference calls.

Himanshu Tripathi maintains this project under the MIT license. Bug reports should include the provider, model, command, and a small example with private data removed.

## API references

- [Hugging Face Chat Completion](https://huggingface.co/docs/inference-providers/tasks/chat-completion)
- [OpenAI Chat Completions](https://platform.openai.com/docs/api-reference/chat/create)
- [Anthropic Messages](https://platform.claude.com/docs/en/api/messages)
