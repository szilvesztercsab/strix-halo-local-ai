import json,urllib.request,time
for e in ["none","minimal","low","medium","high","xhigh","max"]:
    b={"model":"flint","messages":[{"role":"user","content":"What is 17*23? Answer briefly."}],"max_tokens":3000,"reasoning_effort":e}
    t=time.time()
    try:
        r=json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8100/v1/chat/completions",json.dumps(b).encode(),{"Content-Type":"application/json"}),timeout=600))
        m=r["choices"][0]["message"];print(e,"OK",r["usage"]["completion_tokens"],"tok reasoning_chars",len(m.get("reasoning_content") or ""),round(time.time()-t,1),"s",repr(m["content"][:40]),flush=True)
    except Exception as x: print(e,"ERR",x,flush=True)
