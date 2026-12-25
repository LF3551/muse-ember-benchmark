"""API behaviour of Muse Ember 1.1 on Google Cloud: errors, inputs, caching, and a ticket-triage batch.

  GOOGLE_CLOUD_PROJECT=my-project OPENAI_API_KEY=... python3 probes.py errors|cache|triage
"""
import base64, json, struct, sys, time, wave, io, zlib
from concurrent.futures import ThreadPoolExecutor
import bench
from bench import BASE, EMBER, LUNA, DEEPSEEK, call, post

URL = f"{BASE}/publishers/meta/v1/responses"

def attempt(label, url, body):
    t0 = time.time()
    try:
        d, secs, _ = post(url, body)
        text = "".join(c.get("text", "") for o in d.get("output", []) if o["type"] == "message" for c in o["content"])
        print(f"{label:32} OK   {secs:5.1f}s {text[:90]!r} {json.dumps(d.get('usage'))[:230]}")
    except RuntimeError as e:
        print(f"{label:32} FAIL {str(e)[:330]!r}")

def png():
    row = b"\0" + b"\xff\0\0" * 64
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return base64.b64encode(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 64, 64, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(row * 64)) + chunk(b"IEND", b"")).decode()

def wav():
    b = io.BytesIO(); w = wave.open(b, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(b"\0\0" * 16000); w.close()
    return base64.b64encode(b.getvalue()).decode()

def pdf():
    # one page that says "Invoice 4711 total 99.50 EUR"
    stream = b"BT /F1 24 Tf 40 700 Td (Invoice 4711 total 99.50 EUR) Tj ET"
    objs = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
            b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
            b"<</Length %d>>stream\n%s\nendstream" % (len(stream), stream), b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1): offs.append(len(out)); out += b"%d 0 obj%s endobj\n" % (i, o)
    x = len(out); out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in offs)
    return base64.b64encode(out + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % x).decode()

def errors():
    msg = lambda part, q: [{"role": "user", "content": [part, {"type": "input_text", "text": q}]}]
    base = {"model": EMBER, "max_output_tokens": 400, "stream": False}
    low = {"reasoning": {"effort": "minimal"}}
    jobs = [
        ("effort none", URL, {**base, "input": "Say ok", "reasoning": {"effort": "none"}}),
        ("effort omitted, cap 400", URL, {**base, "input": "Is 9973 prime? Answer yes or no."}),
        ("temperature 0", URL, {**base, **low, "input": "Say ok", "temperature": 0}),
        ("store true", URL, {**base, **low, "input": "Say ok", "store": True}),
        ("image", URL, {**base, **low, "input": msg({"type": "input_image", "image_url": "data:image/png;base64," + png()}, "What color? One word.")}),
        ("audio", URL, {**base, **low, "input": msg({"type": "input_audio", "input_audio": {"data": wav(), "format": "wav"}}, "What do you hear?")}),
        ("pdf", URL, {**base, **low, "input": msg({"type": "input_file", "filename": "a.pdf", "file_data": "data:application/pdf;base64," + pdf()}, "What is the total?")}),
        ("chat completions", f"{BASE}/endpoints/openapi/chat/completions", {"model": "meta/" + EMBER, "messages": [{"role": "user", "content": "ok"}]}),
        ("json schema", URL, {**base, **low, "input": "Order 7 costs 12.50 EUR.", "text": {"format": {"type": "json_schema", "name": "o", "strict": True, "schema": {"type": "object", "properties": {"order": {"type": "integer"}, "total": {"type": "number"}}, "required": ["order", "total"], "additionalProperties": False}}}}),
    ]
    with ThreadPoolExecutor(9) as p: list(p.map(lambda j: attempt(*j), jobs))

def cache():
    # ~20K-token stable prefix, short changing question
    prefix = "\n".join(f"Rule {i}: requests with code {i*7919%100003} go to queue {i*31%97}." for i in range(1200))
    for n, i in enumerate((5, 6, 7, 8, 5, 5, 5, 5), 1):
        attempt(f"cache call {n}", URL, {"model": EMBER, "reasoning": {"effort": "minimal"}, "max_output_tokens": 2000, "stream": False, "input": f"{prefix}\n\nWhich queue does rule {i} name? Number only."})

# (ticket, category, urgency, order id or null)
TICKETS = [
    ("Hi, I was charged twice for order A-1043 this morning. Please refund one of the payments.", "billing", "normal", "A-1043"),
    ("PRODUCTION IS DOWN. All API calls return 503 since 09:12, 40 stores cannot sell anything.", "technical", "urgent", None),
    ("Could you add dark mode to the dashboard some day? No rush.", "feature_request", "low", None),
    ("Wo bleibt mein Paket? Bestellung B-2207 sollte letzte Woche ankommen.", "shipping", "normal", "B-2207"),
    ("I forgot my password and the reset mail never arrives.", "account", "normal", None),
    ("The invoice for C-3310 shows the wrong VAT number, our accountant needs a corrected one.", "billing", "normal", "C-3310"),
    ("Someone logged in to my account from another country and changed my e-mail. Lock it right now!", "account", "urgent", None),
    ("It would be nice if exports supported Parquet. Just an idea.", "feature_request", "low", None),
    ("The parcel D-4418 arrived, but the box was crushed and the lamp is broken.", "shipping", "normal", "D-4418"),
    ("Your SDK throws a TypeError on Node 26 when I call client.upload(). Works on 24.", "technical", "normal", None),
]
TRIAGE = """Classify the support ticket. Reply with one JSON object and nothing else:
{{"category": "billing|technical|shipping|account|feature_request", "urgency": "low|normal|urgent", "order_id": string or null}}
urgent = outage or active account takeover. low = the customer says there is no hurry or it is only an idea. Everything else is normal.

Ticket: {}"""

def triage():
    setups = [(EMBER, e) for e in bench.EFFORTS] + [(LUNA, "none"), (LUNA, "low"), (LUNA, "max"), (DEEPSEEK, "default"), (DEEPSEEK, "high")]
    def one(j):
        (m, e), (t, *want) = j
        row, text = call(m, e, TRIAGE.format(t), 16000)
        try:
            d = json.loads(text.strip().removeprefix("```json").removesuffix("```")); got = [d["category"], d["urgency"], d["order_id"]]
        except Exception: got = text[:80]
        row.update(ok=got == want, got=got, want=want); return row
    with ThreadPoolExecutor(16) as p: rows = list(p.map(one, [(s, t) for t in TICKETS for s in setups]))
    with open("results/triage.jsonl", "w") as f: f.writelines(json.dumps(r) + "\n" for r in rows)
    for m, e in setups:
        rs = [r for r in rows if (r["model"], r["effort"]) == (m, e)]; n = len(rs)
        print(f"{m:40} {e:8} {sum(r['ok'] for r in rs)}/{n} in {sum(r['input_tokens'] for r in rs)/n:5.0f} out {sum(r['output_tokens'] for r in rs)/n:6.0f} {sum(r['seconds'] for r in rs)/n:5.1f}s ${sum(r['cost_usd'] for r in rs)/n*1e5:7.2f} per 100K tickets", [r["got"] for r in rs if not r["ok"]][:2])

{"errors": errors, "cache": cache, "triage": triage}[sys.argv[1]]()
