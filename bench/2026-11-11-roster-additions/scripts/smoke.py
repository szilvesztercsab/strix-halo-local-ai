import json,sys,time,base64,urllib.request as u,urllib.error,pathlib
URL='http://127.0.0.1:8100/v1/chat/completions'
IMG=pathlib.Path('/home/user/gmktecevox2/bench/2026-09-29-agentic-efficiency/run/test.png')
TOOLS=[{'type':'function','function':{'name':'get_weather','description':'Get current weather for a city','parameters':{'type':'object','properties':{'city':{'type':'string'}},'required':['city']}}}]
def post(body,timeout=900):
    r=u.Request(URL,json.dumps(body).encode(),{'Content-Type':'application/json'})
    t=time.time()
    try:
        d=json.load(u.urlopen(r,timeout=timeout)); return 200,d,time.time()-t
    except urllib.error.HTTPError as e: return e.code,{'err':e.read().decode()[:300]},time.time()-t
def run(model,vision):
    out={'model':model}
    c,d,t=post({'model':model,'messages':[{'role':'user','content':'What is 17*23? Reply with just the number.'}],'max_tokens':1500,'temperature':0})
    m=d['choices'][0]['message'] if c==200 else {}
    out['first_request']={'status':c,'wall_s_incl_load':round(t,1),'content':(m.get('content') or '')[:120],'reasoning_chars':len(m.get('reasoning_content') or ''),'finish':d['choices'][0]['finish_reason'] if c==200 else None,'timings_draft_n':(d.get('timings') or {}).get('draft_n'),'draft_accepted':(d.get('timings') or {}).get('draft_n_accepted')}
    c,d,t=post({'model':model,'messages':[{'role':'user','content':'What is the weather in Paris? Use the tool.'}],'tools':TOOLS,'max_tokens':1500,'temperature':0})
    m=d['choices'][0]['message'] if c==200 else {}
    tc=m.get('tool_calls') or []
    out['tool_call']={'status':c,'parsed':[(x['function']['name'],x['function']['arguments']) for x in tc],'content':(m.get('content') or '')[:100]}
    if tc:
        msgs=[{'role':'user','content':'What is the weather in Paris? Use the tool.'},{'role':'assistant','content':m.get('content') or '','tool_calls':tc},{'role':'tool','tool_call_id':tc[0]['id'],'content':'{"temp_c":14,"sky":"rain"}'}]
        c2,d2,_=post({'model':model,'messages':msgs,'tools':TOOLS,'max_tokens':1500,'temperature':0})
        out['tool_followup']={'status':c2,'content':(d2['choices'][0]['message'].get('content') or '')[:160] if c2==200 else d2}
    eff={}
    for lv in ['none','minimal','low','medium','high','xhigh','max']:
        c,d,t=post({'model':model,'messages':[{'role':'user','content':'Name one prime number above 100.'}],'max_tokens':300,'temperature':0,'reasoning_effort':lv})
        mm=d['choices'][0]['message'] if c==200 else {}
        eff[lv]={'status':c,'reasoning_chars':len(mm.get('reasoning_content') or '') if c==200 else None,'content':(mm.get('content') or '')[:40] if c==200 else d.get('err','')[:100]}
    out['effort']=eff
    if vision:
        b=base64.b64encode(IMG.read_bytes()).decode()
        c,d,t=post({'model':model,'messages':[{'role':'user','content':[{'type':'image_url','image_url':{'url':'data:image/png;base64,'+b}},{'type':'text','text':'Which application is this a screenshot of, and which game is the last tile in the All Games shelf? Answer in one sentence.'}]}],'max_tokens':1500,'temperature':0})
        out['vision']={'status':c,'content':(d['choices'][0]['message'].get('content') or '')[:240] if c==200 else d}
    return out
if __name__=='__main__':
    model,vision=sys.argv[1],sys.argv[2]=='vision'
    r=run(model,vision)
    pathlib.Path(f'/home/user/gmktecevox2/bench/2026-11-11-roster-additions/raw/smoke-{model}.json').write_text(json.dumps(r,indent=2))
    print(json.dumps(r,indent=2))
