"""Independent durable output witness. No wallet, signing, facilitator or model access."""
import argparse, hashlib, json, os, secrets, signal, sqlite3, threading, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path

def profile(s):
    b, rr = s['block'], s['receipts']
    txs=b['transactions']; hashes={t['hash'] for t in txs}
    assert len(hashes)==len(txs)==len(rr)
    gas=fees=blob=ok=bad=previous=0
    for r in sorted(rr,key=lambda r:int(r['transactionIndex'],16)):
        assert r['transactionHash'] in hashes and r['blockHash']==b['hash']
        hashes.remove(r['transactionHash']); g=int(r['gasUsed'],16)
        cumulative=int(r['cumulativeGasUsed'],16); assert cumulative-previous==g
        previous=cumulative; gas+=g; fees+=g*int(r['effectiveGasPrice'],16)
        status=int(r['status'],16); assert status in (0,1)
        ok+=status; bad+=1-status
        blob+=int(r.get('blobGasUsed','0x0'),16)*int(r.get('blobGasPrice','0x0'),16)
    assert not hashes and gas==previous
    return dict(chainId=11155111,blockNumber=int(b['number'],16),blockHash=b['hash'],parentHash=b['parentHash'],timestampUnix=int(b['timestamp'],16),transactionCount=len(txs),successfulTransactions=ok,revertedTransactions=bad,contractInputTransactions=sum(t['input']!='0x' for t in txs),uniqueSenders=len({t['from'].lower() for t in txs}),headerGasUsed=str(int(b['gasUsed'],16)),transactionGasCharged=str(gas),gasLimit=str(int(b['gasLimit'],16)),transactionGasFeeWei=str(fees),blobFeeWei=str(blob),transactionValueWei=str(sum(int(t['value'],16) for t in txs)),receiptsRoot=b['receiptsRoot'])

def main():
    a=argparse.ArgumentParser(); a.add_argument('--root',required=True); args=a.parse_args()
    root=Path(args.root).resolve(); root.mkdir(parents=True,exist_ok=True)
    token=secrets.token_hex(32); lock=threading.RLock(); registry={}
    db=sqlite3.connect(root/'witness.sqlite',check_same_thread=False)
    db.execute('PRAGMA journal_mode=WAL'); db.execute('PRAGMA synchronous=FULL')
    db.execute('CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY,utc_ns INTEGER,monotonic_ns INTEGER,id TEXT,pid INTEGER,phase TEXT,execution_id TEXT,record TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS kills(id TEXT PRIMARY KEY,phase TEXT,pid INTEGER,utc_ns INTEGER)'); db.commit()
    def retained(path):
        p=Path(path).resolve(); assert p.is_relative_to(root), 'path outside run'; return p
    def append(e):
        db.execute('INSERT INTO events(utc_ns,monotonic_ns,id,pid,phase,execution_id,record) VALUES(?,?,?,?,?,?,?)',(time.time_ns(),time.monotonic_ns(),e['id'],e['pid'],e['phase'],e.get('executionId'),json.dumps(e,separators=(',',':')))); db.commit()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_): pass
        def do_POST(self):
            try:
                assert self.headers.get('Authorization')=='Bearer '+token
                size=int(self.headers['Content-Length']); assert 0<size<1000000
                e=json.loads(self.rfile.read(size))
                with lock:
                    if self.path=='/register':
                        assert isinstance(e['pid'],int) and e['pid']>0 and e['pid']!=os.getpid()
                        source=retained(e['source']); data=json.loads(source.read_text())
                        r={**e,'expected':profile(data),'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest()}
                        retained(e['database']); retained(e['journal']); registry[(e['id'],e['pid'])]=r
                        out={'registered':True}
                    elif self.path=='/event':
                        r=registry[(e['id'],e['pid'])]; phase=e['phase']
                        assert phase in ('start','completed','result_stage','journal','settlement_completed')
                        if phase=='completed':
                            assert e['body']=={'purchaseId':e['id'],'profile':r['expected']}
                            # Digest checks the exact JS-produced JSON bytes, independently of key ordering.
                            encoded=json.dumps(e['body'],ensure_ascii=False,separators=(',',':')).encode()
                            assert hashlib.sha256(encoded).hexdigest()==e['resultSha256']
                        if phase=='result_stage' and e['persistent']:
                            con=sqlite3.connect('file:'+str(retained(r['database']))+'?mode=ro',uri=True)
                            row=con.execute('SELECT result FROM intents WHERE id=?',(e['id'],)).fetchone(); con.close()
                            assert row and hashlib.sha256(row[0].encode()).hexdigest()==e['resultSha256']
                            e['independentlyObservedDurableResult']=True
                        if phase=='journal':
                            rows=[json.loads(x) for x in retained(r['journal']).read_text().splitlines() if x]
                            assert any(x.get('event')=='execution' and x.get('executionId')==e['executionId'] and x.get('resultSha256')==e['resultSha256'] for x in rows)
                            e['independentlyObservedJournal']=True
                        append(e)
                        killed=db.execute('SELECT 1 FROM kills WHERE id=?',(e['id'],)).fetchone()
                        if phase==r.get('killPhase') and not killed:
                            db.execute('INSERT INTO kills VALUES(?,?,?,?)',(e['id'],phase,e['pid'],time.time_ns())); db.commit()
                            # Request is still blocked here; child cannot cross the assigned barrier.
                            os.kill(e['pid'],signal.SIGTERM)
                        out={'durable':True}
                    elif self.path=='/snapshot':
                        rows=db.execute('SELECT record FROM events WHERE id=? ORDER BY seq',(e['id'],)).fetchall()
                        kill=db.execute('SELECT phase,pid,utc_ns FROM kills WHERE id=?',(e['id'],)).fetchone()
                        out={'events':[json.loads(x[0]) for x in rows],'kill':kill}
                    else: raise ValueError('unknown path')
                payload=json.dumps(out).encode(); self.send_response(200); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(payload))); self.end_headers(); self.wfile.write(payload)
            except (BrokenPipeError,ConnectionResetError): pass
            except Exception as exc:
                # Record integrity errors without request headers or capabilities.
                with (root/'witness-errors.jsonl').open('a') as f: f.write(json.dumps({'utc_ns':time.time_ns(),'type':type(exc).__name__,'path':self.path})+'\n')
                self.send_response(500); self.end_headers()
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    print(json.dumps({'port':server.server_address[1],'token':token,'pid':os.getpid()}),flush=True)
    server.serve_forever()

if __name__=='__main__': main()
