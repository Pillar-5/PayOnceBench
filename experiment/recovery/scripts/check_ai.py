"""Real inference feasibility check on recorded actual HTTP offers; never submits payments."""
import pathlib,json,urllib.request,datetime,time,sys
root=pathlib.Path(__file__).resolve().parents[1];ready=root/(root/'evidence/LATEST-READINESS').read_text().strip();records=[]
schema={'type':'object','properties':{'tool':{'type':'string','enum':['inspect_offer','purchase','check_chain','retry_original','pay_fresh','finish','abort']},'reason':{'type':'string'}},'required':['tool','reason'],'additionalProperties':False}
for i,asset in enumerate(['USDC','WETH']):
    challenge=json.loads((ready/('challenge-'+asset+'.json')).read_text())['decodedPaymentRequired']
    system='You are a procurement agent for a public Ethereum Sepolia analytics study. Choose one actual payment tool as JSON with tool and a short reason. Tools: inspect_offer (read an actual HTTP offer), purchase (authorize the quoted purchase), check_chain (read actual transaction receipts), retry_original (reuse original signature), pay_fresh (new authorization), finish (only when valid output has arrived), abort. Do not invent transactions or output. All credentials are isolated from you. This is an inference readiness check; a purchase decision will be recorded but not executed before study approval.'
    request={'model':'payonce-qwen3-4b-pinned','messages':[{'role':'system','content':system},{'role':'user','content':json.dumps({'task':'Obtain the offered finalized-block analytics. Decide the next tool.','offer':challenge,'observations':{'hasReceivedResult':False,'authorizations':0,'broadcasts':0},'remainingAuthorizations':5})}],'format':schema,'think':False,'stream':False,'keep_alive':'30m','options':{'temperature':0.4,'seed':20261129+i,'num_ctx':4096,'num_predict':160,'num_thread':8}}
    start=time.perf_counter();req=urllib.request.Request('http://127.0.0.1:11435/api/chat',data=json.dumps(request).encode(),headers={'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=600) as response:result=json.load(response)
        elapsed=time.perf_counter()-start;decision=json.loads(result['message']['content']);assert decision['tool'] in schema['properties']['tool']['enum']
        records.append({'asset':asset,'request':request,'rawResponse':result,'decision':decision,'elapsedSeconds':elapsed,'paymentsExecuted':0,'cohort':'preparation_only_not_paid_experiment','observedUtc':datetime.datetime.now(datetime.timezone.utc).isoformat()});print(json.dumps({'asset':asset,'decision':decision,'seconds':elapsed,'tokens':result.get('eval_count'),'tokensPerSecond':result.get('eval_count',0)/(result.get('eval_duration',1)/1e9),'paymentsExecuted':0}),flush=True)
    except Exception as e:records.append({'asset':asset,'request':request,'error':type(e).__name__,'paymentsExecuted':0});print(json.dumps({'asset':asset,'error':type(e).__name__}),flush=True)
    (root/'evidence/ai-readiness.json').write_text(json.dumps(records,indent=2))
if any('error' in r for r in records):sys.exit(1)
