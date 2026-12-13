"""Recovery matrix analysis, recorded decision paths and figures."""
from __future__ import annotations

EMBEDDED_STATISTICS_SHA256='312112c9b704d6668de8f9890b00101d4f72665d4d4873e577135c7f4b4cf0b3'
INDEPENDENT_CHECKER_SOURCE=r'''"""Independent checks of derived outcomes; does not import the analysis engine."""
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
'''
def run_embedded_checker(release,out):
    import subprocess,sys
    program=out/'independent_checker.py'
    program.write_text(INDEPENDENT_CHECKER_SOURCE,encoding='utf-8')
    subprocess.run([sys.executable,str(program),'--data-dir',str(release),'--results',str(out)],check=True)

# BEGIN EMBEDDED STATISTICS
"""Transparent finite-testbed descriptive statistics; no production sampling claims."""
import itertools,math,statistics
Z=1.959963984540054
def wilson(k,n):
    if not n:return [None,None]
    p=k/n;den=1+Z*Z/n;c=(p+Z*Z/(2*n))/den;h=Z*math.sqrt(p*(1-p)/n+Z*Z/(4*n*n))/den
    return [max(0.,c-h),min(1.,c+h)]
def zero_upper(n):return 1-.05**(1/n) if n else None
def quantile(values,q):
    a=sorted(values)
    if not a:return None
    at=(len(a)-1)*q;i=int(at);fraction=at-i
    return a[i]*(1-fraction)+a[min(i+1,len(a)-1)]*fraction
def describe(values):
    a=[float(x) for x in values if x is not None]
    return {'n':len(a),'mean':statistics.fmean(a) if a else None,'min':min(a) if a else None,'q25':quantile(a,.25),'median':quantile(a,.5),'q75':quantile(a,.75),'p90':quantile(a,.9),'p95':quantile(a,.95),'max':max(a) if a else None}
def mcnemar_exact(first_only,second_only):
    n=first_only+second_only
    if not n:return 1.
    tail=sum(math.comb(n,i) for i in range(min(first_only,second_only)+1))
    return min(1.,2*math.ldexp(tail,-n))
def holm(values):
    order=sorted(range(len(values)),key=lambda i:values[i]);out=[None]*len(values);running=0.
    for rank,index in enumerate(order):running=max(running,min(1.,(len(values)-rank)*values[index]));out[index]=running
    return out
def sign_flip(values):
    observed=statistics.fmean(values);null=[statistics.fmean(s*v for s,v in zip(signs,values)) for signs in itertools.product([-1,1],repeat=len(values))]
    p=sum(abs(x)>=abs(observed)-1e-12 for x in null)/len(null)
    loo=[statistics.fmean(values[:i]+values[i+1:]) for i in range(len(values))] if len(values)>1 else []
    return {'difference':observed,'block_differences':values,'exact_two_sided_p':p,'sign_arrangements':len(null),'leave_one_block_out_min':min(loo) if loo else None,'leave_one_block_out_max':max(loo) if loo else None}
def self_check():
    assert mcnemar_exact(0,5)==.0625 and mcnemar_exact(0,0)==1 and mcnemar_exact(5,5)==1
    assert sign_flip([1,1,1,1,1])['exact_two_sided_p']==.0625
    assert holm([.01,.03,.04])==[.03,.06,.06]
    assert quantile([1,2,3,4],.5)==2.5
    assert abs(wilson(0,10)[1]-.2775327998628892)<1e-12
    assert abs(zero_upper(10)-.2588655508930523)<1e-12
# END EMBEDDED STATISTICS

"""Static scientific figures generated from the saved CSV tables only."""
import csv,json,os,pathlib

