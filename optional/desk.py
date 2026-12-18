"""Optional loopback-only tracker. Serve only the dashboard and its assets."""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import json,secrets,webbrowser
from urllib.parse import urlsplit
import board,setup_api

def serve(setup=False):
    if not setup and not (board.D/'index.html').exists():board.main(['init'])
    token=secrets.token_urlsafe(32)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def reply(self,data,kind='text/plain',code=200):
            self.send_response(code)
            self.send_header('Content-Type',kind+'; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('X-Frame-Options','DENY')
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        def do_GET(self):
            if self.headers.get('Host')!=addr:return self.send_error(403)
            path=urlsplit(self.path).path
            if path in ('/','/setup','/Set-up.html'):
                src=board.D/'index.html' if path=='/' and (board.D/'index.html').is_file() else board.ROOT/'Set-up.html'
                data=src.read_text(encoding='utf-8').replace('<head>','<head><meta name="local-key" content="'+token+'">')
                return self.reply(data.encode(),'text/html')
            for asset in ('assets/setup.js','assets/setup.css','assets/suggest.js','assets/accounts.js','assets/app.js','assets/app.css','assets/catalog.js','latest.js','stamp.js','START.md','GUIDE.md','DAILY.md','directory/README.md','GIGS.md','SCHEDULE.md','directory/boards.csv','directory/employers.csv','directory/directories.csv','directory/gigs.csv'):
                if path=='/'+asset:
                    f=(board.D if asset in ['latest.js','stamp.js'] else board.ROOT)/asset
                    if f.exists():return self.reply(f.read_bytes(),{'.js':'text/javascript','.css':'text/css','.csv':'text/csv'}.get(f.suffix,'text/plain'))
            self.send_error(404)
        def do_POST(self):
            if (self.headers.get('Host')!=addr or self.headers.get('Origin')!=origin or self.headers.get('X-Board-Key')!=token
                or self.path not in setup_api.ENDPOINTS|{'/choice'}):return self.send_error(403)
            try:
                n=int(self.headers.get('Content-Length',0))
                if self.path in setup_api.ENDPOINTS:
                    if not 0<n<=120000 or self.headers.get_content_type()!='application/json':return self.send_error(400)
                    try:
                        with board.lock():
                            obj=setup_api.action(self.path,json.loads(self.rfile.read(n)))
                        return self.reply(board.dump(obj).encode(),'application/json')
                    except (ValueError,TypeError,KeyError,OSError,RecursionError,setup_api.subprocess.TimeoutExpired) as err:
                        reason=str(err) if isinstance(err,ValueError) else 'Could not complete this step. Check the folder and try again.'
                        return self.reply(board.dump({'ok':False,'message':reason[:1200]}).encode(),'application/json',400)
                if not 0<n<500:return self.send_error(400)
                choices=json.loads(self.rfile.read(n))
                with board.lock():
                    if not isinstance(choices,dict) or len(choices)!=1 or not set(choices)<={r['id'] for r in board.get(board.D/'review.json',[])}:raise ValueError()
                    board.decisions(choices)
                    result=board.rebuild()
                picks=dict(quick=result['quick'],updated=result['updated'])
                self.reply(board.dump(picks).encode(),'application/json')
            except (ValueError,OSError,KeyError,TypeError):self.send_error(409)
    with ThreadingHTTPServer(('127.0.0.1',0),Handler) as http:
        addr='127.0.0.1:'+str(http.server_port)
        origin='http://'+addr
        target=origin+('/setup' if setup else '')
        print('Local dashboard',target,'· Ctrl+C to stop',flush=True)
        webbrowser.open(target)
        try:http.serve_forever()
        except KeyboardInterrupt:pass
