"""Independent offline integer accounting from actual calldata, receipts and logs."""
import argparse,collections,hashlib,json
from pathlib import Path
from evidence_oracle import TRANSFER,number

def main():
    ap=argparse.ArgumentParser();ap.add_argument('run',type=Path);ap.add_argument('output',type=Path);a=ap.parse_args();p=a.run
    plan=json.loads((p/'approved-plan.json').read_text());ledger=json.loads((p/'ledger-evidence.json').read_text());capital=json.loads((p/'capital-reconciliation.json').read_text());logs=json.loads((p/'capital-public-logs.json').read_text());two=json.loads((p/'progress-checks/final-capital-two-provider.json').read_text());assert two['status']=='PASS' and len(two['observations'])==2
    tasks={t['id']:t for t in plan['taskSpecs']};wallet=plan['wallet'].lower();treasury=plan['recipient'].lower();weth=plan['assets']['WETH']['address'].lower()
    gas=sum(number(r['receipt']['gasUsed'])*number(r['receipt']['effectiveGasPrice']) for r in ledger);assert gas==int(capital['allLedgerGasFeeWei'])
    native=int(plan['observedBalanceWei'])-gas;wrapped=unwrapped=0;maintenance=0;returned=collections.Counter();paid=collections.Counter();all_hashes={r['hash'] for r in ledger}
    for r in ledger:
        tx,receipt=r['tx'],r['receipt'];assert tx['from'].lower()==wallet;status=number(receipt['status']);data=tx['input'].lower()
        if not status:assert number(tx['value'])==0;continue
        native-=number(tx['value'])
        if tx['to'].lower()==weth and data=='0xd0e30db0':wrapped+=number(tx['value'])
        if tx['to'].lower()==weth and data.startswith('0x2e1a7d4d'):
            amount=int(data[10:],16);unwrapped+=amount;native+=amount
        if r['kind'].startswith('payment:'):paid[tasks[r['purchase']]['assetId']]+=int(tasks[r['purchase']]['price'])
        if r['kind'].startswith('maintenance:'):
            task=tasks[r['purchase']];asset=plan['assets'][task['assetId']]['address'].lower();assert tx['to'].lower()==treasury and data[:10]=='0x6ea056a9' and len(data)==138
            assert '0x'+data[10:74][-40:]==asset;amount=int(data[74:138],16);assert 0<amount<=int(task['price'])*task['maxAuthorizations']
            transfers=[l for l in receipt['logs'] if l['address'].lower()==asset and l['topics'][0].lower()==TRANSFER]
            assert len(transfers)==1;log=transfers[0];assert '0x'+log['topics'][1][-40:].lower()==treasury and '0x'+log['topics'][2][-40:].lower()==wallet and number(log['data'])==amount
            returned[task['assetId']]+=amount;maintenance+=1
    assert wrapped==int(plan['wrapWei']) and unwrapped==wrapped
    assert native==int(capital['nativeObservedWei']) and int(capital['nativeResidualWei'])==0
    for asset,config in plan['assets'].items():
        assert returned[asset]==paid[asset]
        delta=0;seen=set()
        for log in logs[asset]:
            key=(log['transactionHash'],log['logIndex']);assert key not in seen;seen.add(key);assert log['address'].lower()==config['address'].lower();assert log['topics'][0].lower()==TRANSFER and not log.get('removed',False)
            assert log['transactionHash'] in all_hashes,'Unexpected external token transfer requires separate reconciliation'
            sender='0x'+log['topics'][1][-40:].lower();recipient='0x'+log['topics'][2][-40:].lower();amount=number(log['data']);delta+=amount*(int(recipient==wallet)-int(sender==wallet))
        if asset=='WETH':delta+=wrapped-unwrapped
        expected=int(config['observedTokenBalanceBaseUnits'])+delta;assert expected==int(capital['assets'][asset]['observedWalletBaseUnits'])
        for observation in two['observations']:
            assert number(observation['nativeBalanceWei'])==native and number(observation['assets'][asset]['wallet'])==expected and number(observation['assets'][asset]['treasury'])==0 and number(observation['wethPermit2Allowance'])==0
    report=dict(status='PASS',ledger_transactions=len(ledger),maintenance_returns=maintenance,gas_fee_wei=str(gas),wrapped_wei=str(wrapped),unwrapped_wei=str(unwrapped),gross_payment_base_units=dict(paid),returned_principal_base_units=dict(returned),native_residual_wei='0',token_principal_residuals={a:'0' for a in plan['assets']},inputs={n:hashlib.sha256((p/n).read_bytes()).hexdigest() for n in ['approved-plan.json','ledger-evidence.json','capital-public-logs.json','capital-reconciliation.json','progress-checks/final-capital-two-provider.json']})
    a.output.write_text(json.dumps(report,indent=2));print(json.dumps(report))
if __name__=='__main__':main()
