import json,sys,time,urllib.request,subprocess,os,signal
# usage: sd.py label model temp topk -- server args...
label,model,temp,topk=sys.argv[1:5]; extra=sys.argv[6:]
P=[("code","Write a Python class implementing an LRU cache with get/put, type hints and docstrings, then three pytest tests."),
   ("prose","Explain in detail how TCP congestion control works and why it matters for datacenter networks."),
   ("edit","Here is a function:\n"+"def total(items):\n    t = 0\n    for i in items:\n        t += i.price * i.qty\n    return t\n\nRewrite it three times: once with sum() and a generator, once with functools.reduce, once with a for loop and type hints. Repeat the original function before each rewrite.")]
log=open(f"/tmp/sd_{label}.log","w")
srv=subprocess.Popen(["llama-server","-m",model,"-ngl","999","-fa","on","-c","16384","-b","2048","-ub","2048","--jinja","--port","8101","--no-warmup"]+extra,stdout=log,stderr=log)
try:
    for _ in range(300):
        try:
            if urllib.request.urlopen("http://127.0.0.1:8101/health",timeout=3).status==200: break
        except Exception: time.sleep(3)
        if srv.poll() is not None: print(label,"SERVER DIED"); sys.exit(1)
    for name,p in P:
        b={"messages":[{"role":"user","content":p}],"max_tokens":400,"temperature":float(temp),"top_k":int(topk),"top_p":0.95,"chat_template_kwargs":{"enable_thinking":False}}
        r=json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8101/v1/chat/completions",json.dumps(b).encode(),{"Content-Type":"application/json"}),timeout=600))
        t=r["timings"];print(label,name,"decode",round(t["predicted_per_second"],1),"t/s n",t["predicted_n"],"draft",t.get("draft_n"),"acc",t.get("draft_n_accepted"),flush=True)
finally:
    srv.terminate(); srv.wait()
