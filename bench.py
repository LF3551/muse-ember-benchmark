"""Reasoning-effort ladder for Muse Ember 1.1, GPT-6 Luna and DeepSeek V4.1 Flash on four checkable tasks.

  GOOGLE_CLOUD_PROJECT=my-project python3 bench.py --repeats 3
"""
import argparse, json, os, re, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import tasks

HERE = Path(__file__).parent
PROJECT = os.environ["GOOGLE_CLOUD_PROJECT"]
BASE = f"https://aiplatform.googleapis.com/v1/projects/{PROJECT}/locations/global"
EMBER, DEEPSEEK = "muse-ember-1.1", "deepseek-ai/deepseek-v4.1-flash-maas"
LUNA = "gpt-6-luna"  # needs OPENAI_API_KEY
EFFORTS = ["minimal", "low", "medium", "high", "xhigh", "max"]
LUNA_PRICE = (0.10, 0.50)  # USD per 1M tokens
EMBER_PRICE = (0.07, 0.35)  # USD per 1M tokens, Meta list price
DEEPSEEK_PRICE = (0.30, 1.20)  # Google Cloud partner model list price
SANDBOX = ["sandbox-exec", "-p", "(version 1)(allow default)(deny network*)(deny file-write*)"]
TOKEN = subprocess.run(["gcloud", "auth", "print-access-token"], capture_output=True, text=True, check=True).stdout.strip()
ANSWERS = {k: t["answer"]() for k, t in tasks.TASKS.items() if t["kind"] == "number"}
lock = threading.Lock()


def post(url, body):
    """Returns (json, seconds of the successful attempt, retries)."""
    for attempt in range(6):
        req = urllib.request.Request(url, json.dumps(body).encode(), {
            "Authorization": f"Bearer {os.environ['OPENAI_API_KEY'] if 'openai.com' in url else TOKEN}", "Content-Type": "application/json"})
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=1200) as r:
                return json.load(r), time.time() - t0, attempt
        except urllib.error.HTTPError as e:
            msg = e.read().decode()[:300]
            if e.code not in (429, 500, 503) or attempt == 5:
                raise RuntimeError(f"{e.code} {msg}")
            time.sleep(10 * (attempt + 1))


def call(model, effort, prompt, cap):
    if model in (EMBER, LUNA):
        url = "https://api.openai.com/v1/responses" if model == LUNA else f"{BASE}/publishers/meta/v1/responses"
        price = LUNA_PRICE if model == LUNA else EMBER_PRICE
        d, secs, tries = post(url, {
            "model": model, "reasoning": {"effort": effort}, "input": prompt, "max_output_tokens": cap, "stream": False})
        text = "".join(c.get("text", "") for o in d["output"] if o["type"] == "message" for c in o["content"])
        u = d["usage"]
        n_in, n_out = u["input_tokens"], u["output_tokens"]
        think, status = u["output_tokens_details"]["reasoning_tokens"], d["status"]
        cost = (n_in * price[0] + n_out * price[1]) / 1e6
    else:
        body = {"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": cap}
        if effort != "default":
            body["reasoning_effort"] = effort
        d, secs, tries = post(f"{BASE}/endpoints/openapi/chat/completions", body)
        c, u = d["choices"][0], d["usage"]
        text, status = c["message"].get("content") or "", c["finish_reason"]
        n_in, n_out = u["prompt_tokens"], u["completion_tokens"]
        think = (u.get("completion_tokens_details") or {}).get("reasoning_tokens")
        if think is None and c["message"].get("reasoning_content"):
            think = "included"
        cost = (n_in * DEEPSEEK_PRICE[0] + n_out * DEEPSEEK_PRICE[1]) / 1e6
    return {"model": model, "effort": effort, "status": status, "input_tokens": n_in, "output_tokens": n_out,
            "reasoning_tokens": think, "seconds": round(secs, 1), "retries": tries, "cost_usd": cost}, text


def score(name, task, text):
    if task["kind"] == "number":
        m = re.findall(r"ANSWER:\W*([\d,]+)", text)
        got = int(m[-1].replace(",", "")) if m else None
        return got == ANSWERS[name], str(got)
    m = re.search(r"```(?:python)?\n(.*?)```", text, re.S)
    if not m:
        return False, "no code block"
    with tempfile.TemporaryDirectory() as d:
        mod, runner = Path(d) / "solution.py", Path(d) / "check.py"
        mod.write_text(m.group(1))
        runner.write_text(tasks.EXPR_TEST if name == "expr" else tasks.LRU_TEST)
        args = [json.dumps(tasks.EXPR_TESTS), json.dumps(tasks.EXPR_ERRORS)] if name == "expr" else []
        try:
            p = subprocess.run([*SANDBOX, sys.executable, "-I", "-B", str(runner), str(mod), *args],
                               capture_output=True, text=True, timeout=20, cwd=d)
        except subprocess.TimeoutExpired:
            return False, "timeout"
    last = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else "crash: " + p.stderr[-150:]
    a, _, b = last.partition("/")
    return a == b and a.isdigit(), last


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--cap", type=int, default=64000)
    ap.add_argument("--only", default="", help="model:effort,model:effort (ember, deepseek or luna)")
    ap.add_argument("--out", default="ladder.jsonl")
    a = ap.parse_args()
    setups = [(EMBER, e) for e in EFFORTS] + [(DEEPSEEK, "default"), (DEEPSEEK, "high")]
    if a.only:
        names = {"ember": EMBER, "deepseek": DEEPSEEK, "luna": LUNA}
        setups = [(names[x.split(":")[0]], x.split(":")[1]) for x in a.only.split(",")]
    (HERE / "results").mkdir(exist_ok=True)
    out = HERE / "results" / a.out
    # repeats on the outside, so every setup is spread over the whole run
    jobs = [(m, e, t, r) for r in range(a.repeats) for t in tasks.TASKS for m, e in setups]

    def one(job):
        model, effort, name, rep = job
        try:
            row, text = call(model, effort, tasks.TASKS[name]["prompt"], a.cap)
            row["ok"], row["detail"] = score(name, tasks.TASKS[name], text)
        except Exception as e:
            row = {"model": model, "effort": effort, "error": str(e)[:300]}
        row.update(task=name, rep=rep)
        with lock, out.open("a") as f:
            f.write(json.dumps(row) + "\n")
        print(json.dumps(row), flush=True)

    with ThreadPoolExecutor(a.workers) as pool:
        list(pool.map(one, jobs))


if __name__ == "__main__":
    main()