def make_figures(out):
    out=pathlib.Path(out);os.environ.setdefault('MPLCONFIGDIR',str(out/'.mplconfig'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    target=out/'figures';target.mkdir(exist_ok=True)
    def read(name):return list(csv.DictReader((out/'tables'/(name+'.csv')).open(encoding='utf-8',newline='')))
    def save(fig,name):
        fig.tight_layout();fig.savefig(target/(name+'.pdf'),bbox_inches='tight',metadata={'Creator':'PayOnceBench critique-driven Python analysis'});fig.savefig(target/(name+'.png'),dpi=240,bbox_inches='tight');plt.close(fig)
    plt.rcParams.update({'font.size':9,'axes.titlesize':10,'axes.labelsize':9,'legend.fontsize':7,'xtick.labelsize':8,'ytick.labelsize':8,'pdf.fonttype':42,'ps.fonttype':42,'axes.spines.top':False,'axes.spines.right':False})
    arms=[(c,k) for c in ['B0','B1','B2'] for k in ['deterministic','AI']];labels=[c+' '+('fixed' if k=='deterministic' else 'AI') for c,k in arms];colors={'B0':'#277da1','B1':'#e09b35','B2':'#26866a'}
    rows=read('main_arms');lookup={(r['configuration'],r['controller']):r for r in rows}
    fig,axes=plt.subplots(1,2,figsize=(8,3))
    for ax,metric,title in [(axes[0],'correct','Primary observed correctness'),(axes[1],'buyerSuccess','One payment and valid delivery')]:
        for i,(c,k) in enumerate(arms):
            r=lookup[c,k];p=float(r[metric+'_rate'])*100;lo=float(r[metric+'_lo'])*100;hi=float(r[metric+'_hi'])*100
            ax.bar(i,p,color=colors[c],alpha=.95 if k=='AI' else .55);ax.errorbar(i,p,yerr=[[p-lo],[hi-p]],fmt='none',ecolor='#222',capsize=2,lw=.8)
        ax.set_xticks(range(6),labels,rotation=35,ha='right');ax.set_ylim(0,105);ax.set_title(title);ax.set_ylabel('Assigned main episodes (%)');ax.grid(axis='y',alpha=.15)
    save(fig,'main_outcomes')
    categories=['Correct','One payment; recomputed','Multiple payments','One payment; no delivery','No settlement','Pending','Other observed state'];palette=['#26866a','#8ac9bc','#cb6159','#dfab5a','#718096','#a885be','#aaaaaa'];rows=read('failure_categories')
    fig,ax=plt.subplots(figsize=(8,3.5));bottom=np.zeros(6)
    for name,color in zip(categories,palette):
        values=np.array([sum(int(r['n']) for r in rows if (r['configuration'],r['controller'])==(c,k) and r['displayCategory']==name) for c,k in arms])
        if not values.sum():continue
        ax.barh(range(6),values,left=bottom,label=name,color=color,height=.7)
        for i,v in enumerate(values):
            if v>=18:ax.text(bottom[i]+v/2,i,str(v),ha='center',va='center',fontsize=8,color='white' if color in ['#26866a','#cb6159','#718096'] else '#111')
        bottom+=values
    assert all(bottom==480);ax.set_yticks(range(6),labels);ax.invert_yaxis();ax.set_xlim(0,480);ax.set_xlabel('Assigned main episodes (480 per arm)');ax.legend(ncol=3,loc='lower center',bbox_to_anchor=(.5,1.02),frameon=False);save(fig,'failure_decomposition')
    conditions=['normal','receipt_transport_loss','settlement_response_loss','api_crash_after_settlement','delivery_response_loss','facilitator_restart','concurrent_same','concurrent_distinct'];names=['Normal','Receipt RPC loss','Settlement reply loss','API crash','Delivery reply loss','Facilitator crash','Shared authorization','Distinct authorizations']
    rows=read('main_conditions');d={(r['configuration'],r['controller'],r['condition']):r for r in rows};matrix=np.array([[float(d[c,k,f]['correct_rate'])*100 for c,k in arms] for f in conditions]);fig,ax=plt.subplots(figsize=(5,4));im=ax.imshow(matrix,vmin=0,vmax=100,cmap='YlGnBu',aspect='auto')
    for y in range(8):
        for x in range(6):ax.text(x,y,f'{matrix[y,x]:.1f}',ha='center',va='center',fontsize=7,color='white' if matrix[y,x]>65 else '#111')
    ax.set_yticks(range(8),names);ax.set_xticks(range(6),labels,rotation=35,ha='right');ax.set_title('Primary correctness; 60 assigned episodes/cell');fig.colorbar(im,ax=ax,label='Correct (%)',shrink=.8);save(fig,'fault_matrix')
    blocks=read('main_blocks');d={(int(r['blockIndex']),r['configuration'],r['controller']):float(r['correct_rate']) for r in blocks};lat=read('latency');fig,axes=plt.subplots(1,2,figsize=(8,3))
    for c in ['B0','B1','B2']:axes[0].plot(range(1,6),[100*(d[b,c,'AI']-d[b,c,'deterministic']) for b in range(5)],'o-',label=c,color=colors[c])
    axes[0].axhline(0,color='#555',lw=.6);axes[0].set_xticks(range(1,6));axes[0].set_xlabel('Experimental block');axes[0].set_ylabel('AI - fixed correctness (pp)');axes[0].legend(ncol=3);axes[0].grid(alpha=.15)
    for i,(c,k) in enumerate(arms):
        r=next(x for x in lat if (x['configuration'],x['controller'],x['subset'])==(c,k,'observed'));p=float(r['median']);axes[1].errorbar(i,p,yerr=[[p-float(r['q25'])],[float(r['q75'])-p]],fmt='o' if k=='AI' else 's',color=colors[c],capsize=3);axes[1].annotate(r['n'],(i,p),xytext=(0,7),textcoords='offset points',ha='center',fontsize=7)
    axes[1].set_yscale('log');axes[1].set_xticks(range(6),labels,rotation=35,ha='right');axes[1].set_ylabel('Recorded controller-end latency (seconds)');axes[1].set_title('Median and IQR; labels = observed n');save(fig,'blocks_latency')
    # Small-n uncertainty is visible at every concurrency setting.
    stress=read('stress_cells');fig,axes=plt.subplots(1,2,figsize=(8.4,3.2))
    for ax,asset in zip(axes,['USDC','WETH']):
        for index,(c,k) in enumerate(arms):
            rs=[next(r for r in stress if (r['assetId'],r['configuration'],r['controller'],int(r['concurrency']))==(asset,c,k,q)) for q in [8,16,32]];p=np.array([float(r['correct_rate'])*100 for r in rs]);lo=np.array([float(r['correct_lo'])*100 for r in rs]);hi=np.array([float(r['correct_hi'])*100 for r in rs]);xs=np.array([8,16,32])+(index-2.5)*.38
            ax.errorbar(xs,p,yerr=[p-lo,hi-p],marker='s' if k=='deterministic' else 'o',mfc='white' if k=='deterministic' else colors[c],linestyle='--' if k=='deterministic' else '-',color=colors[c],lw=.8,capsize=2,markersize=4,label=labels[index])
        ax.set_xticks([8,16,32]);ax.set_ylim(-4,104);ax.set_title(asset+'; n=5 bursts per point');ax.set_xlabel('Assigned initial concurrency');ax.set_ylabel('Correct bursts (%), conditional Wilson 95%');ax.grid(alpha=.15)
    axes[1].legend(loc='center left',bbox_to_anchor=(1,.5));save(fig,'stress_correctness')
    gas=read('payment_gas_regimes');fig,axes=plt.subplots(1,2,figsize=(8.4,3))
    for ax,asset in zip(axes,['USDC','WETH']):
        for i,(c,k) in enumerate(arms):
            rs=sorted([r for r in gas if (r['assetId'],r['configuration'],r['controller'])==(asset,c,k)],key=lambda r:r['regime']);ax.plot([r['regime'] for r in rs],[float(r['payment_cost_wei_mean'])/1e9 for r in rs],marker='s' if k=='deterministic' else 'o',linestyle='--' if k=='deterministic' else '-',color=colors[c],label=labels[i])
        ax.set_yscale('symlog',linthresh=.01);ax.set_title(asset+'; actual payment gas');ax.set_xlabel('Operational regime');ax.set_ylabel('Mean gas cost per episode (test Gwei)');ax.grid(alpha=.15)
    axes[1].legend(loc='center left',bbox_to_anchor=(1,.5));save(fig,'actual_cost_regimes')
    exposure=read('fault_exposure');fig,axes=plt.subplots(1,2,figsize=(8,4))
    for ax,column,title in [(axes[0],'not_reached_n','Assigned fault not reached'),(axes[1],'interrupted_n','Interrupted episodes')]:
        matrix=np.array([[int(next(r for r in exposure if (r['configuration'],r['controller'],r['condition'])==(c,k,f))[column]) for c,k in arms] for f in conditions]);im=ax.imshow(matrix,cmap='Oranges',vmin=0,aspect='auto')
        for y in range(8):
            for x in range(6):ax.text(x,y,str(matrix[y,x]),ha='center',va='center',fontsize=8)
        ax.set_xticks(range(6),labels,rotation=40,ha='right');ax.set_yticks(range(8),names);ax.set_title(title)
    save(fig,'fault_exposure')
    selection=read('matched_vs_unmatched');fig,axes=plt.subplots(1,2,figsize=(8,3.4))
    for ax,kind,title in [(axes[0],'controller','Controller-pair matching'),(axes[1],'configuration','Configuration-triplet matching')]:
        for offset,subset,color in [(-.18,'matched','#277da1'),(.18,'unmatched','#d79b37')]:
            rs=[next(r for r in selection if (r['matching'],r['selection'],r['configuration'],r['controller'])==(kind,subset,c,k)) for c,k in arms];values=[100*float(r['correct_rate']) for r in rs];ax.bar(np.arange(6)+offset,values,width=.35,label=subset,color=color)
            for i,r in enumerate(rs):ax.text(i+offset,values[i]+2,r['n'],ha='center',va='bottom',fontsize=6,rotation=90)
        ax.set_xticks(range(6),labels,rotation=40,ha='right');ax.set_ylim(0,123);ax.set_title(title);ax.set_ylabel('Correct episodes (%); labels = subset n');ax.legend(frameon=False)
    save(fig,'matching_selection')
    origins=read('duplicate_origins');fig,ax=plt.subplots(figsize=(7,3.3));bottom=np.zeros(6)
    for origin,label,color in [('initial_workload','Initial assigned authorizations','#718096'),('controller_fresh','Recovery-generated authorizations','#d79b37'),('mixed','Both origins','#8b65aa'),('unknown','Unlogged action origin','#aaaaaa')]:
        values=np.array([sum(int(r['n']) for r in origins if (r['configuration'],r['controller'],r['duplicateOrigin'])==(c,k,origin)) for c,k in arms]);ax.bar(range(6),values,bottom=bottom,label=label,color=color)
        for i,v in enumerate(values):
            if v:ax.text(i,bottom[i]+v/2,str(v),ha='center',va='center',fontsize=8)
        bottom+=values
    ax.set_xticks(range(6),labels,rotation=35,ha='right');ax.set_ylabel('Main episodes with excess successful debit');ax.legend(ncol=2,loc='lower center',bbox_to_anchor=(.5,1.02),frameon=False);save(fig,'duplicate_authorization_origins')
    horizons=read('completion_horizons');fig,ax=plt.subplots(figsize=(7,3.5))
    for i,(c,k) in enumerate(arms):
        rs=sorted([r for r in horizons if (r['configuration'],r['controller'])==(c,k)],key=lambda r:float(r['seconds']));x=[float(r['seconds']) for r in rs];lo=[100*float(r['lower_fraction']) for r in rs];hi=[100*float(r['upper_fraction']) for r in rs];ax.plot(x,lo,marker='o' if k=='AI' else 's',linestyle='-' if k=='AI' else '--',color=colors[c],label=labels[i]);ax.fill_between(x,lo,hi,color=colors[c],alpha=.12)
    ax.set_xlim(0,300);ax.set_ylim(0,105);ax.set_xlabel('Recorded controller-end horizon (seconds)');ax.set_ylabel('All assigned episodes finally correct (%)');ax.set_title('Controller-end completion proxy; bands bound missing latency');ax.legend(ncol=3,frameon=False);ax.grid(alpha=.15);save(fig,'completion_horizons')
    effects=read('stratified_effects');fig,axes=plt.subplots(1,2,figsize=(8,4))
    for ax,controller in zip(axes,['deterministic','AI']):
        for asset,offset,marker in [('USDC',-.1,'o'),('WETH',.1,'s')]:
            rs=[next(r for r in effects if (r['factor'],r['controller'],r['assetId'],r['level'],r['first'],r['second'])==('condition',controller,asset,f,'B2','B1')) for f in conditions];ax.plot([100*float(r['difference']) for r in rs],np.arange(8)+offset,marker,linestyle='none',label=asset)
        ax.axvline(0,color='#777',lw=.7);ax.set_yticks(range(8),names);ax.invert_yaxis();ax.set_xlim(-5,105);ax.set_title('Fixed controller' if controller=='deterministic' else 'AI controller');ax.set_xlabel('Unmatched B2 - B1 correctness (pp)');ax.legend(frameon=False);ax.grid(axis='x',alpha=.15)
    save(fig,'condition_effects')
    timeline=read('collection_timeline');ranks={c:i for i,c in enumerate(['R1','R2','R3','R4','R5'])};fig,ax=plt.subplots(figsize=(8,2.8))
    for c in ranks:
        rs=[r for r in timeline if r['cohort']=='main' and r['regime']==c];ax.scatter([int(r['record_order']) for r in rs],[ranks[c]]*len(rs),s=3,label=c)
    ax.set_yticks(range(5),list(ranks));ax.set_xlabel('Actual journal record order (including calibration)');ax.set_ylabel('Source/provider/fee regime');ax.set_title('Recorded collection regimes; interrupted records may be reconciled later');save(fig,'operational_timeline')
    (out/'figure_sources.json').write_text(json.dumps({'main_outcomes':['main_arms.csv'],'failure_decomposition':['failure_categories.csv'],'fault_matrix':['main_conditions.csv'],'blocks_latency':['main_blocks.csv','latency.csv'],'stress_correctness':['stress_cells.csv'],'actual_cost_regimes':['payment_gas_regimes.csv'],'fault_exposure':['fault_exposure.csv'],'matching_selection':['matched_vs_unmatched.csv'],'duplicate_authorization_origins':['duplicate_origins.csv'],'completion_horizons':['completion_horizons.csv'],'condition_effects':['stratified_effects.csv'],'operational_timeline':['collection_timeline.csv']},indent=2)+'\n')
    print('Generated 12 PDF/PNG figure pairs')

"""Generate the critique response and analytical narrative from saved numerical tables."""
import collections,csv,json,pathlib


import argparse,collections,csv,datetime,hashlib,itertools,json,pathlib,platform,statistics,subprocess,sys,zipfile
from decimal import Decimal

BASE=pathlib.Path(__file__).resolve().parent
ARMS=[(c,k) for c in ['B0','B1','B2'] for k in ['deterministic','AI']]
FACTORS=['assetId','price','condition','concurrency','blockIndex','rep']
REGIME=['collectorSourceSha256','primaryRpcProviderRegime','paymentEpisodeFeeCapWei']
CONDITIONS=['normal','receipt_transport_loss','settlement_response_loss','api_crash_after_settlement','delivery_response_loss','facilitator_restart','concurrent_same','concurrent_distinct']
FAULT={'receipt_transport_loss':'receipt_rpc_socket_destroyed','settlement_response_loss':'settlement_response_socket_destroyed','api_crash_after_settlement':'api_process_exit_after_settlement','delivery_response_loss':'delivery_response_socket_destroyed','facilitator_restart':'facilitator_exit_after_pending','concurrent_same':'concurrent_same_dispatched','concurrent_distinct':'concurrent_distinct_dispatched'}

def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def grouped(rows,keys):
    result=collections.defaultdict(list)
    for row in rows:result[tuple(row[k] for k in keys)].append(row)
    return sorted(result.items(),key=lambda x:tuple(str(v) for v in x[0]))

def utc(s):return datetime.datetime.fromisoformat(s.replace('Z','+00:00'))
def armkey(r):return r['configuration'],r['controller']
def stratum(r,keys):return dict(zip(keys,r))
def cat(n):return '0' if n==0 else '1' if n==1 else '2+'
def state(r):return f"U{cat(r['pendingTransactions'])}/P{cat(r['payments'])}/S{cat(r['serviceExecutions'])}/D{cat(r['validResponses'])}"

class Raw:
    def __init__(self,release):
        self.archive=zipfile.ZipFile(release/'reproducibility.zip')
        self.manifest={r['path']:r for r in json.loads((release/'reproducibility-manifest.json').read_text())}
        self.inputs={}
    def bytes(self,name):
        b=self.archive.read('reproducibility/'+name);h=hashlib.sha256(b).hexdigest()
        assert h==self.manifest[name]['sha256'],name
        self.inputs[name]={'sha256':h,'bytes':len(b)};return b
    def obj(self,name):return json.loads(self.bytes(name))
    def rows(self,name):return [json.loads(x) for x in self.bytes(name).decode().splitlines() if x.strip()]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    default=BASE.parent/'data/recovery'
    parser.add_argument('--data-dir',type=pathlib.Path,default=default,help='Directory containing SHA256.json, data/ and reproducibility.zip')
    parser.add_argument('--output',type=pathlib.Path,help='Fresh output directory; default is a new timestamped runs/ directory')
    parser.add_argument('--compare-to',type=pathlib.Path)
    parser.add_argument('--no-figures',action='store_true')
    args=parser.parse_args();release=args.data_dir.resolve();out=(args.output or BASE/'runs'/datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')).resolve()
    if not (release/'SHA256.json').is_file():raise SystemExit('Dataset not found. See README.md for release asset download instructions.')
    if out.exists():raise SystemExit('Output already exists; choose a fresh --output directory to preserve previous results.')
    out.mkdir(parents=True);tables=out/'tables';tables.mkdir()
    def save(name,rows):
        rows=list(rows);keys=list(dict.fromkeys(k for r in rows for k in r))
        with (tables/(name+'.csv')).open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
        return rows
    def js(name,value):(out/name).write_text(json.dumps(value,indent=2,sort_keys=True,allow_nan=False)+'\n',encoding='utf-8')
    def read(name):
        with (release/'data'/(name+'.csv')).open(encoding='utf-8',newline='') as f:return list(csv.DictReader(f))
    self_check()
    manifest=json.loads((release/'SHA256.json').read_text())
    for name,h in manifest.items():assert digest(release/name)==h,'Release hash mismatch: '+name
    raw=Raw(release);plan=raw.obj('approved-plan.json');assets=json.loads((release/'assets.json').read_text())
    trials=read('trials');byid={r['id']:r for r in trials};assert len(trials)==len(byid)==3156
    booleans=['interrupted','correct','duplicateCharge','paidNoValidResponse','unpaidExecution','unpaidDelivery','faultReached']
    integers=['blockIndex','rep','concurrency','maxAuthorizations','modelSteps','payments','revertedTransactions','pendingTransactions','serviceExecutions','validResponses','gasUsed','gasCostWei']
    for r in trials:
        for k in booleans:assert r[k] in {'True','False'};r[k]=r[k]=='True'
        for k in integers:r[k]=int(r[k]) if r[k] else None
        r['latencySeconds']=float(r['latencyMs'])/1000 if r['latencyMs'] else None
        r['buyerSuccess']=r['pendingTransactions']==0 and r['payments']==1 and r['validResponses']>=1
        r['duplicateComputation']=r['serviceExecutions']>1
        r['state']=state(r);r['wrongTermPayments']=0
        assert r['correct']==(r['pendingTransactions']==0 and r['payments']==1 and r['serviceExecutions']==1 and r['validResponses']>=1)
    mainrows=[r for r in trials if r['cohort']=='main'];assert len(mainrows)==2880
    assert {r['id'] for r in plan['taskSpecs']}==set(byid)
    for a in plan['taskSpecs']:
        for k in FACTORS+['cohort','configuration','controller']:
            if k in a:assert str(a[k])==str(byid[a['id']][k]),(a['id'],k)
    regimes={key:'R'+str(i+1) for i,key in enumerate(dict.fromkeys(tuple(r[k] for k in REGIME) for r in mainrows))}
    for r in trials:r['regime']=regimes.get(tuple(r[k] for k in REGIME),'pilot')
    decisions=raw.rows('decisions.jsonl');authorizations=raw.rows('authorizations.jsonl');client=raw.rows('client.jsonl');service=raw.rows('service.jsonl');faults=raw.rows('faults.jsonl');signed=raw.rows('transactions.jsonl');ledger=raw.obj('ledger-evidence.json');inference=read('inference_metrics')
    def index(rows,key='purchaseId'):
        result=collections.defaultdict(list)
        for r in rows:result[r.get(key)].append(r)
        return result
    ds=index(decisions);auth=index(authorizations);cl=index(client);sv=index(service);fl=index(faults);inf=index(inference)
    tx=index(ledger,'purchase');registered={r['authorizationKey']:r for r in authorizations}
    signed_byhash={r['hash']:r for r in signed if r['event']=='signed_before_broadcast'}
    assert len(signed_byhash)==len(ledger)==10257
    # Reconstruct expected service profiles from the small independently sourced raw blocks.
    profiles={}
    for height in sorted({r['height'] for r in trials}):
        source=raw.obj('independent-source/block-'+height+'.json');block=source['block'];receipts=source['receipts'];bt=block['transactions']
        assert len(bt)==len(receipts) and {t['hash'] for t in bt}=={x['transactionHash'] for x in receipts}
        profiles[int(height)]={'chainId':11155111,'blockNumber':int(block['number'],16),'blockHash':block['hash'],'parentHash':block['parentHash'],'timestampUnix':int(block['timestamp'],16),'transactionCount':len(bt),'successfulTransactions':sum(int(x['status'],16)==1 for x in receipts),'revertedTransactions':sum(int(x['status'],16)==0 for x in receipts),'contractInputTransactions':sum(t['input']!='0x' for t in bt),'uniqueSenders':len({t['from'].lower() for t in bt}),'headerGasUsed':str(int(block['gasUsed'],16)),'transactionGasCharged':str(sum(int(x['gasUsed'],16) for x in receipts)),'gasLimit':str(int(block['gasLimit'],16)),'transactionGasFeeWei':str(sum(int(x['gasUsed'],16)*int(x['effectiveGasPrice'],16) for x in receipts)),'blobFeeWei':str(sum(int(x['blobGasUsed'],16)*int(x['blobGasPrice'],16) for x in receipts if x.get('blobGasUsed') and x.get('blobGasPrice'))),'transactionValueWei':str(sum(int(t['value'],16) for t in bt)),'receiptsRoot':block['receiptsRoot']}
    origin_rows=[];payment_rows=[];episode_rows=[];exposure_detail=[];step_rows=[];wrong_terms=[];validation_checks=0
    for r in trials:
        ident=r['id'];d=sorted(ds[ident],key=lambda x:x['step']);a=auth[ident];origins={};previous=0
        delivered_before=False;fresh_after_valid=0;accepted_retry=0
        for decision in d:
            total=decision['authorizations'];assert previous<=total<=len(a)
            is_fresh=decision['choice'].get('tool')=='pay_fresh'
            fresh_after_valid+=is_fresh and delivered_before
            accepted_retry+=decision['choice'].get('tool')=='retry_original' and not decision['result'].get('rejected')
            step_rows.append({'id':ident,'cohort':r['cohort'],'configuration':r['configuration'],'controller':r['controller'],'condition':r['condition'],'step':decision['step'],'tool':decision['choice'].get('tool'),'rejected':bool(decision['result'].get('rejected')),'rejectionReason':decision['result'].get('reason') if decision['result'].get('rejected') else None,'validResultBefore':delivered_before,'validResultAfter':decision['validResultReceived'],'authorizationsBefore':previous,'authorizationsAfter':total,'freshAfterValid':is_fresh and delivered_before})
            label={'purchase':'initial_workload','pay_fresh':'controller_fresh'}.get(decision['choice'].get('tool'),'other_recorded_action')
            for item in a[previous:total]:origins[item['authorizationKey']]=(label,decision['step'],decision['choice'].get('tool'))
            previous=total
            delivered_before=decision['validResultReceived']
        for item in a:
            label,step,tool=origins.get(item['authorizationKey'],('unknown_unlogged_action',None,None))
            origin_rows.append({'id':ident,'cohort':r['cohort'],'configuration':r['configuration'],'controller':r['controller'],'authorizationKey':item['authorizationKey'],'createdUtc':item['utc'],'origin':label,'step':step,'tool':tool})
        payment=sorted([x for x in tx[ident] if x['kind'].startswith('payment:')],key=lambda x:x['tx']['nonce'] if isinstance(x['tx']['nonce'],int) else int(x['tx']['nonce'],16))
        successful=[];origin_counts=collections.Counter()
        for x in payment:
            key=x['kind'][len('payment:'):];payload=registered[key]['payload'];accepted=payload['accepted'];receipt=x['receipt'];status=int(receipt['status'],16)
            term_ok=(accepted['asset'].lower()==assets[r['assetId']]['address'].lower() and accepted['amount']==r['price'] and accepted['payTo'].lower()==plan['recipient'].lower() and accepted['network']=='eip155:11155111')
            # Independently inspect actual ERC20 Transfer logs, including wrong terms.
            transfers=[z for z in receipt['logs'] if len(z.get('topics',[]))==3 and z['topics'][0].lower()=='0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef' and '0x'+z['topics'][1][-40:].lower()==plan['wallet'].lower()]
            good=[z for z in transfers if z['address'].lower()==assets[r['assetId']]['address'].lower() and '0x'+z['topics'][2][-40:].lower()==plan['recipient'].lower() and int(z['data'],16)==int(r['price'])]
            if status==1 and (not term_ok or len(good)!=1 or len(transfers)!=1):wrong_terms.append({'id':ident,'hash':x['hash'],'term_ok':term_ok,'exact_transfers':len(good),'wallet_transfer_logs':len(transfers)})
            assert status in {0,1};validation_checks+=1
            origin=origins.get(key,('unknown_unlogged_action',None,None))[0]
            if status==1:
                duplicate_rank=len(successful);successful.append(x);origin_counts[origin]+=1
            else:duplicate_rank=None
            payment_rows.append({'id':ident,'cohort':r['cohort'],'configuration':r['configuration'],'controller':r['controller'],'assetId':r['assetId'],'price':r['price'],'hash':x['hash'],'nonce':int(x['tx']['nonce'],16),'authorizationKey':key,'authorizationOrigin':origin,'success':status==1,'excessDebit':status==1 and duplicate_rank>0,'signedUtc':signed_byhash[x['hash']]['utc'],'gasCostWei':str(int(receipt['gasUsed'],16)*int(receipt['effectiveGasPrice'],16))})
        assert len(successful)==r['payments'];assert len({x['kind'] for x in successful})==len(successful),'same authorization successfully reused'
        execution=[x for x in sv[ident] if x['event']=='execution']
        for x in execution:assert x['body']['profile']==profiles[int(r['height'])]
        valid=[]
        for x in cl[ident]:
            if x.get('event')=='response' and x.get('httpStatus')==200:
                body=json.loads(x['body']);assert body['purchaseId']==ident and body['profile']==profiles[int(r['height'])];valid.append(x)
        assert len(execution)==r['serviceExecutions'] and len(valid)==r['validResponses']
        assert r['faultReached']==(r['condition']=='normal' or any(x['event']==FAULT[r['condition']] for x in fl[ident]))
        last=d[-1] if d else None;errors=[x for x in inf[ident] if x['error']]
        terminal=('interrupted' if r['interrupted'] else 'inference_error' if errors else 'finish' if last and last['result'].get('finished') else 'abort' if last and last['result'].get('aborted') else 'decision_budget_exhausted' if r['modelSteps']==8 else 'other_recorded_stop')
        path=' > '.join(x['choice'].get('tool','missing') for x in d)
        extra=collections.Counter(x['authorizationOrigin'] for x in payment_rows[-len(payment):] if x['id']==ident and x['excessDebit']) if payment else collections.Counter()
        origin_class=('none' if r['payments']<=1 else 'unknown' if any(k not in {'initial_workload','controller_fresh'} for k in extra) else 'mixed' if len(extra)>1 else next(iter(extra)))
        offers=[x for x in cl[ident] if x.get('event')=='offer'];anchor=min((utc(x['utc']) for x in offers),default=None)
        first_valid=min((utc(x['utc']) for x in valid),default=None)
        post_offer=(first_valid-anchor).total_seconds() if anchor and first_valid else None
        if post_offer is not None:assert post_offer>=0
        not_reached_reason=('normal_control' if r['condition']=='normal' else 'reached' if r['faultReached'] else 'no_recorded_purchase_action' if not any(x['choice'].get('tool')=='purchase' for x in d) else 'purchase_action_recorded_without_target_event')
        flags={'noSettlement':r['payments']==0,'multipleSettlements':r['payments']>1,'noLoggedExecution':r['serviceExecutions']==0,'multipleLoggedExecutions':r['serviceExecutions']>1,'noValidDelivery':r['validResponses']==0,'pending':r['pendingTransactions']>0}
        derived={k:r[k] for k in ['id','cohort','configuration','controller',*FACTORS,'regime','utc','correct','buyerSuccess','state','payments','serviceExecutions','validResponses','pendingTransactions','interrupted','faultReached','latencySeconds']}
        derived.update(flags,terminal=terminal,lastTool=last['choice'].get('tool') if last else None,recordedDecisionCount=len(d),recordedPath=path,rejectedActions=sum(bool(x['result'].get('rejected')) for x in d),freshActions=sum(x['choice'].get('tool')=='pay_fresh' for x in d),registeredAuthorizations=len(a),initialSuccessfulDebits=origin_counts['initial_workload'],freshSuccessfulDebits=origin_counts['controller_fresh'],unknownSuccessfulDebits=sum(v for k,v in origin_counts.items() if k not in {'initial_workload','controller_fresh'}),excessInitialDebits=extra['initial_workload'],excessFreshDebits=extra['controller_fresh'],excessUnknownDebits=sum(v for k,v in extra.items() if k not in {'initial_workload','controller_fresh'}),duplicateOrigin=origin_class,postOfferValidSeconds=post_offer,nonExposureRecord=not_reached_reason,inferenceErrors=len(errors))
        derived['displayCategory']=('Correct' if r['correct'] else 'Pending' if r['pendingTransactions'] else 'No settlement' if r['payments']==0 else 'Multiple payments' if r['payments']>1 else 'One payment; no delivery' if r['validResponses']==0 else 'One payment; recomputed' if r['serviceExecutions']>1 else 'Other observed state')
        derived.update(freshActionsAfterValid=fresh_after_valid,acceptedOriginalRetries=accepted_retry,purchaseActions=sum(x['choice'].get('tool')=='purchase' for x in d))
        episode_rows.append(derived);exposure_detail.append({k:derived[k] for k in ['id','cohort','configuration','controller','condition','faultReached','interrupted','pendingTransactions','correct','nonExposureRecord','terminal','recordedDecisionCount']})
        validation_checks+=3
    assert not wrong_terms,'Unexpected transfer terms: investigate before analysis'
    assert sum(x['success'] for x in payment_rows)==sum(r['payments'] for r in trials)
    derived_byid={r['id']:r for r in episode_rows};m=[r for r in episode_rows if r['cohort']=='main']
    save('episode_outcomes',episode_rows);save('authorization_origins',origin_rows);save('payment_origins',payment_rows);save('fault_exposure_episodes',exposure_detail);save('decision_steps',step_rows)
    metrics=['correct','buyerSuccess','duplicateCharge','duplicateComputation','paidNoValidResponse','unpaidExecution','unpaidDelivery']
    def summary(g):
        result={'n':len(g),'interrupted_n':sum(r['interrupted'] for r in g),'not_reached_n':sum(not r['faultReached'] for r in g),'pending_n':sum(r['pendingTransactions']>0 for r in g)}
        for metric in metrics:
            k=sum(r[metric] for r in g);lo,hi=wilson(k,len(g));result.update({metric+'_n':k,metric+'_rate':k/len(g),metric+'_lo':lo,metric+'_hi':hi})
        return result
    def summaries(name,rows,keys):return save(name,[{**stratum(key,keys),**summary(g)} for key,g in grouped(rows,keys)])
    arms=summaries('main_arms',mainrows,['configuration','controller'])
    summaries('main_condition_asset_price',mainrows,['configuration','controller','condition','assetId','price'])
    conditions=summaries('main_conditions',mainrows,['configuration','controller','condition'])
    blocks=summaries('main_blocks',mainrows,['blockIndex','configuration','controller'])
    summaries('main_regimes',mainrows,['regime','configuration','controller'])
    summaries('main_uninterrupted',[r for r in mainrows if not r['interrupted']],['configuration','controller'])
    for cohort in ['pilot','stress']:summaries(cohort+'_arms',[r for r in trials if r['cohort']==cohort],['configuration','controller'])
    states=save('exclusive_states',[{**stratum(key,['configuration','controller','state']),'n':len(g),'correct_n':sum(r['correct'] for r in g),'buyerSuccess_n':sum(r['buyerSuccess'] for r in g)} for key,g in grouped(m,['configuration','controller','state'])])
    save('failure_categories',[{**stratum(key,['configuration','controller','displayCategory']),'n':len(g)} for key,g in grouped(m,['configuration','controller','displayCategory'])])
    save('terminal_states',[{**stratum(key,['configuration','controller','terminal']),'n':len(g),'incorrect_n':sum(not r['correct'] for r in g)} for key,g in grouped(m,['configuration','controller','terminal'])])
    save('failure_flags',[{**stratum(key,['configuration','controller']),'flag':flag,'n':sum(r[flag] for r in g),'denominator':len(g)} for key,g in grouped(m,['configuration','controller']) for flag in ['noSettlement','multipleSettlements','noLoggedExecution','multipleLoggedExecutions','noValidDelivery','pending']])
    save('B2_AI_failures',[r for r in m if r['configuration']=='B2' and r['controller']=='AI' and not r['correct']])
    save('normal_AI_failures',[r for r in m if r['controller']=='AI' and r['condition']=='normal' and not r['correct']])
    exposure=save('fault_exposure',[{**stratum(key,['configuration','controller','condition']),'assigned_n':len(g),'reached_n':sum(r['faultReached'] for r in g),'not_reached_n':sum(not r['faultReached'] for r in g),'interrupted_n':sum(r['interrupted'] for r in g),'unresolved_n':sum(r['pendingTransactions']>0 for r in g),'resolved_n':sum(r['pendingTransactions']==0 for r in g),'correct_n':sum(r['correct'] for r in g),'correct_reached_n':sum(r['correct'] and r['faultReached'] for r in g)} for key,g in grouped(mainrows,['configuration','controller','condition'])])
    save('fault_non_exposure_records',[{**stratum(key,['configuration','controller','condition','nonExposureRecord','terminal']),'n':len(g)} for key,g in grouped([r for r in m if not r['faultReached']],['configuration','controller','condition','nonExposureRecord','terminal'])])
    paths=save('controller_paths',[{**stratum(key,['configuration','controller','condition','recordedPath']),'n':len(g),'correct_n':sum(r['correct'] for r in g),'duplicate_n':sum(r['payments']>1 for r in g),'fresh_actions':sum(r['freshActions'] for r in g)} for key,g in grouped(m,['configuration','controller','condition','recordedPath'])])
    save('duplicate_origins',[{**stratum(key,['configuration','controller','duplicateOrigin']),'n':len(g),'excess_initial_debits':sum(r['excessInitialDebits'] for r in g),'excess_fresh_debits':sum(r['excessFreshDebits'] for r in g),'excess_unknown_debits':sum(r['excessUnknownDebits'] for r in g)} for key,g in grouped(m,['configuration','controller','duplicateOrigin'])])
    save('controller_action_summary',[{**stratum(key,['configuration','controller']),'n':len(g),'fresh_actions':sum(r['freshActions'] for r in g),'fresh_actions_after_valid':sum(r['freshActionsAfterValid'] for r in g),'generated_authorizations':sum(r['registeredAuthorizations'] for r in g),'fresh_successful_debits':sum(r['freshSuccessfulDebits'] for r in g),'rejected_actions':sum(r['rejectedActions'] for r in g)} for key,g in grouped(m,['configuration','controller'])])
    save('normal_controller_behavior',[{**stratum(key,['configuration','controller']),'n':len(g),'correct_n':sum(r['correct'] for r in g),'no_settlement_n':sum(r['payments']==0 for r in g),'duplicate_debit_n':sum(r['payments']>1 for r in g),'fresh_actions_after_valid':sum(r['freshActionsAfterValid'] for r in g),'episodes_fresh_after_valid':sum(r['freshActionsAfterValid']>0 for r in g)} for key,g in grouped([r for r in m if r['condition']=='normal'],['configuration','controller'])])
    # Strict pairs/triplets are recomputed; no supplied membership flags are trusted.
    memberships=[];contrasts=[];strict_sets={};retention=[];matching_exclusions=[]
    for policy,source_match,uninterrupted in [('strict_resolved',True,False),('strict_uninterrupted',True,True),('startup_collapsed',False,False)]:
        regime_keys=REGIME if source_match else REGIME[1:]
        cp=collections.defaultdict(list);ct=collections.defaultdict(list)
        for key,g in grouped(mainrows,FACTORS+regime_keys+['configuration']):
            d={r['controller']:r for r in g};assert len(d)==len(g)
            if set(d)=={'AI','deterministic'} and (not uninterrupted or not any(x['interrupted'] for x in g)):cp[g[0]['configuration']].append((d['AI'],d['deterministic']))
        for key,g in grouped(mainrows,FACTORS+regime_keys+['controller']):
            d={r['configuration']:r for r in g};assert len(d)==len(g)
            if set(d)=={'B0','B1','B2'} and (not uninterrupted or not any(x['interrupted'] for x in g)):ct[g[0]['controller']].append(d)
        family=[]
        for name,kind,fixed,first,second,pairs in [(c+' AI - deterministic','controller',c,'AI','deterministic',cp[c]) for c in ['B0','B1','B2']]+[(controller+' '+a+' - '+b,'configuration',controller,a,b,[(d[a],d[b]) for d in ct[controller]]) for controller in ['AI','deterministic'] for a,b in [('B1','B0'),('B2','B1'),('B2','B0')]]:
            n=len(pairs);fo=sum(x['correct'] and not y['correct'] for x,y in pairs);so=sum(y['correct'] and not x['correct'] for x,y in pairs)
            family.append({'policy':policy,'contrast':name,'kind':kind,'fixed':fixed,'matched_n':n,'first_correct':sum(x['correct'] for x,y in pairs),'second_correct':sum(y['correct'] for x,y in pairs),'difference':sum(int(x['correct'])-int(y['correct']) for x,y in pairs)/n,'first_only_correct':fo,'second_only_correct':so,'exact_p':mcnemar_exact(fo,so)})
            memberships.extend({'policy':policy,'contrast':name,'first_id':x['id'],'second_id':y['id']} for x,y in pairs)
        for item,pvalue in zip(family,holm([x['exact_p'] for x in family])):item['holm_nine_p']=pvalue
        contrasts.extend(family)
        if policy=='strict_resolved':
            strict_sets['controller']={r['id'] for pairs in cp.values() for x,y in pairs for r in [x,y]}
            strict_sets['configuration']={r['id'] for groups in ct.values() for d in groups for r in d.values()}
            strict_triplets=ct
            retention=[{'set':'controller_pairs','potential_n':1440,'retained_n':sum(len(x) for x in cp.values())},{'set':'configuration_triplets','potential_n':960,'retained_n':sum(len(x) for x in ct.values())}]
    assert len(strict_sets['controller'])==2212 and len(strict_sets['configuration'])==1920
    save('matched_comparisons',contrasts);save('matched_membership',memberships);save('matching_retention',retention)
    selection=[];factor_selection=[]
    for kind,ids in strict_sets.items():
        for r in mainrows:r['selection']='matched' if r['id'] in ids else 'unmatched'
        selection.extend({'matching':kind,**stratum(key,['selection','configuration','controller']),**summary(g)} for key,g in grouped(mainrows,['selection','configuration','controller']))
        for factor in ['condition','assetId','price','blockIndex','regime']:
            factor_selection.extend({'matching':kind,'factor':factor,'level':key[-1],**stratum(key[:-1],['selection','configuration','controller']),'n':len(g),'correct_n':sum(r['correct'] for r in g),'correct_rate':sum(r['correct'] for r in g)/len(g)} for key,g in grouped(mainrows,['selection','configuration','controller',factor]))
        for key,g in grouped(mainrows,FACTORS+(['configuration'] if kind=='controller' else ['controller'])):
            mismatches=[k for k in REGIME if len({r[k] for r in g})>1]
            matching_exclusions.append({'matching':kind,'slot':'|'.join(map(str,key)),'n':len(g),'retained':all(r['id'] in ids for r in g),'source_mismatch':REGIME[0] in mismatches,'provider_mismatch':REGIME[1] in mismatches,'fee_mismatch':REGIME[2] in mismatches})
    save('matched_vs_unmatched',selection);save('matching_factor_composition',factor_selection);save('matching_exclusion_slots',matching_exclusions)
    transitions=[];component_changes=[]
    for controller,groups in strict_triplets.items():
        for first,second in [('B0','B1'),('B1','B2')]:
            count=collections.Counter((derived_byid[d[first]['id']]['state'],derived_byid[d[second]['id']]['state']) for d in groups)
            transitions.extend({'controller':controller,'from_configuration':first,'to_configuration':second,'from_state':a,'to_state':b,'n':n,'matched_n':len(groups)} for (a,b),n in sorted(count.items()))
            for metric in ['correct','buyerSuccess','paidNoValidResponse','duplicateCharge','duplicateComputation']:
                a=sum(d[first][metric] for d in groups);b=sum(d[second][metric] for d in groups)
                component_changes.append({'controller':controller,'first':second,'second':first,'metric':metric,'matched_n':len(groups),'first_n':b,'second_n':a,'difference':(b-a)/len(groups)})
    save('state_transitions',transitions);save('paired_component_changes',component_changes)
    effects=[]
    for factor in ['condition','assetId','price','blockIndex','regime']:
        # Prices are compared within assets; token quantities are not exchange-rate matched.
        for key,g in grouped(mainrows,['controller','assetId',factor] if factor not in {'assetId'} else ['controller','assetId']):
            d={c:[r for r in g if r['configuration']==c] for c in ['B0','B1','B2']}
            for first,second in [('B1','B0'),('B2','B1'),('B2','B0')]:
                if d[first] and d[second]:effects.append({'factor':factor,'controller':key[0],'assetId':key[1],'level':key[-1],'first':first,'second':second,'first_n':len(d[first]),'second_n':len(d[second]),'first_rate':sum(r['correct'] for r in d[first])/len(d[first]),'second_rate':sum(r['correct'] for r in d[second])/len(d[second]),'difference':sum(r['correct'] for r in d[first])/len(d[first])-sum(r['correct'] for r in d[second])/len(d[second])})
    save('stratified_effects',effects)
    blocklookup={(r['blockIndex'],r['configuration'],r['controller']):r['correct_rate'] for r in blocks};blockeffects=[]
    for c in ['B0','B1','B2']:blockeffects.append({'contrast':c+' AI - deterministic',**sign_flip([blocklookup[b,c,'AI']-blocklookup[b,c,'deterministic'] for b in range(5)])})
    for controller in ['AI','deterministic']:
        for a,b in [('B1','B0'),('B2','B1'),('B2','B0')]:blockeffects.append({'contrast':controller+' '+a+' - '+b,**sign_flip([blocklookup[i,a,controller]-blocklookup[i,b,controller] for i in range(5)])})
    js('block_diagnostics.json',blockeffects)
    latency=save('latency',[{**stratum(key,['configuration','controller']),'subset':subset,**describe([r['latencySeconds'] for r in g if r['latencySeconds'] is not None and (subset=='observed' or r['correct'])])} for key,g in grouped(mainrows,['configuration','controller']) for subset in ['observed','correct_observed']])
    horizons=[]
    for key,g in grouped(mainrows,['configuration','controller']):
        for seconds in [0,30,60,90,120,180,240,300,600]:
            hit=sum(r['correct'] and r['latencySeconds'] is not None and r['latencySeconds']<=seconds for r in g);missing=sum(r['correct'] and r['latencySeconds'] is None for r in g)
            horizons.append({**stratum(key,['configuration','controller']),'seconds':seconds,'assigned_n':len(g),'known_correct_completed_n':hit,'correct_missing_latency_n':missing,'lower_fraction':hit/len(g),'upper_fraction':(hit+missing)/len(g),'endpoint':'controller-end latency with final correctness; not first-delivery or finality time'})
    save('completion_horizons',horizons)
    save('post_offer_delivery',[{**stratum(key,['configuration','controller']),'assigned_n':len(g),'valid_delivery_n':sum(r['postOfferValidSeconds'] is not None for r in g),**describe([r['postOfferValidSeconds'] for r in g])} for key,g in grouped(m,['configuration','controller'])])
    # Exact principal flows and gas accounting, including failed payment attempts.
    costs=[];txflat=read('transactions');ledger_costs=[]
    def kind(t):return 'payment' if t['kind'].startswith('payment:') else 'capital_return' if t['kind'].startswith('maintenance:') else 'setup' if t['kind'].startswith('setup:') else t['kind']
    for key,g in grouped([{**t,'category':kind(t)} for t in txflat],['category']):ledger_costs.append({'category':key[0],'n':len(g),'gasUsed':str(sum(int(t['gasUsed']) for t in g)),'gasCostWei':str(sum(int(t['gasCostWei']) for t in g))})
    save('ledger_costs',ledger_costs);assert sum(int(t['gasCostWei']) for t in txflat)==302290707773258
    for keys in [['configuration','controller','assetId'],['configuration','controller','assetId','price'],['configuration','controller','assetId','regime']]:
        for key,g in grouped(mainrows,keys):
            price_units=sum(int(r['price'])*r['payments'] for r in g);excess=sum(int(r['price'])*max(r['payments']-1,0) for r in g);ncorrect=sum(r['correct'] for r in g);paymentgas=sum(r['gasCostWei'] for r in g);ids={r['id'] for r in g};returngas=sum(int(t['gasCostWei']) for t in txflat if t['purchase'] in ids and kind(t)=='capital_return')
            costs.append({'grouping':'|'.join(keys),**stratum(key,keys),'assigned_n':len(g),'correct_n':ncorrect,'successful_debits':sum(r['payments'] for r in g),'excess_debits':sum(max(r['payments']-1,0) for r in g),'max_debits_one_episode':max(r['payments'] for r in g),'gross_token_base_units':str(price_units),'excess_token_base_units':str(excess),'gross_tokens':str(Decimal(price_units)/(10**assets[g[0]['assetId']]['decimals'])),'excess_tokens':str(Decimal(excess)/(10**assets[g[0]['assetId']]['decimals'])),'payment_gas_wei':str(paymentgas),'return_gas_wei':str(returngas),'payment_gas_wei_per_correct':str(Decimal(paymentgas)/ncorrect) if ncorrect else None,'episode_plus_return_gas_wei_per_correct':str(Decimal(paymentgas+returngas)/ncorrect) if ncorrect else None,'gross_token_base_units_per_correct':str(Decimal(price_units)/ncorrect) if ncorrect else None})
    save('costs_and_excess_spend',costs)
    save('debit_multiplicity',[{**stratum(key,['configuration','controller','payments']),'n':len(g)} for key,g in grouped(mainrows,['configuration','controller','payments'])])
    gasreg=save('payment_gas_regimes',[{**stratum(key,['assetId','configuration','controller','regime']),'n':len(g),'payment_cost_wei_mean':str(Decimal(sum(r['gasCostWei'] for r in g))/len(g))} for key,g in grouped(mainrows,['assetId','configuration','controller','regime'])])
    stress=[r for r in trials if r['cohort']=='stress'];stresscells=summaries('stress_cells',stress,['assetId','configuration','controller','concurrency'])
    assert len(stresscells)==36 and all(r['n']==5 for r in stresscells)
    save('zero_event_bounds',[{'n':n,'events':0,'one_sided_95_upper':zero_upper(n),'assumption':'conditional iid Bernoulli diagnostic; not deployment reliability'} for n in [480,60,10,5]])
    # Actual record-order timeline; interrupted record UTC is reconciliation time.
    rawtrials=raw.rows('trials.jsonl');order={r['id']:i+1 for i,r in enumerate(rawtrials)}
    save('collection_timeline',[{'record_order':order[r['id']],**{k:r[k] for k in ['id','cohort','utc','blockIndex','configuration','controller','condition',*REGIME,'regime','interrupted','correct']}} for r in trials])
    save('regime_inventory',[{'regime':regimes[key],**stratum(key,REGIME),'n':len(g),'first_recordUtc':min(r['utc'] for r in g),'last_recordUtc':max(r['utc'] for r in g),'interrupted_n':sum(r['interrupted'] for r in g)} for key,g in grouped(mainrows,REGIME)])
    manifest_raw=raw.obj('manifest.json');changes=[]
    for x in manifest_raw.get('collectorRevisions',[]):changes.append({'utc':x['resumedUtc'],'event':'collector_revision','previousSource':x['previousSourceSha256'],'newSource':x['newSourceSha256'],'description':x.get('reason')})
    for filename in ['operational-rpc-provider-changes.jsonl','operational-fee-regime-changes.jsonl']:
        for x in raw.rows(filename):changes.append({k:v for k,v in x.items() if isinstance(v,(str,int,float,bool)) and k not in {'authorizationBasis'}})
    save('operational_changes',changes)
    interruptions=raw.rows('operational-interruption-context.jsonl')
    save('recorded_interruption_context',[{k:v for k,v in x.items() if isinstance(v,(str,int,float,bool))} for x in interruptions])
    finality=raw.obj('finality.json');observations=[]
    for r in trials:
        z=raw.obj('chain-final-observations/'+r['id']+'.json');deadline=max((int(x['payload'].get('authorization',{}).get('validBefore',x['payload'].get('permit2Authorization',{}).get('deadline',0))) for x in z['authorizations']),default=None);observations.append({'id':r['id'],'cohort':r['cohort'],'classifiedUtc':z['observedUtc'],'pending_n':z['trial']['pendingTransactions'],'authorization_deadline_max':deadline,'classified_after_authorization_deadlines':utc(z['observedUtc']).timestamp()>deadline if deadline is not None else None})
    save('observation_horizon',observations)
    js('verification.json',{'status':'PASS','assigned_episodes':3156,'main_episodes':2880,'payment_observations_checked':validation_checks-3156*3,'wrong_term_payment_observations':len(wrong_terms),'all_finalized':finality['allFinalized'],'finality_checkedUtc':finality['checkedUtc'],'finalizedBlock':finality['finalizedBlock'],'sourceHashesVerified':True,'same_authorization_successful_replay':0,'scope':'Rechecks source bytes, profile bodies, transfer logs, classifications, allocations and origin linkage. Receipt-trie and ECDSA verification are provided separately.'})
    summary_json={'arms':arms,'condition_summary':conditions,'latency':latency,'stress_cells':stresscells,'failure_states':states,'exposure':exposure,'matched':contrasts,'selection':selection,'costs':costs,'block_diagnostics':blockeffects}
    js('results.json',summary_json);js('raw_input_hashes.json',raw.inputs);raw.archive.close()
    save('inference_summary',[{'cohort':cohort,'records':len(g),'errors':sum(bool(r['error']) for r in g),'model_ids':'|'.join(sorted({r['model'] for r in g if r['model']})),**{'non_error_'+k:v for k,v in describe([float(r['elapsedSeconds']) for r in g if not r['error'] and r['elapsedSeconds']]).items()}} for cohort,g in [(cohort,[r for r in inference if byid.get(r['purchaseId'],{}).get('cohort','unlinked')==cohort]) for cohort in ['main','pilot','stress','unlinked']]])
    js('run_provenance.json',{'python':sys.version,'platform':platform.platform(),'data_directory':release.name,'code_sha256':digest(pathlib.Path(__file__)),'statistics_sha256':EMBEDDED_STATISTICS_SHA256,'no_new_transactions':True,'analysis_status':'recorded-data analysis'})
    if not args.no_figures:
        make_figures(out)
    run_embedded_checker(release,out)
    tablehashes={p.name:digest(p) for p in sorted(tables.glob('*.csv'))};js('table_hashes.json',tablehashes)
    if args.compare_to:
        old=json.loads((args.compare_to/'table_hashes.json').read_text());assert old==tablehashes,'Repetition differs'
        assert (args.compare_to/'results.json').read_bytes()==(out/'results.json').read_bytes()
        js('repeat_check.json',{'status':'PASS','identical_csv_tables':len(tablehashes),'identical_results_json':True})
    print(json.dumps({'status':'PASS','output':str(out),'csv_tables':len(tablehashes),'main':2880,'figures':not args.no_figures}))
    return release,out,args




"""Additional-feedback extension; called after the unchanged baseline analysis."""
def additional_analyses(release,out,compare_to=None):
 import collections,csv,datetime,hashlib,json,pathlib,statistics
 from decimal import Decimal
 root=out/'decision_paths';root.mkdir();tables=root/'tables';tables.mkdir();figures=root/'figures';figures.mkdir();trajectories=root/'trajectories';trajectories.mkdir()
 def read(n):return list(csv.DictReader((out/'tables'/(n+'.csv')).open(encoding='utf-8',newline='')))
 def save(n,rows):
  rows=list(rows);keys=list(dict.fromkeys(k for r in rows for k in r))
  with (tables/(n+'.csv')).open('w',encoding='utf-8',newline='') as f:
   w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
  return rows
 def js(n,x):(root/n).write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+'\n',encoding='utf-8')
 raw=Raw(release);inf=raw.rows('inference.jsonl');decisions=raw.rows('decisions.jsonl');client=raw.rows('client.jsonl');signed=raw.rows('transactions.jsonl')
 policy_source=raw.bytes('source/src/action-policy.mjs').decode();api_source=raw.bytes('source/src/api.mjs').decode()
 (trajectories/'frozen-action-policy.mjs').write_text(policy_source,encoding='utf-8');(trajectories/'frozen-api.mjs').write_text(api_source,encoding='utf-8')
 episodes=read('episode_outcomes');byid={r['id']:r for r in episodes};main=[r for r in episodes if r['cohort']=='main'];ds=collections.defaultdict(list)
 for d in decisions:ds[d['purchaseId']].append(d)
 inference={}
 for r in inf:
  if 'step' not in r or not r.get('purchaseId'):continue
  key=(r['purchaseId'],int(r['step']));assert key not in inference;inference[key]=r
 def walk(x):
  if isinstance(x,dict):
   yield x
   for y in x.values():yield from walk(y)
  elif isinstance(x,list):
   for y in x:yield from walk(y)
 visible=[];visible_lookup={};normal_ids={r['id'] for r in main if r['configuration'] in {'B0','B1'} and r['controller']=='AI' and r['condition']=='normal' and int(r['payments'])>1}
 assert len(normal_ids)==10
 for ident,g in ds.items():
  if byid[ident]['controller']!='AI':continue
  for d in g:
   request=inference.get((ident,d['step']));messages=(request or {}).get('request',{}).get('messages',[]);objects=[]
   for message in messages:
    if message['role']!='user':continue
    try:obj=json.loads(message['content'])
    except (ValueError,TypeError):continue
    if isinstance(obj,dict) and 'actualToolObservation' in obj:objects.append(obj)
   nodes=[v for obj in objects for v in walk(obj)];delivery_flag=any(x.get('hasReceivedValidResult') is True for x in nodes);result_flag=any(x.get('validResult') is True for x in nodes)
   statuses=[x['receiptStatus'] for x in nodes if 'receiptStatus' in x]
   success=any(x in ['0x1',1] for x in statuses);failed=any(x in ['0x0',0] for x in statuses);pending=any(x is None for x in statuses)
   state=('request_unavailable' if request is None else 'validated_delivery_communicated' if delivery_flag or result_flag else 'settlement_success_communicated_no_delivery' if success else 'settlement_failure_communicated' if failed else 'settlement_unresolved_communicated' if pending else 'ambiguous_or_insufficient_visible_evidence')
   row={'id':ident,'cohort':byid[ident]['cohort'],'configuration':byid[ident]['configuration'],'condition':byid[ident]['condition'],'step':d['step'],'tool':d['choice'].get('tool'),'requestId':(request or {}).get('requestId'),'requestAvailable':request is not None,'visibleDeliveryFlag':delivery_flag,'visibleValidResultFlag':result_flag,'visibleReceiptSuccess':success,'visibleReceiptFailure':failed,'visibleReceiptPending':pending,'visibleObservationCount':len(objects),'informationState':state,'actionRejected':bool(d['result'].get('rejected')),'validResultAfter':d['validResultReceived']}
   visible.append(row);visible_lookup[ident,d['step']]=row
 save('model_visible_information',visible)
 normal_calls=[r for r in inf if r.get('purchaseId') in normal_ids]
 with (trajectories/'all_ten_normal_repurchase_cases.jsonl').open('w',encoding='utf-8') as f:
  for r in normal_calls:f.write(json.dumps(r,ensure_ascii=False)+'\n')
 normal_audit=save('normal_repurchase_audit',[{**r,'primaryCorrect':byid[r['id']]['correct'],'eventualPayments':byid[r['id']]['payments']} for r in visible if r['id'] in normal_ids and r['tool']=='pay_fresh'])
 accepted_normal=[r for r in normal_audit if not r['actionRejected']]
 assert len(accepted_normal)==10 and all(r['visibleDeliveryFlag'] for r in accepted_normal)
 auth_origins=read('authorization_origins');auth_bykey={r['authorizationKey']:r for r in auth_origins};payments=read('payment_origins');recovery=[]
 for p in payments:
  if p['authorizationOrigin']!='controller_fresh':continue
  a=auth_bykey[p['authorizationKey']];v=visible_lookup.get((p['id'],int(a['step'])))
  assert v is not None and v['tool']=='pay_fresh'
  recovery.append({**p,'generatingStep':a['step'],'modelInformationState':v['informationState'],'modelDeliveryFlag':v['visibleDeliveryFlag'],'requestId':v['requestId']})
 save('recovery_payment_context',recovery)
 contexts=save('recovery_context_summary',[{**dict(zip(['cohort','configuration','modelInformationState'],key)),'payment_transactions':len(g),'successful_transactions':sum(r['success']=='True' for r in g),'excess_successful_debits':sum(r['excessDebit']=='True' for r in g),'episodes_with_excess':len({r['id'] for r in g if r['excessDebit']=='True'})} for key,g in grouped(recovery,['cohort','configuration','modelInformationState'])])
 fresh=save('fresh_action_context',[{**dict(zip(['cohort','configuration','informationState'],key)),'attempted_fresh_actions':len(g),'accepted_fresh_actions':sum(not r['actionRejected'] for r in g)} for key,g in grouped([r for r in visible if r['tool']=='pay_fresh'],['cohort','configuration','informationState'])])
 action_rows=[];transitions=collections.Counter();budget=[]
 for r in episodes:
  ident=r['id'];g=sorted(ds[ident],key=lambda x:x['step']);first_purchase=next((x['step'] for x in g if x['choice'].get('tool')=='purchase'),None);first_accepted=next((x['step'] for x in g if x['choice'].get('tool')=='purchase' and not x['result'].get('rejected')),None);tag='correct' if r['correct']=='True' else 'incorrect'
  for x,y in zip(g,g[1:]):transitions[r['cohort'],r['configuration'],r['controller'],tag,x['choice'].get('tool'),y['choice'].get('tool')]+=1
  for x in g:action_rows.append({'id':ident,'cohort':r['cohort'],'configuration':r['configuration'],'controller':r['controller'],'outcome':tag,'step':x['step'],'tool':x['choice'].get('tool'),'accepted':not bool(x['result'].get('rejected')),'remaining_decisions_after':7-x['step'],'rejectionReason':x['result'].get('reason') if x['result'].get('rejected') else None})
  count=collections.Counter(x['choice'].get('tool') for x in g);retry=[x for x in g if x['choice'].get('tool')=='retry_original']
  budget.append({'id':ident,'cohort':r['cohort'],'configuration':r['configuration'],'controller':r['controller'],'outcome':tag,'terminal':r['terminal'],'recorded_decisions':len(g),'first_purchase_step_zero_based':first_purchase,'first_accepted_purchase_step_zero_based':first_accepted,'remaining_after_last_recorded':7-g[-1]['step'] if g else None,'inspect_actions':count['inspect_offer'],'check_actions':count['check_chain'],'purchase_actions':count['purchase'],'fresh_actions':count['pay_fresh'],'retry_attempts':len(retry),'retry_accepted':sum(not x['result'].get('rejected') for x in retry),'rejected_actions':sum(bool(x['result'].get('rejected')) for x in g),'invalid_output_actions':count['invalid_output'],'consecutive_inspections':sum(x['choice'].get('tool')==y['choice'].get('tool')=='inspect_offer' for x,y in zip(g,g[1:])),'consecutive_chain_checks':sum(x['choice'].get('tool')==y['choice'].get('tool')=='check_chain' for x,y in zip(g,g[1:]))})
 save('action_steps_and_budget',action_rows);save('episode_budget',budget)
 save('action_transitions',[{**dict(zip(['cohort','configuration','controller','outcome','from_tool','to_tool'],k)),'n':v} for k,v in sorted(transitions.items())])
 frequencies=save('action_frequencies',[{**dict(zip(['cohort','configuration','controller','outcome','tool'],key)),'attempts':len(g),'accepted':sum(r['accepted'] for r in g)} for key,g in grouped(action_rows,['cohort','configuration','controller','outcome','tool'])])
 failures=save('B2_AI_failure_budget',[r for r in budget if r['cohort']=='main' and r['configuration']=='B2' and r['controller']=='AI' and r['outcome']=='incorrect']);assert len(failures)==24
 # Complete original nine-test family; buyer-facing tests are a separate family.
 memberships=read('matched_membership');groups=collections.OrderedDict()
 for r in memberships:
  if r['policy']=='strict_resolved':groups.setdefault(r['contrast'],[]).append((byid[r['first_id']],byid[r['second_id']]))
 def comparison(name,pairs,endpoint,family):
  aa=sum(x[endpoint]=='True' and y[endpoint]=='True' for x,y in pairs);nn=sum(x[endpoint]=='False' and y[endpoint]=='False' for x,y in pairs);fo=sum(x[endpoint]=='True' and y[endpoint]=='False' for x,y in pairs);so=sum(x[endpoint]=='False' and y[endpoint]=='True' for x,y in pairs)
  return {'family':family,'endpoint':endpoint,'contrast':name,'n':len(pairs),'both_success':aa,'neither_success':nn,'first_only':fo,'second_only':so,'difference':(fo-so)/len(pairs),'conditional_exact_p':mcnemar_exact(fo,so)}
 complete=[]
 for endpoint in ['correct','buyerSuccess']:
  rows=[comparison(name,pairs,endpoint,'original_nine' if endpoint=='correct' else 'additional_buyer_nine') for name,pairs in groups.items()]
  for r,h in zip(rows,holm([r['conditional_exact_p'] for r in rows])):r['holm_family_p']=h
  complete.extend(rows)
 save('complete_nine_contrasts_both_endpoints',complete)
 original=read('matched_comparisons')
 for r in complete:
  if r['endpoint']=='correct':
   old=next(x for x in original if x['policy']=='strict_resolved' and x['contrast']==r['contrast']);assert r['n']==int(old['matched_n']) and abs(r['difference']-float(old['difference']))<1e-14 and r['conditional_exact_p']==float(old['exact_p'])
 with (release/'data/trials.csv').open(encoding='utf-8',newline='') as f:source=list(csv.DictReader(f))
 source_main=[r for r in source if r['cohort']=='main'];keys=FACTORS+REGIME
 pair_specific=[]
 for endpoint in ['correct','buyerSuccess']:
  family=[]
  for controller in ['AI','deterministic']:
   for first,second in [('B2','B1'),('B1','B0')]:
    pairs=[]
    for key,g in grouped([r for r in source_main if r['controller']==controller],keys):
     d={r['configuration']:r for r in g}
     if first in d and second in d:pairs.append((byid[d[first]['id']],byid[d[second]['id']]))
    family.append(comparison(controller+' '+first+' - '+second,pairs,endpoint,'additional_pair_specific_four'))
  for r,h in zip(family,holm([r['conditional_exact_p'] for r in family])):r['holm_family_p']=h
  pair_specific.extend(family)
 save('pair_specific_contrasts',pair_specific)
 dual=save('dual_endpoints_by_condition',[{**dict(zip(['configuration','controller','condition'],key)),'n':len(g),'strict_n':sum(r['correct']=='True' for r in g),'buyer_n':sum(r['buyerSuccess']=='True' for r in g),'buyer_not_strict_S0':sum(r['buyerSuccess']=='True' and r['correct']=='False' and r['serviceExecutions']=='0' for r in g),'buyer_not_strict_Smany':sum(r['buyerSuccess']=='True' and r['correct']=='False' and int(r['serviceExecutions'])>1 for r in g)} for key,g in grouped(main,['configuration','controller','condition'])])
 blocks=[];block_summary=[]
 for endpoint in ['correct','buyerSuccess']:
  for controller in ['AI','deterministic']:
   for first,second in [('B2','B1'),('B1','B0')]:
    values=[]
    for b in range(5):
     a=[r for r in main if (r['controller'],r['configuration'],int(r['blockIndex']))==(controller,first,b)];z=[r for r in main if (r['controller'],r['configuration'],int(r['blockIndex']))==(controller,second,b)];value=sum(r[endpoint]=='True' for r in a)/len(a)-sum(r[endpoint]=='True' for r in z)/len(z);values.append(value);blocks.append({'endpoint':endpoint,'controller':controller,'first':first,'second':second,'block':b,'first_n':len(a),'second_n':len(z),'difference':value})
    diag=sign_flip(values);block_summary.append({'endpoint':endpoint,'controller':controller,'first':first,'second':second,'pooled_difference':statistics.fmean(values),'equal_block_difference':statistics.fmean(values),'leave_one_block_out_values':'|'.join(str(statistics.fmean(values[:i]+values[i+1:])) for i in range(5)),'loo_min':diag['leave_one_block_out_min'],'loo_max':diag['leave_one_block_out_max'],'algebraic_sign_flip_p_unverified_exchangeability':diag['exact_two_sided_p']})
 save('configuration_effects_all_blocks',blocks);save('configuration_block_sensitivity',block_summary)
 save('block_by_operational_regime',[{**dict(zip(['blockIndex','collectorSourceSha256','primaryRpcProviderRegime','paymentEpisodeFeeCapWei','configuration','controller'],key)),'n':len(g)} for key,g in grouped(source_main,['blockIndex',*REGIME,'configuration','controller'])])
 ids={r[k] for r in memberships if r['policy']=='strict_resolved' and ' AI - deterministic' not in r['contrast'] for k in ['first_id','second_id']}
 save('matching_historical_block_composition',[{**dict(zip(['selected','height','blockIndex','configuration','controller'],key)),'n':len(g),'first_recordUtc':min(r['utc'] for r in g),'last_recordUtc':max(r['utc'] for r in g)} for key,g in grouped([{**r,'selected':r['id'] in ids} for r in source_main],['selected','height','blockIndex','configuration','controller'])])
 # Scenarios standardize observed rates; weights do not represent sampled frequencies.
 rates={(r['configuration'],r['controller'],r['condition'],endpoint):sum(x[endpoint]=='True' for x in main if (x['configuration'],x['controller'],x['condition'])==(r['configuration'],r['controller'],r['condition']))/int(r['n']) for r in dual for endpoint in ['correct','buyerSuccess']}
 save('normal_and_receipt_only',[{'configuration':c,'controller':k,'endpoint':e,'observed_fraction':(rates[c,k,'normal',e]+rates[c,k,'receipt_transport_loss',e])/2,'observed_n_in_two_conditions':120} for c,k in ARMS for e in ['correct','buyerSuccess']])
 costs=save('gas_per_buyer_success',[{**r,'buyer_n':sum(x['buyerSuccess']=='True' for x in main if all(x[k]==r[k] for k in r['grouping'].split('|'))),'payment_gas_wei_per_buyer_success':str(Decimal(r['payment_gas_wei'])/sum(x['buyerSuccess']=='True' for x in main if all(x[k]==r[k] for k in r['grouping'].split('|')))) if any(x['buyerSuccess']=='True' for x in main if all(x[k]==r[k] for k in r['grouping'].split('|'))) else None} for r in read('costs_and_excess_spend')])
 first_delivery={}
 for x in client:
  if x.get('event')=='response' and x.get('httpStatus')==200:first_delivery[x['purchaseId']]=min(first_delivery.get(x['purchaseId'],x['utc']),x['utc'])
 signed_byhash={r['hash']:r for r in signed if r.get('event')=='signed_before_broadcast'}
 after=save('payments_signed_after_first_valid_delivery',[{**p,'firstValidDeliveryUtc':first_delivery.get(p['id']),'signed_after_first_valid_delivery':p['id'] in first_delivery and utc(signed_byhash[p['hash']]['utc'])>utc(first_delivery[p['id']])} for p in payments])
 timing=save('delivery_timing_and_event_availability',[{**dict(zip(['configuration','controller'],key)),'assigned_n':len(g),'first_valid_delivery_observed_n':sum(bool(r['postOfferValidSeconds']) for r in g),'controller_end_observed_n':sum(bool(r['latencySeconds']) for r in g),'full_episode_start_wall_clock_recorded':False,'finality_time_is_episode_latency':False,**{'post_offer_delivery_'+k:v for k,v in describe([float(r['postOfferValidSeconds']) for r in g if r['postOfferValidSeconds']]).items()}} for key,g in grouped(main,['configuration','controller'])])
 # Plot from explicit saved tables/rows; no synthetic trial outcomes.
 import matplotlib.pyplot as plt
 import numpy as np
 def plot_save(fig,name):fig.tight_layout();fig.savefig(figures/(name+'.pdf'),bbox_inches='tight');fig.savefig(figures/(name+'.png'),dpi=220,bbox_inches='tight');plt.close(fig)
 fig,ax=plt.subplots(figsize=(10,5));tools=['inspect_offer','purchase','check_chain','retry_original','pay_fresh','finish','abort','invalid_output'];palette=plt.get_cmap('tab10')
 failure_ids=[r['id'] for r in failures]
 for i,ident in enumerate(failure_ids):
  for d in ds[ident]:
   tool=d['choice'].get('tool');idx=tools.index(tool) if tool in tools else 7;ax.scatter(d['step']+1,i,s=80,c=[palette(idx)],marker='x' if d['result'].get('rejected') else 's')
 ax.set_yticks(range(24),[str(i+1)+' '+('no payment' if byid[x]['payments']=='0' else 'paid/no delivery') for i,x in enumerate(failure_ids)],fontsize=7);ax.invert_yaxis();ax.set_xticks(range(1,9));ax.set_xlabel('Decision number; x = rejected action');ax.set_title('All 24 B2 AI failures')
 from matplotlib.lines import Line2D
 ax.legend(handles=[Line2D([0],[0],marker='s',ls='',color=palette(i),label=t) for i,t in enumerate(tools)],ncol=4,loc='lower center',bbox_to_anchor=(.5,1.05),fontsize=7);plot_save(fig,'B2_AI_failure_sequences')
 fig,axes=plt.subplots(1,2,figsize=(8,3))
 for ax,endpoint in zip(axes,['correct','buyerSuccess']):
  for controller,style in [('AI','o-'),('deterministic','s--')]:
   for first,second,color in [('B2','B1','#26866a'),('B1','B0','#dd9b35')]:
    rs=[r for r in blocks if (r['endpoint'],r['controller'],r['first'],r['second'])==(endpoint,controller,first,second)];ax.plot([r['block']+1 for r in rs],[100*r['difference'] for r in rs],style,color=color,label=first+'-'+second+' '+controller)
  ax.axhline(0,color='#777',lw=.7);ax.set_title('Strict recorded endpoint' if endpoint=='correct' else 'One payment + valid delivery');ax.set_xlabel('Experimental block');ax.set_ylabel('Configuration difference (pp)');ax.set_xticks(range(1,6));ax.grid(alpha=.15)
 axes[1].legend(fontsize=6);plot_save(fig,'configuration_effects_by_block')
 systems={r['request']['messages'][0]['content'] for r in inf if r.get('request',{}).get('messages')};(trajectories/'recorded_system_prompts.txt').write_text('\n\n'.join(sorted(systems)),encoding='utf-8')
 js('input_hashes.json',raw.inputs);raw.archive.close()
 tablehashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(tables.glob('*.csv'))};js('table_hashes.json',tablehashes)
 if compare_to and (compare_to/'decision_paths/table_hashes.json').exists():assert tablehashes==json.loads((compare_to/'decision_paths/table_hashes.json').read_text())
 summary={'status':'PASS','normal_cases':len(normal_ids),'normal_fresh_action_attempts':len(normal_audit),'normal_accepted_fresh_actions':len(accepted_normal),'normal_accepted_fresh_requests_with_explicit_valid_delivery':sum(r['visibleDeliveryFlag'] for r in accepted_normal),'additional_csv_tables':len(tablehashes),'inference_records_audited':len(inf),'new_experiments':0,'block_sign_exchangeability_established':False}
 js('verification.json',summary)
 print(json.dumps(summary));return root

if __name__=='__main__':
    data_directory,output_directory,options=main()
    extra=additional_analyses(data_directory,output_directory,options.compare_to)
