"""Verify and extract the published public-chain evidence archives."""
from pathlib import Path
import hashlib,json,sys,zipfile
ROOT=Path(__file__).resolve().parents[1]
folder=Path(sys.argv[1] if len(sys.argv)>1 else 'downloads')
assets=json.loads((ROOT/'docs/release-assets.json').read_text())
def digest_file(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(16*1024*1024),b''):h.update(chunk)
    return h.hexdigest()
for asset in assets:
    p=folder/asset['name'];assert p.stat().st_size==asset['bytes'] and digest_file(p)==asset['sha256'],p.name
    with zipfile.ZipFile(p) as z:
        name=next(n for n in z.namelist() if n.startswith('receipt-manifest-'))
        manifest=json.loads(z.read(name))
        for record in manifest:
            target=(ROOT/record['path']).resolve()
            assert target.is_relative_to(ROOT) and record['path'].startswith('data/'),record['path']
            b=z.read(record['path']);assert len(b)==record['bytes'] and hashlib.sha256(b).hexdigest()==record['sha256']
            if target.exists():assert target.read_bytes()==b,record['path']
            else:target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(b)
    print(json.dumps({'status':'PASS','asset':p.name,'verified_files':len(manifest)}))
