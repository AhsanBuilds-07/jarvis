"""Local Linux dashboard. Only serve bundled assets and read-only metrics."""
import os, shutil, time, json
from pathlib import Path
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

os.chdir(Path(__file__).resolve().parent / 'dist')

def sample():
    with open('/proc/stat') as f:
        ticks = list(map(int, f.readline().split()[1:9]))
    return sum(ticks), sum(ticks[3:5])

def metrics():
    total, idle = sample()
    time.sleep(.2)
    t, i = sample()
    memory = {line.split(':')[0]: int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()}
    disk = shutil.disk_usage('/')
    return dict(cpu=round(100*(1-(i-idle)/max(1,t-total))),
                ram=round(100*(1-memory['MemAvailable']/memory['MemTotal'])),
                disk=round(100*disk.used/disk.total))

class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get('Host') not in ('127.0.0.1:8765','localhost:8765'):
            return self.send_error(403)
        if self.path != '/metrics':
            return super().do_GET()
        data=json.dumps(metrics()).encode()
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(data)

if __name__ == '__main__':
    print('Open http://127.0.0.1:8765  •  Ctrl+C to stop', flush=True)
    ThreadingHTTPServer(('127.0.0.1',8765), Handler).serve_forever()
