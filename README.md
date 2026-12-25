# muse-ember-benchmark

What Meta's Muse Ember 1.1 costs at each of its six reasoning effort levels, next to GPT-6 Luna and DeepSeek V4.1 Flash. Run on December 25, 2026.

It belongs to the article
[Muse Ember Explained](https://alekseialeinikov.com/en/blog/topics/ai/muse-ember-explained-benchmarks-pricing-vs-gpt-6-luna)
([auf Deutsch](https://alekseialeinikov.com/de/blog/topics/ai/muse-ember-erklaert-benchmarks-preise-vs-gpt-6-luna)).

Small samples on four tasks. This shows how tokens, time and cost behave; it is not a quality ranking.

## Effort ladder

Four tasks with machine-checked answers: an expression parser (35 tests), a TTL cache (22 checks), a digit-counting problem and a seating puzzle. Six runs per task and level (three for DeepSeek), output cap 64,000 tokens.

| Model | Effort | Solved | Output tokens (avg) | Seconds (median) | Cost per task | Per 1,000 solved |
|---|---|---|---|---|---|---|
| Muse Ember 1.1 | minimal | 20/24 | 6,701 | 3 | $0.00236 | $2.83 |
| Muse Ember 1.1 | low | 20/24 | 8,411 | 7 | $0.00295 | $3.55 |
| Muse Ember 1.1 | medium | 22/24 | 12,261 | 13 | $0.00430 | $4.69 |
| Muse Ember 1.1 | high | 22/24 | 15,264 | 20 | $0.00535 | $5.84 |
| Muse Ember 1.1 | xhigh | 20/24 | 21,917 | 43 | $0.00768 | $9.22 |
| Muse Ember 1.1 | max (default) | 23/24 | 26,887 | 53 | $0.00942 | $9.83 |
| GPT-6 Luna | low | 14/24 | 1,079 | 6 | $0.00055 | $0.95 |
| GPT-6 Luna | medium | 16/24 | 2,488 | 11 | $0.00126 | $1.89 |
| GPT-6 Luna | high | 16/24 | 5,295 | 15 | $0.00266 | $3.99 |
| GPT-6 Luna | xhigh | 22/24 | 10,350 | 27 | $0.00519 | $5.66 |
| GPT-6 Luna | max | 21/24 | 26,938 | 152 | $0.01348 | $15.41 |
| DeepSeek V4.1 Flash | default | 6/12 | 1,628 | 9 | $0.00200 | $4.00 |
| DeepSeek V4.1 Flash | high | 8/12 | 17,506 | 57 | $0.02106 | $31.59 |

Six Ember calls and two Luna calls ran into the output cap and returned no answer.

## Run it

You need a Google Cloud project with Muse Ember 1.1 and DeepSeek V4.1 Flash enabled, `gcloud auth login`, and an OpenAI key for GPT-6 Luna. Python 3 standard library only. Code written by the models runs in the macOS sandbox without network or file writes, so the ladder needs macOS.

```bash
export GOOGLE_CLOUD_PROJECT=your-project OPENAI_API_KEY=your-key
python3 bench.py --repeats 3 --workers 14 --only ember:minimal,ember:high,ember:max --out ember.jsonl
python3 report.py ember
python3 probes.py errors   # which requests Google Cloud accepts
python3 probes.py cache    # does the prompt cache hit
python3 probes.py triage   # ten support tickets
```
