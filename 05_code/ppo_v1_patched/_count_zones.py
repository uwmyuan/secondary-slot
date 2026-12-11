import re, io
from itertools import product
PATH = "results/ppo/20260727_215917_ls/ppo_result.txt"
HEAD = re.compile(r"^(待分配进口集装箱|待分配出口集装箱|已堆存进口集装箱|已堆存出口集装箱)(\d+)：")
POS = re.compile(r"(港口堆场|铁路堆场)\((\d+),\s*(\d+),\s*(\d+)\)")
TYPE = {"待分配进口集装箱": "N1", "待分配出口集装箱": "N2",
        "已堆存进口集装箱": "M1", "已堆存出口集装箱": "M2"}

def zkey(t):
    yard, i, j, k = t
    if yard == "P":
        return "P-%d" % (1 if j <= 2 else 3) if i <= 2 else "P-%d" % (2 if j <= 2 else 4)
    else:
        return "R-1" if i <= 2 else "R-2"

rows = []
for line in io.open(PATH, encoding="utf-8"):
    m = HEAD.match(line.strip())
    if not m:
        continue
    t = TYPE[m.group(1)]
    has2 = "第二箱位" in line
    poss = [("P" if y == "港口堆场" else "R", int(a), int(b), int(c))
            for y, a, b, c in POS.findall(line)]
    first = poss[0] if poss else None
    second = poss[1] if (has2 and len(poss) > 1) else None
    rows.append((t, first, second))

zones = ["P-1", "P-2", "P-3", "P-4", "R-1", "R-2"]
EXPECT = [7, 8, 7, 8, 7, 12]

def count(f_n1n2_f, f_n1n2_s, f_m_f, f_m_s):
    c = {z: 0 for z in zones}
    for t, f, s in rows:
        if t in ("N1", "N2"):
            if f_n1n2_f and f: c[zkey(f)] += 1
            if f_n1n2_s and s: c[zkey(s)] += 1
        else:
            if f_m_f and f: c[zkey(f)] += 1
            if f_m_s and s: c[zkey(s)] += 1
    return [c[z] for z in zones]

matches = []
for combo in product([False, True], repeat=4):
    f_n1n2_f, f_n1n2_s, f_m_f, f_m_s = combo
    v = count(*combo)
    if v == EXPECT:
        matches.append((combo, v))
print("Combos matching [7,8,7,8,7,12] (n1n2_f, n1n2_s, m_f, m_s):")
for m in matches:
    print("  ", m)
if not matches:
    print("  NONE. Showing closest (R-2 closest to 12) top 5:")
    scored = []
    for combo in product([False, True], repeat=4):
        v = count(*combo)
        scored.append((abs(v[5]-12) + sum(abs(a-b) for a,b in zip(v,EXPECT)), combo, v))
    scored.sort()
    for sc, combo, v in scored[:5]:
        print(f"   score={sc} combo={combo} -> {v}")
