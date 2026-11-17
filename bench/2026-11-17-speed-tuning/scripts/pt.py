import json,urllib.request,sys
def call(b):
    return json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8100/v1/chat/completions",json.dumps(b).encode(),{"Content-Type":"application/json"}),timeout=900))
for m in ["qwen3.6","qwen3.8"]:
  for pt in [None,True]:
    kw={"preserve_thinking":True} if pt else {}
    msgs=[{"role":"user","content":"Write a python function to check whether a number is prime, and explain the complexity in 3 sentences."}]
    r1=call({"model":m,"messages":msgs,"max_tokens":3000,"chat_template_kwargs":kw,"cache_prompt":True})
    a=r1["choices"][0]["message"]
    msgs+= [{"role":"assistant","content":a["content"],"reasoning_content":a.get("reasoning_content")},{"role":"user","content":"Now make it faster with a 6k+-1 wheel."}]
    r2=call({"model":m,"messages":msgs,"max_tokens":3000,"chat_template_kwargs":kw,"cache_prompt":True})
    t=r2.get("timings",{})
    print(m,"preserve" if pt else "default","turn1 prompt",r1["usage"]["prompt_tokens"],"turn2 prompt",t.get("prompt_n"),"cached",t.get("cache_n"),"reasoning chars t1",len(a.get("reasoning_content") or ""),flush=True)
