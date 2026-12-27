"""External checks are opt-in and limited to static publisher records."""
import http.client, os, time
from urllib.parse import urlsplit
from . import db

def check(key,field='official_url'):
    url=db.CAT[key][field]
    parsed=urlsplit(url)
    if parsed.scheme!='https' or parsed.username or parsed.port:
        raise ValueError
    with db.connection() as c:
        row=c.execute('SELECT checked,status FROM verifications WHERE resource=? AND url=?',(key,url)).fetchone()
        if row and time.time()-row[0]<86400:
            return row[1]
        conn=http.client.HTTPSConnection(parsed.hostname,timeout=3)
        try:
            conn.request('HEAD',parsed.path or '/')
            status=conn.getresponse().status
        except (OSError,http.client.HTTPException):
            status=0
        finally:
            conn.close()
        c.execute('INSERT OR REPLACE INTO verifications VALUES(?,?,?,?)',(key,url,time.time(),status))
        return status
