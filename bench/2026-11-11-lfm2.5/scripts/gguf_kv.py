import struct, sys, json

T = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i", 6: "<f", 7: "<?", 10: "<Q", 11: "<q", 12: "<d"}

def rd(f, fmt):
    n = struct.calcsize(fmt)
    return struct.unpack(fmt, f.read(n))[0]

def rstr(f):
    return f.read(rd(f, "<Q")).decode("utf-8", "replace")

def rval(f, t):
    if t == 8:
        return rstr(f)
    if t == 9:
        et, n = rd(f, "<I"), rd(f, "<Q")
        out = [rval(f, et) for _ in range(min(n, 4))]
        for _ in range(max(0, n - 4)):
            rval(f, et)
        return {"array": et, "len": n, "head": out}
    return rd(f, T[t])

def kvs(path):
    with open(path, "rb") as f:
        assert f.read(4) == b"GGUF"
        ver, nt, nkv = rd(f, "<I"), rd(f, "<Q"), rd(f, "<Q")
        out = {}
        for _ in range(nkv):
            k = rstr(f); t = rd(f, "<I"); out[k] = rval(f, t)
        return ver, nt, out

if __name__ == "__main__":
    ver, nt, d = kvs(sys.argv[1])
    pats = sys.argv[2:]
    print("gguf v%d  tensors=%d  kv=%d" % (ver, nt, len(d)))
    for k, v in d.items():
        if not pats or any(p in k for p in pats):
            s = json.dumps(v) if not isinstance(v, str) else v
            print("  %-46s %s" % (k, s if len(s) < 160 else s[:150] + "... [%d chars]" % len(s)))
