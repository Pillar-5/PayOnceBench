"""Transparent transport to actual public Sepolia RPCs. Never creates blockchain responses."""
import http.server,urllib.request,urllib.error,json,argparse,pathlib,datetime,hashlib
p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=18090);a=p.parse_args()
endpoints={'/primary':'https://ethereum-sepolia-rpc.publicnode.com','/independent':'https://sepolia.gateway.tenderly.co'}
class Bridge(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):
        if self.path not in endpoints:self.send_error(404);return
        raw=self.rfile.read(int(self.headers.get('Content-Length','0')))
        try:
            req=urllib.request.Request(endpoints[self.path],data=raw,headers={'Content-Type':'application/json','User-Agent':'PayOnceBench/2.0'})
            with urllib.request.urlopen(req,timeout=60) as r:body=r.read();status=r.status
        except urllib.error.HTTPError as e:body=e.read();status=e.code
        except Exception:
            self.send_response(502);self.end_headers();return
        self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers()
        try:self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):pass
server=http.server.ThreadingHTTPServer(('127.0.0.1',a.port),Bridge);print(json.dumps({'port':a.port,'upstreams':endpoints,'mode':'transparent-public-RPC-transport'}),flush=True);server.serve_forever()
