"""Run the actual HTTP handler on a connected stream with no TCP listener."""
import base64, http.client, json, socket, sys, threading, tempfile
from pathlib import Path
from backend import app,db

def request(method,path,data=b'',headers=None):
    client,server=socket.socketpair()
    def handle():
        with server:
            app.Handler(server,('127.0.0.1',0),None)
    t=threading.Thread(target=handle)
    t.start()
    c=http.client.HTTPConnection('127.0.0.1',app.PORT)
    c.sock=client
    c.request(method,path,data,headers or {})
    r=c.getresponse()
    raw=r.read()
    c.close()
    t.join()
    return r.status,raw

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:
        db.FILE=Path(folder)/'api.sqlite'
        db.setup()
        for line in sys.stdin:
            d=json.loads(line)
            code,raw=request(d['method'],d['path'],base64.b64decode(d['data']),d['headers'])
            print(json.dumps([code,raw.decode()]),flush=True)
        app.POOL.shutdown()
