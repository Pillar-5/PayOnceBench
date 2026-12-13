"""Persistent real local model inference. Input/output are logged by the caller; no wallet key enters this process."""
import sys,json,urllib.request,datetime,time
SCHEMA={'type':'object','properties':{'tool':{'type':'string','enum':['inspect_offer','purchase','check_chain','retry_original','pay_fresh','finish','abort']},'reason':{'type':'string'}},'required':['tool','reason'],'additionalProperties':False}
for line in sys.stdin:
    try:
        request=json.loads(line);body={'model':request.get('model','payonce-qwen3-4b-pinned'),'messages':request['messages'],'format':SCHEMA,'think':False,'stream':False,'keep_alive':'30m','options':{'temperature':0.4,'seed':request['seed'],'num_ctx':4096,'num_predict':160,'num_thread':8}}
        start=time.perf_counter();r=urllib.request.Request('http://127.0.0.1:11435/api/chat',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(r,timeout=300) as response:raw=json.load(response)
        print(json.dumps({'request':body,'response':raw,'elapsedSeconds':time.perf_counter()-start,'completedUtc':datetime.datetime.now(datetime.timezone.utc).isoformat()}),flush=True)
    except Exception as e:print(json.dumps({'error':type(e).__name__,'completedUtc':datetime.datetime.now(datetime.timezone.utc).isoformat()}),flush=True)
