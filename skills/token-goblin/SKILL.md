---
name: token-goblin
description: Compare original and optimized LLM requests, measure provider token usage, and inspect answer quality with Token Goblin. Use when a developer wants to evaluate prompt compression or compact output using Hugging Face, GPT, or Claude.
---

# Evaluate token savings

Run in a checkout with the token-goblin Python package installed. Prefer the apicc Conda environment when available.

1. Run `apicc demo` to inspect the illustrative example and `apicc budget` to check the persistent allowance.
2. Establish the required answer. Create a JSON array of cases with unique id, mode and question. For compact mode add labels and expected. For context mode add context and required, a list of lists of acceptable fact strings. Keep explicit user requirements in instruction. Separate document paragraphs with blank lines.
3. Keep the same provider, model and output budget for both variants. Read API credentials from HF_TOKEN, OPENAI_API_KEY, ANTHROPIC_API_KEY, or the --key-file flag. Keep key contents out of messages, logs and committed files.
4. Run one pair first with `apicc benchmark --provider hf --model MODEL --cases cases.json --limit 1 --output .goblin/trial.json`. Each pair reserves two calls. The ledger limits the campaign to 50 attempts, including failures. Use the existing ledger across retries and invocations.
5. Inspect both answers, scorer method, token usage and finish reasons. The built-in fact checks match substrings and need human review. A reduction in tokens can accompany a wrong answer. Record those regressions.
6. Continue with a fresh report for the full dataset or resume the same report and configuration with --resume. A report contains raw prompts and answers. Store private material appropriately and review exports before publishing.
7. Report input and output token totals, sample size, excluded pairs, errors, correctness before and after, and regressions. Label synthetic demo counts and fixture-tested providers. Attribute live results to the exact model and dataset hash.

Launch `apicc` for the TUI. Its commands include /compare, /compare run, /tokens, /quality, /diff, /history, /budget, /help and /quit. Flags at launch choose the provider, model, dataset and report path. Use --provider openai or --provider anthropic with a supported model and the corresponding key for those APIs.
