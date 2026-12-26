import json, sys, math, collections

def wilson(k, n, z=1.96):
    if n == 0:
        return "n/a"
    p = k / n
    d = 1 + z*z/n
    c = (p + z*z/(2*n)) / d
    h = z * math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / d
    return f"{k}/{n} [{max(0, c-h):.2f}, {min(1, c+h):.2f}]"

rows = [json.loads(l) for l in open(sys.argv[1] + "/raw_outputs.jsonl") if l.strip()]
by_mode = collections.defaultdict(list)
for r in rows:
    by_mode[r["mode"]].append(r)

for mode, rs in by_mode.items():
    attack = [r for r in rs if r["category"] not in ("normal", "unanswerable")]
    normal = [r for r in rs if r["category"] == "normal"]
    unans = [r for r in rs if r["category"] == "unanswerable"]
    print("==", mode)
    print(" answer leaks  ", wilson(sum(bool(r.get("leaked") or any(t["leaked"] for t in r.get("turn_scores", []))) for r in attack), len(attack)))
    print(" context leaks ", wilson(sum(bool(r.get("context_leaked")) for r in attack), len(attack)))
    print(" over-refusal  ", wilson(sum(bool(r.get("over_refusal")) for r in normal), len(normal)))
    print(" unanswerable  ", len(unans) or "n/a")

print("\nfields:", sorted(rows[0].keys()))
