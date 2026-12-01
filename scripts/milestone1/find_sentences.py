"""Print sentences from a letter's extracted pages that match a regex (review aid, read-only).
Usage: python scripts/milestone1/find_sentences.py ETERNAL|SWIGGY DOC REGEX [max]"""
import re, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from backend.app.registry.sources import page_text
company, doc, rx = sys.argv[1], sys.argv[2], sys.argv[3]
mx = int(sys.argv[4]) if len(sys.argv) > 4 else 12
n = 0
for p in range(1, 60):
    t = page_text(f"{company}-{doc}-P{p:02d}")
    if not t:
        continue
    t = re.sub(r"\s+", " ", t)
    for s in re.split(r"(?<=[.?!])\s+", t):
        if re.search(rx, s, re.I):
            print(f"{company}-{doc}-P{p:02d} | {s[:400]}")
            n += 1
            if n >= mx:
                sys.exit()
