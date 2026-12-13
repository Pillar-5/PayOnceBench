"""Independent stdlib Python reconstruction from raw public receipts and actual service/client records."""
import argparse,pathlib,json,collections,csv,math,hashlib
p=argparse.ArgumentParser();p.add_argument('run');a=p.parse_args();root=pathlib.Path(a.run).resolve()
TRANSFER='0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef';WALLET='0x67a402b8e29b9778992c92fdbacc176df529899c';MERCHANT=json.loads((root/'approved-plan.json').read_text())['recipient'].lower();ASSETS={'USDC':'0x1c7d4b196cb0c7b01d743fbc6116a902379c7238','WETH':'0xfff9976782d46cc05630d1f6ebab18b2324d6b14'}
def lines(file):return [json.loads(s) for s in (root/file).read_text(encoding='utf-8').splitlines() if s.strip()] if (root/file).exists() else []
def digest(v):return hashlib.sha256(json.dumps(v,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def require(test,message):
    if not test:raise ValueError(message)
profiles={}
def expected_profile(height):
    if height in profiles:return profiles[height]
    snapshots=[]
    for folder in ['public-source','independent-source']:
        raw=json.loads((root/folder/('block-'+str(height)+'.json')).read_text());b=raw['block'];rs=sorted(raw['receipts'],key=lambda r:int(r['transactionIndex'],16));tx=b['transactions'];require(len(rs)==len(tx),'incomplete source receipts');previous=0
        for r in rs:require(int(r['cumulativeGasUsed'],16)-previous==int(r['gasUsed'],16),'receipt gas increment mismatch');previous=int(r['cumulativeGasUsed'],16)
        snapshots.append(dict(chainId=11155111,blockNumber=int(b['number'],16),blockHash=b['hash'],parentHash=b['parentHash'],timestampUnix=int(b['timestamp'],16),transactionCount=len(tx),successfulTransactions=sum(int(r['status'],16)==1 for r in rs),revertedTransactions=sum(int(r['status'],16)==0 for r in rs),contractInputTransactions=sum(t['input']!='0x' for t in tx),uniqueSenders=len({t['from'].lower() for t in tx}),headerGasUsed=str(int(b['gasUsed'],16)),transactionGasCharged=str(sum(int(r['gasUsed'],16) for r in rs)),gasLimit=str(int(b['gasLimit'],16)),transactionGasFeeWei=str(sum(int(r['gasUsed'],16)*int(r['effectiveGasPrice'],16) for r in rs)),blobFeeWei=str(sum(int(r.get('blobGasUsed','0x0'),16)*int(r.get('blobGasPrice','0x0'),16) for r in rs)),transactionValueWei=str(sum(int(t['value'],16) for t in tx)),receiptsRoot=b['receiptsRoot']))
    require(snapshots[0]==snapshots[1],'independent public data profile mismatch');profiles[height]=snapshots[0];return profiles[height]
trials=lines('trials.jsonl');require(len({t['id'] for t in trials})==len(trials),'duplicate trial');clients=lines('client.jsonl');services=lines('service.jsonl');decisions=lines('decisions.jsonl');faults=lines('faults.jsonl');rows=[];z=1.959963984540054
for t in trials:
    id=t['id'];evidence=root/'chain-observations'/(id+'.json')
    if not evidence.exists():rows.append(dict(**t,analysisStatus='missing_chain_observations',correct=None));continue
    observed=json.loads(evidence.read_text());payments=0;reverts=0;pending=0;gas=0;cost=0;actuals=set()
    for item in observed['observations']:
        r=item.get('receipt');tx=item.get('tx')
        if not r or not tx:pending+=1;continue
        require(tx['hash']==r['transactionHash']==item['hash'],'transaction/receipt hash mismatch');require(tx['from'].lower()==WALLET,'wrong gas payer');require(r['blockHash']==item['block']['hash'],'block mismatch');require(tx['hash'] not in actuals,'duplicate transaction observation');actuals.add(tx['hash'])
        data=tx['input'][10:];w=[data[i:i+64] for i in range(0,len(data),64)];require(len(w)>=8,'incomplete calldata')
        if t['assetId']=='USDC':require(tx['to'].lower()==ASSETS['USDC'],'wrong USDC target');owner='0x'+w[0][-40:];dest='0x'+w[1][-40:];amount=int(w[2],16);nonce='0x'+w[5]
        else:require(tx['to'].lower()=='0x402085c248eea27d92e8b30b2c58ed07f9e20001','wrong Permit2 proxy');require('0x'+w[0][-40:]==ASSETS['WETH'],'wrong WETH token');amount=int(w[1],16);nonce=str(int(w[2],16));owner='0x'+w[4][-40:];dest='0x'+w[5][-40:]
        require(owner.lower()==WALLET and dest.lower()==MERCHANT,'wrong transfer terms');require(amount==int(t['price']),'wrong transfer amount');gas+=int(r['gasUsed'],16);cost+=int(r['gasUsed'],16)*int(r['effectiveGasPrice'],16)
        transfers=[l for l in r['logs'] if l['address'].lower()==ASSETS[t['assetId']] and l['topics'][0].lower()==TRANSFER and len(l['topics'])==3 and ('0x'+l['topics'][1][-40:]).lower()==WALLET and ('0x'+l['topics'][2][-40:]).lower()==MERCHANT and int(l['data'],16)==amount]
        if int(r['status'],16)==1:require(len(transfers)==1,'successful call without exact transfer');payments+=1
        else:require(int(r['status'],16)==0 and not transfers,'invalid reverted transfer');reverts+=1
    executions=[s for s in services if s.get('purchaseId')==id and s.get('event')=='execution'];outputs=[r for r in clients if r.get('purchaseId')==id and r.get('event')=='response' and r.get('httpStatus')==200];valid=[]
    for s in executions:require(digest(s['body'])==s['resultSha256'],'service digest mismatch');require(s['body']['purchaseId']==id,'service purchase mismatch');require(s['body']['profile']==expected_profile(t['height']),'public source profile mismatch')
    for r in outputs:
        try:
            out=json.loads(r['body'])
            if out['purchaseId']==id and out['profile']['blockNumber']==t['height'] and any(out==s['body'] for s in executions):valid.append(r)
        except (KeyError,ValueError,TypeError):pass
    truth=dict(payments=payments,revertedTransactions=reverts,pendingTransactions=pending,serviceExecutions=len(executions),validResponses=len(valid),correct=pending==0 and payments==1 and len(executions)==1 and len(valid)>=1,duplicateCharge=payments>1,paidNoValidResponse=payments>0 and not valid,gasUsed=str(gas),gasCostWei=str(cost))
    for k,v in truth.items():require(observed['trial'][k]==v,'Node/Python outcome mismatch '+id+'/'+k)
    localdecisions=[d for d in decisions if d['purchaseId']==id];inference=[r for r in lines('inference.jsonl') if r['purchaseId']==id] if t['controller']=='AI' else []
    rows.append(dict(**t,**truth,analysisStatus='pending' if pending else 'validated',toolDecisions=len(localdecisions),actualInferenceCalls=len(inference),invalidOrRejectedActions=sum(bool(d['result'].get('rejected')) for d in localdecisions),faultReached=observed['trial']['faultReached']))
out=root/'analysis';out.mkdir(exist_ok=True);(out/'purchases.json').write_text(json.dumps(rows,indent=2));fields=list(dict.fromkeys(k for r in rows for k in r))
if rows:
    with (out/'purchases.csv').open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
groups=collections.defaultdict(list)
for r in rows:groups[(r['cohort'],r['assetId'],r['configuration'],r['controller'],r['condition'],r['price'],r.get('concurrency',1))].append(r)
summary=[]
for key,g in sorted(groups.items()):
    n=len(g);resolved=[r for r in g if r['analysisStatus']=='validated'];known=len(resolved);correct=sum(r['correct'] is True for r in resolved);unresolved=n-known;rate=correct/known if known else None;den=1+z*z/known if known else None;center=(rate+z*z/(2*known))/den if known else None;half=z*math.sqrt(rate*(1-rate)/known+z*z/(4*known*known))/den if known else None
    summary.append(dict(zip(['cohort','asset','configuration','controller','condition','priceBaseUnits','concurrency'],key),nAssigned=n,nResolved=known,unresolved=unresolved,correct=correct,intentionToTreatCompletionBounds=[correct/n,(correct+unresolved)/n],conditionalWilson95=[max(0,center-half),min(1,center+half)] if known else None,payments=sum(r.get('payments',0) for r in g),reverts=sum(r.get('revertedTransactions',0) for r in g),pending=sum(r.get('pendingTransactions',0) for r in g),intervalMeaning='Descriptive conditional binomial diagnostic only; network/model observations are not representative independent production incidents'))
(out/'summary.json').write_text(json.dumps(summary,indent=2));report={'trialRecords':len(rows),'mainRecords':sum(r['cohort']=='main' for r in rows),'stressRecords':sum(r['cohort']=='stress' for r in rows),'pilotRecords':sum(r['cohort']=='pilot' for r in rows),'missingChainObservations':sum(r['analysisStatus']=='missing_chain_observations' for r in rows),'pendingTransactions':sum(r.get('pendingTransactions',0) for r in rows),'nodePythonOutcomeDisagreements':0,'allMainTargetCollected':sum(r['cohort']=='main' for r in rows)==2880,'noPopulationReliabilityClaim':True}
pairs=collections.defaultdict(dict)
for r in rows:
    if r['cohort']=='main':pairs[(r['assetId'],r['configuration'],r['condition'],r['price'],r['blockIndex'],r['rep'])][r['controller']]=r
paired=collections.defaultdict(lambda:collections.Counter())
for key,controllers in pairs.items():
    group=key[:4]
    if set(controllers)!=set(['AI','deterministic']) or any(r['analysisStatus']!='validated' for r in controllers.values()):paired[group]['unresolvedOrMissingPair']+=1;continue
    ai=controllers['AI']['correct'];det=controllers['deterministic']['correct'];paired[group]['bothCorrect' if ai and det else 'AIOnlyCorrect' if ai else 'deterministicOnlyCorrect' if det else 'neitherCorrect']+=1
(out/'paired-controllers.json').write_text(json.dumps([dict(zip(['asset','configuration','condition','priceBaseUnits'],key),**counts) for key,counts in sorted(paired.items())],indent=2))
blocks=collections.defaultdict(list)
for r in rows:blocks[(r['cohort'],r['blockIndex'],r['assetId'],r['configuration'],r['controller'],r['condition'])].append(r)
(out/'block-summaries.json').write_text(json.dumps([dict(zip(['cohort','block','asset','configuration','controller','condition'],key),assigned=len(g),resolved=sum(r['analysisStatus']=='validated' for r in g),verifiedCorrect=sum(r['correct'] is True and r['analysisStatus']=='validated' for r in g)) for key,g in sorted(blocks.items())],indent=2))
report['allMainOutcomesResolved']=report['allMainTargetCollected'] and report['missingChainObservations']==0 and report['pendingTransactions']==0
report['finalizedOnIndependentProvider']=bool(json.loads((root/'finality.json').read_text()).get('allFinalized')) if (root/'finality.json').exists() else False
(out/'validation.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
