"""Tasks with machine-checkable answers. No model sees the checks."""
import itertools

EXPR_PROMPT = """Write a Python 3 module that defines one function: eval_expr(s: str) -> int.

It evaluates an integer arithmetic expression given as a string.
Rules:
- Tokens: non-negative integer literals, + - * / % ^ and parentheses, optional spaces.
- ^ is exponentiation, right-associative, and binds tighter than unary minus on its left
  (so -2^2 == -4) but its exponent may itself be a unary minus expression.
- Unary minus and unary plus are allowed and may be stacked (--3 == 3).
- * / % share one precedence level, left-associative. / is floor division, % is Python modulo.
- + and - are the lowest level, left-associative.
- Division or modulo by zero raises ZeroDivisionError.
- A negative exponent raises ValueError.
- Any malformed input (empty string, unbalanced parentheses, two literals in a row,
  trailing operator, unknown character) raises SyntaxError.
- Do not use eval, exec, ast or compile.

Reply with only the module source in one ```python fenced block."""

EXPR_TESTS = [
    ("1+2*3", 7), ("(1+2)*3", 9), ("2^3^2", 512), ("-2^2", -4), ("(-2)^2", 4),
    ("--3", 3), ("-+-3", 3), ("7/2", 3), ("-7/2", -4), ("7%3", 1), ("-7%3", 2),
    ("2*3%4", 2), ("10-4-3", 3), ("100/10/5", 2), ("2^0", 1), ("  12 +  30 ", 42),
    ("2*(3+(4-1))^2", 72), ("1-(-1)", 2), ("3*-2", -6), ("2^-0", 1), ("0^0", 1),
    ("((((5))))", 5), ("8-2^2*2", 0), ("-(3+4)*2", -14), ("18%5*2", 6),
]
EXPR_ERRORS = [
    ("1/0", "ZeroDivisionError"), ("5%(2-2)", "ZeroDivisionError"), ("2^-1", "ValueError"),
    ("", "SyntaxError"), ("(1+2", "SyntaxError"), ("1+2)", "SyntaxError"), ("1 2", "SyntaxError"),
    ("3+", "SyntaxError"), ("2*a", "SyntaxError"), ("()", "SyntaxError"),
]

LRU_PROMPT = """Write a Python 3 module that defines class TTLCache.

TTLCache(capacity: int, ttl: float, clock) where clock is a zero-argument callable
returning the current time as a float.
- get(key) returns the value, or None if the key is missing or expired. A successful get
  marks the key as most recently used. It does not refresh the expiry time.
- put(key, value) inserts or overwrites the key, sets its expiry to clock() + ttl and marks
  it most recently used. If the cache then holds more than capacity live entries, evict:
  first drop every expired entry, and if it is still over capacity, drop the least
  recently used entry.
- An entry is expired when clock() >= its expiry time.
- __len__ returns the number of entries that are not expired right now.
- capacity < 1 raises ValueError in the constructor.
- get and put must be O(1) on average, apart from dropping expired entries.

Reply with only the module source in one ```python fenced block."""

LRU_TEST = r'''
import sys, importlib.util
spec = importlib.util.spec_from_file_location("m", sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
t = [0.0]; clock = lambda: t[0]
ok = 0; total = 0
def check(c):
    global ok, total
    total += 1; ok += bool(c)
def safe(f):
    try: return f()
    except Exception as e: return ("EXC", type(e).__name__)
c = m.TTLCache(2, 10, clock)
c.put("a", 1); c.put("b", 2)
check(safe(lambda: c.get("a")) == 1)
c.put("c", 3)
check(safe(lambda: c.get("b")) is None)
check(safe(lambda: c.get("a")) == 1)
check(safe(lambda: len(c)) == 2)
t[0] = 9.999
check(safe(lambda: c.get("c")) == 3)
t[0] = 10.0
check(safe(lambda: c.get("a")) is None)
check(safe(lambda: c.get("c")) is None)
check(safe(lambda: len(c)) == 0)
c.put("d", 4); t[0] = 15.0; c.put("e", 5)
check(safe(lambda: c.get("d")) == 4)
t[0] = 20.0
check(safe(lambda: c.get("d")) is None)
check(safe(lambda: c.get("e")) == 5)
check(safe(lambda: len(c)) == 1)
c.put("f", 6); c.put("g", 7)
check(safe(lambda: c.get("e")) is None)
check(safe(lambda: (c.get("f"), c.get("g"))) == (6, 7))
c.put("f", 60)
check(safe(lambda: c.get("f")) == 60)
c.put("h", 8)
check(safe(lambda: c.get("g")) is None)
check(safe(lambda: c.get("f")) == 60)
# expired entries are dropped before a live LRU entry
t[0] = 100.0; c2 = m.TTLCache(2, 10, clock)
c2.put("x", 1); t[0] = 105.0; c2.put("y", 2); t[0] = 110.0; c2.put("z", 3)
check(safe(lambda: c2.get("y")) == 2)
check(safe(lambda: c2.get("z")) == 3)
check(safe(lambda: c2.get("x")) is None)
check(safe(lambda: m.TTLCache(0, 1, clock)) == ("EXC", "ValueError"))
c3 = m.TTLCache(1, 5, clock); c3.put(None, 0)
check(safe(lambda: c3.get(None)) == 0)
print(f"{ok}/{total}")
'''

EXPR_TEST = r'''
import sys, importlib.util, json
spec = importlib.util.spec_from_file_location("m", sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
tests = json.loads(sys.argv[2]); errors = json.loads(sys.argv[3]); ok = 0
for s, want in tests:
    try: ok += m.eval_expr(s) == want
    except BaseException: pass
for s, want in errors:
    try: m.eval_expr(s)
    except BaseException as e: ok += type(e).__name__ == want
print(f"{ok}/{len(tests) + len(errors)}")
'''


def _count_puzzle():
    # 7-digit numbers (no leading zero) with digit sum 31 that are divisible by 13
    n = 0
    for v in range(1_000_000, 10_000_000):
        if v % 13 == 0 and sum(map(int, str(v))) == 31:
            n += 1
    return n


def _seating():
    # 7 people A..G in a row. A not next to B. C somewhere left of D. E in an end seat
    # or the middle seat. F and G exactly two seats apart.
    n = 0
    for p in itertools.permutations("ABCDEFG"):
        pos = {x: i for i, x in enumerate(p)}
        if abs(pos["A"] - pos["B"]) == 1: continue
        if pos["C"] > pos["D"]: continue
        if pos["E"] not in (0, 3, 6): continue
        if abs(pos["F"] - pos["G"]) != 2: continue
        n += 1
    return n


COUNT_PROMPT = ("How many 7-digit positive integers (no leading zero) have a digit sum of exactly 31 "
                "and are divisible by 13? You have no tools. Work it out and end your reply with a "
                "line of the form ANSWER: <integer>.")
SEAT_PROMPT = ("Seven people A, B, C, D, E, F, G sit in a row of seven seats. A is not next to B. "
               "C sits somewhere to the left of D. E sits in an end seat or the middle seat. "
               "F and G are exactly two seats apart (one seat between them). How many seatings "
               "are possible? End your reply with a line of the form ANSWER: <integer>.")

TASKS = {
    "expr": {"kind": "code", "prompt": EXPR_PROMPT},
    "ttl": {"kind": "code", "prompt": LRU_PROMPT},
    "count": {"kind": "number", "prompt": COUNT_PROMPT, "answer": _count_puzzle},
    "seat": {"kind": "number", "prompt": SEAT_PROMPT, "answer": _seating},
}
