"""Resolve unlisted names to corroborated publisher homepages.

Search is optional. Only public HTTPS destinations are fetched, with DNS
addresses pinned for each request. No credentials are sent to publishers.
"""
import http.client
import ipaddress
import json
import os
import re
import socket
import ssl
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlencode
import base64
from functools import lru_cache

MAX_PAGE=131072
MAX_ICON=65536
HOST=re.compile(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}')

def clean_url(url):
    if not isinstance(url,str) or len(url)>2048 or not url.isascii() or re.search(r'[\s\\\x00-\x1f\x7f]',url):
        raise ValueError('Invalid URL')
    u=urlsplit(url)
    host=u.hostname or ''
    if (u.scheme!='https' or u.netloc.lower()!=host or not HOST.fullmatch(host)
        or any(x.startswith('xn--') for x in host.split('.'))
        or host.endswith(('.local','.internal','.localhost','.test','.invalid'))):
        raise ValueError('Invalid public HTTPS URL')
    return u

def public_address(host):
    entries=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    if not entries:raise ValueError('No address')
    for family,_,_,_,addr in entries:
        ip=ipaddress.ip_address(addr[0])
        if (family not in (socket.AF_INET,socket.AF_INET6) or not ip.is_global
            or ip.is_multicast or getattr(ip,'ipv4_mapped',None)
            or getattr(ip,'sixtofour',None) or getattr(ip,'teredo',None)):
            raise ValueError('Non-public address')
    return entries[0]

def fetch(url,limit,origin=None):
    """Fetch at most one same-site redirect, checking and pinning DNS each time."""
    initial=clean_url(url)
    site=origin or initial.hostname.removeprefix('www.')
    for _ in range(2):
        u=clean_url(url)
        if u.hostname.removeprefix('www.')!=site:raise ValueError('Cross-site redirect')
        family,kind,proto,_,addr=public_address(u.hostname)
        conn=http.client.HTTPSConnection(u.hostname,timeout=5)
        sock=socket.socket(family,kind,proto)
        try:
            sock.settimeout(5)
            sock.connect(addr)
            conn.sock=ssl.create_default_context().wrap_socket(sock,server_hostname=u.hostname)
            conn.request('GET',(u.path or '/')+('?' + u.query if u.query else ''),
                         headers={'User-Agent':'SkipComment/1.0 publisher verification','Accept':'text/html,image/*;q=0.8'})
            response=conn.getresponse()
            if response.status in (301,302,303,307,308):
                location=response.getheader('Location')
                if not location:raise ValueError('Missing redirect')
                url=urljoin(url,location)
                continue
            if response.status!=200:raise ValueError('Unavailable')
            raw=response.read(limit+1)
            if len(raw)>limit:raise ValueError('Response too large')
            return url,response.headers.get_content_type(),raw
        finally:
            conn.close()
            sock.close()
    raise ValueError('Too many redirects')

class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_title=False
        self.titles=[]
        self.icons=[]
    def handle_starttag(self,tag,attrs):
        a={k:(v or "") for k,v in attrs}
        if tag=='title':self.in_title=True
        if tag=='meta' and (a.get('property','').lower()=='og:site_name' or a.get('name','').lower()=='application-name'):
            self.titles.append(a.get('content','')[:300])
        if tag=='link' and 'icon' in a.get('rel','').lower().split() and a.get('href'):
            self.icons.append(a['href'][:1000])
    def handle_endtag(self,tag):
        if tag=='title':self.in_title=False
    def handle_data(self,data):
        if self.in_title:self.titles.append(data[:300])

def normal(s):
    return re.sub(r'[^a-z0-9]','',s.casefold())

def name_matches(name, title):
    n=normal(name)
    parts=re.split(r'\s*[|–—:]\s*|\s+-\s+',title)
    return len(n)>=3 and any(normal(p)==n for p in parts)

