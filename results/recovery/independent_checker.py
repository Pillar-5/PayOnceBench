"""Independent checks of derived outcomes; does not import the analysis engine."""
import argparse,collections,csv,hashlib,json,pathlib,zipfile
P=pathlib.Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('--data-dir',type=pathlib.Path,required=True);p.add_argument('--results',type=pathlib.Path,required=True);args=p.parse_args();data=args.data_dir;out=args.results
def csvs(path):return list(csv.DictReader(path.open(encoding='utf-8',newline='')))
rows=csvs(data/'data/trials.csv');original={r['id']:r for r in rows};derived={r['id']:r for r in csvs(out/'tables/episode_outcomes.csv')};checks=0
regime_map={key:'R'+str(i+1) for i,key in enumerate(dict.fromkeys(tuple(r[k] for k in ['collectorSourceSha256','primaryRpcProviderRegime','paymentEpisodeFeeCapWei']) for r in rows if r['cohort']=='main'))}
for r in rows:r['regime']=regime_map.get(tuple(r[k] for k in ['collectorSourceSha256','primaryRpcProviderRegime','paymentEpisodeFeeCapWei']),'pilot')
def check(value,message):
 global checks
 checks+=1
 if not value:raise AssertionError(message)
check(set(original)==set(derived),'exact original episode membership')
for ident,r in original.items():
 x=derived[ident];u,pay,s,d=map(int,[r['pendingTransactions'],r['payments'],r['serviceExecutions'],r['validResponses']])
 check(x['correct']==str(u==0 and pay==1 and s==1 and d>=1),'primary definition')
 check(x['buyerSuccess']==str(u==0 and pay==1 and d>=1),'buyer definition')
 check(int(x['excessInitialDebits'])+int(x['excessFreshDebits'])+int(x['excessUnknownDebits'])==max(pay-1,0),'episode excess count')
for r in csvs(out/'tables/main_arms.csv'):
 g=[x for x in derived.values() if x['cohort']=='main' and x['configuration']==r['configuration'] and x['controller']==r['controller']]
 check(len(g)==int(r['n'])==480,'main arm assigned n')
 for metric in ['correct','buyerSuccess']:check(sum(x[metric]=='True' for x in g)==int(r[metric+'_n']),'arm '+metric)
for r in csvs(out/'tables/failure_categories.csv'):
 check(sum(x['cohort']=='main' and x['configuration']==r['configuration'] and x['controller']==r['controller'] and x['displayCategory']==r['displayCategory'] for x in derived.values())==int(r['n']),'category cells')
for r in csvs(out/'tables/matched_vs_unmatched.csv'):
 members=csvs(out/'tables/matched_membership.csv');ids={x[k] for x in members if x['policy']=='strict_resolved' and (' AI - deterministic' in x['contrast'] if r['matching']=='controller' else ' AI - deterministic' not in x['contrast']) for k in ['first_id','second_id']}
 g=[x for x in rows if x['cohort']=='main' and x['configuration']==r['configuration'] and x['controller']==r['controller'] and ((x['id'] in ids)==(r['selection']=='matched'))]
 check(len(g)==int(r['n']),'selection n');check(sum(x['correct']=='True' for x in g)==int(r['correct_n']),'selection correctness')
with zipfile.ZipFile(data/'reproducibility.zip') as archive:
 def raw(name):return [json.loads(x) for x in archive.read('reproducibility/'+name).decode().splitlines() if x.strip()]
 decisions=collections.defaultdict(list);auth=collections.defaultdict(list)
 for x in raw('decisions.jsonl'):decisions[x['purchaseId']].append(x)
 for x in raw('authorizations.jsonl'):auth[x['purchaseId']].append(x)
 expected_origins={}
 # The first purchase action that generated any authorization fixes initial cardinality.
 # pay_fresh is blocked before purchase; later authorizations are recovery-generated.
 for ident,items in auth.items():
  ds=sorted(decisions[ident],key=lambda x:x['step']);initial=next(x['authorizations'] for x in ds if x['choice']['tool']=='purchase' and x['authorizations']>0)
  for index,item in enumerate(items):expected_origins[item['authorizationKey']]='initial_workload' if index<initial else 'controller_fresh'
 observed_origins={x['authorizationKey']:x for x in csvs(out/'tables/authorization_origins.csv')}
 check(set(expected_origins)==set(observed_origins),'all authorizations linked')
 for key,value in expected_origins.items():check(observed_origins[key]['origin']==value,'origin via initial cardinality')
 ledger=json.loads(archive.read('reproducibility/ledger-evidence.json'));payments=collections.defaultdict(list)
 for x in ledger:
  if x['kind'].startswith('payment:'):payments[x['purchase']].append(x)
 observed_payments={x['hash']:x for x in csvs(out/'tables/payment_origins.csv')}
 for ident,items in payments.items():
  ordered=sorted(items,key=lambda x:(int(x['receipt']['blockNumber'],16),int(x['receipt']['transactionIndex'],16)));successful=0
  for x in ordered:
   r=observed_payments[x['hash']];ok=int(x['receipt']['status'],16)==1;key=x['kind'][8:]
   check(r['authorizationOrigin']==expected_origins[key],'settled authorization origin')
   check(r['excessDebit']==str(ok and successful>0),'excess via canonical block order')
   successful+=ok
  check(successful==int(original[ident]['payments']),'successful tx count')
 # Check the B2 AI terminal breakdown directly from journals, not generated labels.
 b2=[r for r in rows if r['cohort']=='main' and r['configuration']=='B2' and r['controller']=='AI' and r['correct']=='False']
 check(len(b2)==24,'all B2 AI failures')
 for r in b2:
  ds=decisions[r['id']]
  if r['payments']=='0':check(not any(x['choice']['tool']=='purchase' for x in ds) and len(ds)==8,'no-purchase budget failures')
 for r in csvs(out/'tables/costs_and_excess_spend.csv'):
  keys=r['grouping'].split('|');g=[x for x in rows if x['cohort']=='main' and all(x[k]==r[k] for k in keys)]
  check(sum(int(x['price'])*int(x['payments']) for x in g)==int(r['gross_token_base_units']),'exact gross token units')
  check(sum(int(x['price'])*max(int(x['payments'])-1,0) for x in g)==int(r['excess_token_base_units']),'exact excess token units')
  check(sum(int(x['gasCostWei']) for x in g)==int(r['payment_gas_wei']),'exact payment gas')
for r in csvs(out/'tables/completion_horizons.csv'):
 g=[x for x in rows if x['cohort']=='main' and x['configuration']==r['configuration'] and x['controller']==r['controller']];time=float(r['seconds'])
 hit=sum(x['correct']=='True' and bool(x['latencyMs']) and float(x['latencyMs'])<=1000*time for x in g);missing=sum(x['correct']=='True' and not x['latencyMs'] for x in g)
 check(hit==int(r['known_correct_completed_n']) and missing==int(r['correct_missing_latency_n']),'fixed horizon counts')
report={'status':'PASS','assertions':checks,'codeSha256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),'scope':'Independent membership, primary/buyer definitions, failure states, matching selection, authorization origins via initial cardinality, duplicate attribution via canonical block order, exact token/gas numerators and horizon counts. No producer analysis helpers imported.'}
(out/'independent_revision_check.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
