"""Summary table from results/*.jsonl: python3 report.py ember luna deepseek"""
import json, sys
from collections import defaultdict
from statistics import mean, median
g = defaultdict(list); t = defaultdict(list); errs = []
for n in sys.argv[1:]:
    for l in open(f"results/{n}.jsonl"):
        r = json.loads(l)
        if "error" in r: errs.append(r); continue
        g[r["model"], r["effort"]].append(r); t[r["model"], r["effort"], r["task"]].append(r)
print("| Model | Effort | Correct | Output tokens avg | Reasoning | Sec avg | Sec median | Cost/task |\n|---|---|---|---|---|---|---|---|")
for (m, e), rs in g.items():
    th = [r["reasoning_tokens"] for r in rs if isinstance(r["reasoning_tokens"], int)]
    print(f"| {m} | {e} | {sum(r['ok'] for r in rs)}/{len(rs)} | {mean(r['output_tokens'] for r in rs):,.0f} | {f'{mean(th):,.0f}' if th else '-'} | {mean(r['seconds'] for r in rs):.0f} | {median(r['seconds'] for r in rs):.0f} | ${mean(r['cost_usd'] for r in rs):.5f} |")
print("\nper task: correct, avg tokens, avg sec")
for (m, e, k), rs in t.items():
    print(f"{m:40} {e:8} {k:6} {sum(r['ok'] for r in rs)}/{len(rs)} {mean(r['output_tokens'] for r in rs):8,.0f} {mean(r['seconds'] for r in rs):6.0f}s", [r["detail"] for r in rs], sorted({r["status"] for r in rs}))
print("errors", len(errs), {x["error"][:150] for x in errs}, "| retried", sum(r["retries"] > 0 for rs in g.values() for r in rs), "| total $%.3f" % sum(r["cost_usd"] for rs in g.values() for r in rs))
