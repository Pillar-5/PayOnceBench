"""Study inventory grouped by experimental design and measurement profile."""
from pathlib import Path
import collections,csv,datetime,hashlib,json,math,zipfile,os
import openpyxl
OUT=Path(__file__).resolve().parent.parent;RESULTS=Path(os.environ.get('PAYONCE_RESULTS_ROOT',OUT/'results'));BASE=RESULTS/'inventory';BASE.mkdir(parents=True,exist_ok=True)
release=OUT/'data/recovery'
paid=OUT/'data/instrumented'
analysis=RESULTS/'instrumented'
read=lambda p:list(csv.DictReader(p.open(encoding='utf-8',newline='')))
old=read(release/'data/trials.csv');new=read(analysis/'paid_episodes.csv')
truth=lambda x:x is True or str(x).lower()=='true'
def numeric(x):return None if x in (None,'','null','None') else float(x)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
rows=[]
for source,rr in [('recovery',old),('instrumented',new)]:
    for r in rr:
        design={'main':'recovery_matrix','stress':'fanout_stress','pilot':'integration_controls','counter':'paid_counter','baseline':'durable_baseline','stopping':'runtime_stopping'}[r['cohort']]
        P,S,D,U=(int(r[k]) for k in ['payments','serviceExecutions','validResponses','pendingTransactions'])
        buyer=U==0 and P==1 and D>=1;journal=buyer and S==1
        assert journal==truth(r['correct']);assert U==0
        rows.append(dict(episode_id=r['id'],design=design,measurement_profile=source,configuration=r['configuration'],controller=r['controller'],asset=r['assetId'],price_base_units=r['price'],condition=r['condition'],block_index=int(r['blockIndex']),repetition=int(r['rep']),source_block=int(r['height']),recorded_utc=r['utc'],payments=P,journal_completions=S,witness_completions=int(r['W']) if source=='instrumented' else None,valid_deliveries=D,pending_transactions=U,buyer_success=buyer,journal_success=journal,witness_success=truth(r['witness_success']) if source=='instrumented' else None,duplicate_debit=P>1,interrupted=truth(r['interrupted']),fault_reached=truth(r['faultReached']),controller_latency_ms=numeric(r['latencyMs']),first_valid_delivery_ms=numeric(r.get('firstValidDeliveryMs')),settlement_drain_ms=numeric(r['settlementDrainMs']),payment_gas_used=r['gasUsed'],payment_gas_cost_wei=r['gasCostWei'],collector_sha256=r['collectorSourceSha256']))
assert len(rows)==len({r['episode_id'] for r in rows})==4164
designs=collections.Counter(r['design'] for r in rows);assert designs==dict(recovery_matrix=2880,fanout_stress=180,integration_controls=104,paid_counter=200,durable_baseline=320,runtime_stopping=480)
transactions=[]
for r in read(release/'data/transactions.csv'):
    status={'success':1,'reverted':0}[r['status']]
    transactions.append(dict(hash=r['hash'],episode_id=r['purchase'],kind=r['kind'],nonce=int(r['nonce']),receipt_status=status,block_number=int(r['blockNumber']),block_hash=r['blockHash'],target=r['target'],value_wei=r['valueWei'],gas_used=r['gasUsed'],effective_gas_price_wei=r['gasPriceWei'],gas_cost_wei=r['gasCostWei']))
for r in json.loads((paid/'ledger-evidence.json').read_text()):
    tx,receipt=r['tx'],r['receipt'];gas=int(receipt['gasUsed'],16);price=int(receipt['effectiveGasPrice'],16)
    transactions.append(dict(hash=r['hash'],episode_id=r['purchase'],kind=r['kind'],nonce=int(tx['nonce'],16),receipt_status=int(receipt['status'],16),block_number=int(receipt['blockNumber'],16),block_hash=receipt['blockHash'],target=tx['to'],value_wei=str(int(tx['value'],16)),gas_used=str(gas),effective_gas_price_wei=str(price),gas_cost_wei=str(gas*price)))
assert len(transactions)==len({r['hash'] for r in transactions})==12586
assert sorted(r['nonce'] for r in transactions)==list(range(875,13461))
assert sum(int(r['gas_cost_wei']) for r in transactions)==321966228523407
roots=[json.loads((OUT/p).read_text()) for p in ['verification/recovery-receipts/verification.json','verification/instrumented-receipts/verification.json']]
assert all(r['state']=='PASS' and r['failureCount']==0 for r in roots)
blocks1={p.stem for p in (OUT/'data/recovery/receipt-proofs').glob('*.json')};blocks2={p.stem for p in (paid/'receipt-proofs').glob('*.json')};assert not blocks1&blocks2
assert len(blocks1|blocks2)==9386
component=read(analysis/'component_episodes.csv');assert len(component)==160
book=openpyxl.Workbook();book.remove(book.active)
def export(name,records):
    keys=list(dict.fromkeys(k for r in records for k in r));sheet=book.create_sheet(name[:31]);sheet.append(keys)
    with (BASE/(name+'.csv')).open('w',encoding='utf-8',newline='') as h:
        w=csv.DictWriter(h,fieldnames=keys);w.writeheader()
        for r in records:w.writerow(r);sheet.append([r.get(k) for k in keys])
    sheet.freeze_panes='A2';sheet.auto_filter.ref=sheet.dimensions
export('purchase_episodes',rows);export('transaction_inventory',transactions);export('component_episodes',component);export('design_inventory',[dict(design=k,assigned_episodes=v) for k,v in designs.items()]+[dict(design='component',assigned_episodes=160)])
if (BASE/'paired_work_and_horizons.csv').exists():export('paired_work_horizons',read(BASE/'paired_work_and_horizons.csv'))
book.save(BASE/'PayOnceBench_Study_Inventory.xlsx')
report=dict(status='PASS',purchase_episodes=len(rows),component_episodes=len(component),signed_transactions=len(transactions),study_window_start=min(r['recorded_utc'] for r in rows),study_window_end=max(r['recorded_utc'] for r in rows),designs=dict(designs),receipt_blocks=9386,receipts=sum(r['receiptCount'] for r in roots),logs=sum(r['logCount'] for r in roots),total_gas_fee_wei=str(sum(int(r['gas_cost_wei']) for r in transactions)),inputs={str(p.relative_to(OUT)):digest(p) for p in [release/'data/trials.csv',release/'data/transactions.csv',analysis/'paid_episodes.csv',paid/'ledger-evidence.json']})
(BASE/'study-inventory-verification.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
