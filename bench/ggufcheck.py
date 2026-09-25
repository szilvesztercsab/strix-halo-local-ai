#!/usr/bin/env python3
"""ggufcheck.py -- pre-flight a GGUF before downloading it.

    ./ggufcheck.py <url-or-path> [bytes]

Range-fetches only the GGUF header (a few MB of a multi-GB file) and prints the
tensor dtype histogram plus the embedding/output tensors. Use it to answer the
question that actually decides whether a model is usable on this box:

    DOES EVERY TENSOR HAVE A VULKAN KERNEL?

Why this exists (2026-09-25): qwen3.8-flash-next was downloaded at 91 GB and
only then found to carry `per_layer_token_embd.weight` at IQ4_NL, which the
Vulkan backend cannot place -- it lands in a CPU buffer, 26.8 GiB permanently
host-side, whatever the quant or the total size. `-ot ...=Vulkan0` aborts with
a core dump. The same check on ISTA-DASLab's GSQ-RCO requant found the same
tensor at the same dtype in shard 2, ruling it out for the cost of one range
request instead of 66 GB.

Rules of thumb for this machine:
  * `qwen4exp` arch  -> carries per_layer_token_embd (IQ4_NL). Expect a spill.
  * type index >= GGML_TYPE_COUNT (43 on this build) -> will not load at all.
  * Sum the sizes of any un-placeable tensors; that much RAM is off-GTT forever.
"""

import struct, sys, urllib.request

GGML_TYPES = {0:'F32',1:'F16',2:'Q4_0',3:'Q4_1',6:'Q5_0',7:'Q5_1',8:'Q8_0',9:'Q8_1',
 10:'Q2_K',11:'Q3_K',12:'Q4_K',13:'Q5_K',14:'Q6_K',15:'Q8_K',16:'IQ2_XXS',17:'IQ2_XS',
 18:'IQ3_XXS',19:'IQ1_S',20:'IQ4_NL',21:'IQ3_S',22:'IQ2_S',23:'IQ4_XS',24:'I8',25:'I16',
 26:'I32',27:'I64',28:'F64',29:'IQ1_M',30:'BF16',34:'TQ1_0',35:'TQ2_0',36:'MXFP4'}

class R:
    def __init__(s, b): s.b=b; s.o=0
    def raw(s,n):
        if s.o+n > len(s.b): raise EOFError(f"need {n} at {s.o}, have {len(s.b)}")
        v=s.b[s.o:s.o+n]; s.o+=n; return v
    def u32(s): return struct.unpack('<I', s.raw(4))[0]
    def u64(s): return struct.unpack('<Q', s.raw(8))[0]
    def i32(s): return struct.unpack('<i', s.raw(4))[0]
    def st(s):  return s.raw(s.u64()).decode('utf-8','replace')
    def val(s,t):
        if t==8: return s.st()
        if t in (0,1,7): s.raw(1); return None
        if t in (2,3):   s.raw(2); return None
        if t in (4,5,6): s.raw(4); return None
        if t in (10,11,12): s.raw(8); return None
        if t==9:
            et=s.u32(); n=s.u64()
            for _ in range(n): s.val(et)
            return None
        raise ValueError(f"unknown kv type {t}")

def parse(buf):
    r=R(buf)
    assert r.raw(4)==b'GGUF', "not a GGUF file"
    ver=r.u32(); ntensor=r.u64(); nkv=r.u64()
    for _ in range(nkv):
        k=r.st(); t=r.u32(); r.val(t)
    out=[]
    for _ in range(ntensor):
        name=r.st(); nd=r.u32()
        dims=[r.u64() for _ in range(nd)]
        typ=r.u32(); off=r.u64()
        out.append((name, dims, GGML_TYPES.get(typ, f'type{typ}')))
    return ver, ntensor, out

def fetch(url, nbytes):
    req=urllib.request.Request(url, headers={'Range': f'bytes=0-{nbytes-1}'})
    return urllib.request.urlopen(req, timeout=120).read()

if __name__=='__main__':
    src=sys.argv[1]
    n=int(sys.argv[2]) if len(sys.argv)>2 else 64*1024*1024
    buf = open(src,'rb').read(n) if not src.startswith('http') else fetch(src,n)
    ver,nt,tensors = parse(buf)
    print(f"  GGUF v{ver}, {nt} tensors")
    from collections import Counter
    c=Counter(t for _,_,t in tensors)
    print("  dtype histogram:", dict(c.most_common()))
    for name,dims,t in tensors:
        if 'per_layer' in name or 'token_embd' in name or 'output' in name:
            sz=1
            for d in dims: sz*=d
            print(f"    {name:44s} {t:8s} dims={dims}")
