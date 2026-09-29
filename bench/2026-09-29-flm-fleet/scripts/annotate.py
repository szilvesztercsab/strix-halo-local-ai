import json, sys
try:
    p = sys.argv[1]; d = json.load(open(p))
    d["load_s"] = float(sys.argv[2]); d["rss_gib"] = float(sys.argv[3]); d["rss_after_gib"] = float(sys.argv[4])
    json.dump(d, open(p, "w"), indent=1)
except Exception as e:
    print("  annotate failed:", e)
