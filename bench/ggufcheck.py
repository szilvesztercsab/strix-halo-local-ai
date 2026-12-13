"""ggufcheck.py -- inspect a GGUF's tensor types before downloading all of it.

    python3 ggufcheck.py <url-or-local-path> [header_bytes]

Reads only the GGUF header (default first 64 MiB, via an HTTP Range request for
URLs) and prints the dtype histogram plus the embedding and output tensors.
Raise header_bytes if the parser reports "need N ... have M" (large tensor
tables). Pure stdlib; read-only.

Why: a tensor type the backend has no kernel for ends up in a CPU buffer or
fails to load. Measured 2026-09-25: Qwen3.8-Flash-Next carried
`per_layer_token_embd.weight` at IQ4_NL, which the Vulkan backend of that build
could not place; 26.8 GiB stayed host-side and `-ot ...=Vulkan0` aborted. The
check costs one range request instead of a 91 GB download.

What to look for:
  * Any dtype printed as `typeN`: the id is not in the table below. Compare with
    GGML_TYPE_COUNT in ggml/include/ggml.h of your llama.cpp build; ids at or
    above it will not load.
  * Large embedding tensors (`per_layer_token_embd`, `token_embd`, `output`) at
    an unusual dtype. A Q4_0 per_layer_token_embd (as in Qwen4-35B-A3B Q2_K)
    runs fine on Vulkan; the IQ4_NL one did not.
  * MTP heads: tensor names containing `nextn` mean the file ships a draft head.
"""

import struct, sys, urllib.request

GGML_TYPES = {0:'F32',1:'F16',2:'Q4_0',3:'Q4_1',6:'Q5_0',7:'Q5_1',8:'Q8_0',9:'Q8_1',
 10:'Q2_K',11:'Q3_K',12:'Q4_K',13:'Q5_K',14:'Q6_K',15:'Q8_K',16:'IQ2_XXS',17:'IQ2_XS',
 18:'IQ3_XXS',19:'IQ1_S',20:'IQ4_NL',21:'IQ3_S',22:'IQ2_S',23:'IQ4_XS',24:'I8',25:'I16',
 26:'I32',27:'I64',28:'F64',29:'IQ1_M',30:'BF16',34:'TQ1_0',35:'TQ2_0',39:'MXFP4',40:'NVFP4',41:'Q1_0',42:'Q2_0',43:'F8_E4M3'}  # ids from ggml.h, checked 2026-12-13 (GGML_TYPE_COUNT = 44)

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
    if len(sys.argv) < 2: sys.exit(__doc__)
    src=sys.argv[1]
    n=int(sys.argv[2]) if len(sys.argv)>2 else 64*1024*1024
    buf = open(src,'rb').read(n) if not src.startswith('http') else fetch(src,n)
    ver,nt,tensors = parse(buf)
    print(f"  GGUF v{ver}, {nt} tensors")
    from collections import Counter
    c=Counter(t for _,_,t in tensors)
    print("  dtype histogram:", dict(c.most_common()))
    for name,dims,t in tensors:
        if 'per_layer' in name or name.startswith(('token_embd','output')) or 'nextn' in name:
            print(f"    {name:44s} {t:8s} dims={dims}")