def logo_data(url,site):
    try:
        _,mime,raw=fetch(url,MAX_ICON,site)
        if raw.startswith(b'\x89PNG\r\n\x1a\n'):mime='image/png'
        elif raw.startswith(b'\x00\x00\x01\x00'):mime='image/x-icon'
        elif raw.startswith(b'\xff\xd8\xff'):mime='image/jpeg'
        elif raw.startswith(b'RIFF') and raw[8:12]==b'WEBP':mime='image/webp'
        else:
            # Accept a restricted subset of SVG. No scripts, styles, links or references.
            if b'<!' in raw or b'<?' in raw:return None
            root=ET.fromstring(raw)
            allowed={'svg','g','path','circle','rect','ellipse','polygon','polyline','line'}
            attrs={'viewBox','width','height','d','fill','stroke','stroke-width','stroke-linecap',
                   'stroke-linejoin','fill-rule','clip-rule','opacity','fill-opacity','stroke-opacity',
                   'transform','x','y','x1','x2','y1','y2','cx','cy','r','rx','ry','points'}
            if root.tag not in ('svg','{http://www.w3.org/2000/svg}svg'):return None
            for el in root.iter():
                if el.tag.removeprefix('{http://www.w3.org/2000/svg}') not in allowed:return None
                if any(k not in attrs or not re.fullmatch(r'[a-zA-Z0-9#.,%() +\-]*',v)
                       or 'url' in v.lower() for k,v in el.attrib.items()):return None
            raw=ET.tostring(root,encoding='utf-8')
            mime='image/svg+xml'
        return 'data:'+mime+';base64,'+base64.b64encode(raw).decode()
    except (OSError,ValueError,http.client.HTTPException,ET.ParseError):
        return None

@lru_cache(maxsize=128)
def site_logo(url,name):
    """Best-effort favicon for a reviewed site without bundled artwork."""
    try:
        u=clean_url(url)
        site=u.hostname.removeprefix('www.')
        final,mime,raw=fetch(url,MAX_PAGE,site)
        if mime not in ('text/html','application/xhtml+xml'):return None
        page=Page();page.feed(raw.decode('utf-8','replace'))
        if not any(name_matches(name,t) for t in page.titles):return None
        for href in page.icons[:2]+['/favicon.ico']:
            icon=logo_data(urljoin(final,href),site)
            if icon:return icon
    except (OSError,ValueError,http.client.HTTPException):
        pass
    return None

def search(name):
    key=os.getenv('BRAVE_KEY','').strip()
    if not key:return []
    conn=http.client.HTTPSConnection('api.search.brave.com',timeout=5)
    try:
        conn.request('GET','/res/v1/web/search?'+urlencode({'q':name+' official website','count':5}),
                     headers={'X-Subscription-Token':key,'Accept':'application/json'})
        r=conn.getresponse()
        if r.status!=200:return []
        raw=r.read(262145)
        if len(raw)>262144:return []
        return [x['url'] for x in json.loads(raw).get('web',{}).get('results',[])
                if isinstance(x,dict) and isinstance(x.get('url'),str)][:5]
    except (OSError,http.client.HTTPException,ValueError,TypeError,AttributeError):
        return []
    finally:conn.close()

def resolve(names,links=(),hints=None):
    """Return matches and unresolved names. Hints alone never establish identity."""
    hints=hints or {}
    matches=[];unresolved=[]
    for index,name in enumerate(names[:8]):
        if index>=3:
            unresolved.append(name);continue
        candidates=[hints.get(name,''),*(x.get('url','') for x in links)]
        def candidates_with_search():
            yield from candidates
            yield from search(name)
        seen=set()
        for candidate in candidates_with_search():
            try:
                u=clean_url(candidate)
                site=u.hostname.removeprefix('www.')
                labels=site.split('.')
                multi=('.co.in','.co.uk','.com.au','.co.jp','.com.br','.co.nz','.co.za')
                count=3 if site.endswith(multi) else 2
                if len(labels)!=count:continue
                brand_label=labels[0]
                if normal(name)!=normal(brand_label):continue
                root='https://'+u.hostname+'/'
                if root in seen:continue
                seen.add(root)
                final,mime,raw=fetch(root,MAX_PAGE,site)
                if mime not in ('text/html','application/xhtml+xml'):continue
                page=Page();page.feed(raw.decode('utf-8','replace'))
                if not any(name_matches(name,t) for t in page.titles):continue
                icon=None
                for href in (page.icons[:2]+['/favicon.ico']):
                    icon=logo_data(urljoin(final,href),site)
                    if icon:break
                matches.append(dict(name=name,official_url=final,logo_data=icon,
                                    verification='Website name and page title match'))
                break
            except (OSError,ValueError,http.client.HTTPException):
                continue
        else:unresolved.append(name)
    return matches,unresolved
