"""Recount actual received bodies and service journals against Python source profiles."""
from pathlib import Path
import collections,hashlib,importlib.util,json

base=Path(__file__).resolve().parent;project=base.parent/'experiment';run=base.parent/'data/instrumented'
spec=importlib.util.spec_from_file_location('witness',project/'scripts/witness.py');witness=importlib.util.module_from_spec(spec);spec.loader.exec_module(witness)
read=lambda name:[json.loads(x) for x in (run/name).read_text().splitlines() if x]
trials={r['id']:r for r in read('trials.jsonl')};final={r['id']:r for r in json.loads((run/'final-outcomes.json').read_text())};profiles={};received=collections.Counter();journal=collections.Counter();bodies=[]
for t in trials.values():
    h=t['height']
    if h not in profiles:
        a=json.loads((run/'public-source'/f'block-{h}.json').read_text());b=json.loads((run/'independent-source'/f'block-{h}.json').read_text());profiles[h]=witness.profile(b);assert witness.profile(a)==profiles[h]
for r in read('client.jsonl'):
    if r['event']!='response':continue
    identity=r['purchaseId'];assert identity in trials
    if r.get('httpStatus')!=200:continue
    expected=dict(purchaseId=identity,profile=profiles[trials[identity]['height']]);actual=json.loads(r['body']);assert actual==expected
    received[identity]+=1;bodies.append(dict(purchaseId=identity,requestId=r['requestId'],bodySha256=hashlib.sha256(r['body'].encode()).hexdigest(),valid=True))
for r in read('service.jsonl'):
    if r['event']!='execution':continue
    identity=r['purchaseId'];expected=dict(purchaseId=identity,profile=profiles[trials[identity]['height']]);assert r['body']==expected
    assert r['resultSha256']==hashlib.sha256(json.dumps(expected,separators=(',',':')).encode()).hexdigest();journal[identity]+=1
for identity,r in final.items():
    assert received[identity]==r['validResponses'],identity
    assert journal[identity]==r['serviceExecutions'],identity
report=dict(status='PASS',episodes=len(final),source_profiles=len(profiles),actual_valid_received_bodies=sum(received.values()),actual_journal_entries=sum(journal.values()),bodies=bodies,source_sha256={name:hashlib.sha256((run/name).read_bytes()).hexdigest() for name in ['client.jsonl','service.jsonl','final-outcomes.json']})
(base/'delivery-verification.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items() if k not in ['bodies','source_sha256']}))
