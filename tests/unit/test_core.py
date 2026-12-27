import json,unittest,tempfile,time
from pathlib import Path
from unittest.mock import patch
from backend import app,db,providers,recognition,media
from tests.integration.bridge import request

class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        old=db.FILE
        self.addCleanup(setattr,db,'FILE',old)
        db.FILE=Path(tmp.name)/'test.sqlite'
        db.setup()
        app.REQUESTS.clear()

    def test_parse(self):
        for url in ['https://youtu.be/abcdefghijk?si=abc','https://www.youtube.com/shorts/abcdefghijk','https://youtube.com/watch?v=abcdefghijk&t=12']:
            self.assertEqual(providers.parse(url),('youtube','abcdefghijk','https://www.youtube.com/watch?v=abcdefghijk'))
        self.assertEqual(providers.parse('https://cdn.example.org/a.mp4?utm_source=test')[2],'https://cdn.example.org/a.mp4')

    def test_unsafe(self):
        for url in ['http://example.org/a.mp4','https://localhost/a.mp4','https://127.0.0.1/a.mp4','https://a.org@b.org/x.mp4','https://a.org:80/a.mp4','https://a.org/../x.mp4','file:///etc/passwd','https://a.org/x.mp4?token=key','https://youtube.com.evil.org/shorts/abcdefghijk']:
            with self.assertRaises(ValueError):
                providers.parse(url)

    @patch.dict('os.environ',{'MEDIA_HOSTS':'media.example.org'})
    @patch('socket.getaddrinfo',return_value=[(2,1,6,'',('169.254.169.254',443))])
    def test_private_dns_mock(self,_):
        with self.assertRaises(ValueError):
            providers.download('https://media.example.org/a.mp4')

    def test_rank(self):
        hits,_=recognition.rank([('OCR','gamma.app and figma.com',12),('speech','figma',7)])
        self.assertEqual({x['name'] for x in hits},{'Figma','Gamma'})
        self.assertEqual(hits[0]['timestamp'],7)
        self.assertFalse(recognition.rank([('description','https://gamma.app.evil.org',None)])[0])
        self.assertFalse(recognition.rank([('vision','Canva',None)])[0])
        hits,options=recognition.rank([('description','text to presentation',None)])
        self.assertFalse(hits)
        self.assertTrue(len(options)>=3)

    def test_bad_file(self):
        self.assertEqual(request('POST','/api/analyze/image',b'hello',{'Content-Type':'image/png'})[0],400)
        self.assertEqual(request('POST','/api/analyze/video',b'hello',{'Content-Type':'video/mp4'})[0],400)
        self.assertEqual(request('GET','/api/health',headers={'Host':'attacker.example'})[0],403)

    def test_cleanup(self):
        before=set(db.BASE.glob('media-*'))
        with self.assertRaises(Exception):
            media.extract(b'\xff\xd8\xffbroken',False,print,[])
        self.assertEqual(before,set(db.BASE.glob('media-*')))

    def test_expiry(self):
        with db.connection() as c:
            c.execute("INSERT INTO jobs VALUES('x',NULL,'completed','done',0,1)")
            c.execute("INSERT INTO results VALUES('x','{}')")
        db.purge()
        with db.connection() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM results').fetchone()[0],0)

    def test_rate(self):
        app.REQUESTS.extend([time.monotonic()]*30)
        self.assertEqual(request('POST','/api/feedback',b'{}')[0],429)

    @patch.dict('os.environ',{'MEDIA_HOSTS':'files.example.org'})
    @patch('socket.getaddrinfo',return_value=[(2,1,6,'',('93.184.216.34',443))])
    @patch('socket.create_connection')
    @patch('ssl.create_default_context')
    @patch('http.client.HTTPSConnection')
    def test_direct_mock(self,conn,tls,sock,dns):
        response=conn.return_value.getresponse.return_value
        response.status=302
        url='https://files.example.org/a.mp4'
        with self.assertRaises(ValueError):
            providers.download(url)
        response.status=200
        response.headers.get_content_type.return_value='video/mp4'
        response.getheader.return_value='4'
        response.read1.side_effect=[b'test',b'']
        self.assertEqual(providers.download(url),b'test')
        sock.assert_called_with(('93.184.216.34',443),timeout=6)
        self.assertEqual(tls.return_value.wrap_socket.call_args.kwargs['server_hostname'],'files.example.org')

    def test_context(self):
        hits,alts=recognition.rank([('OCR','Figma',0),('description','Canva',None)])
        self.assertEqual([x['name'] for x in hits],['Figma'])
        self.assertEqual(alts[0]['name'],'Canva')
        self.assertTrue(recognition.suspicious('https://gamma.app.bad.example/'))
        self.assertFalse(recognition.rank([('description','https://other.example/gamma.app',None)])[0])
        self.assertEqual(recognition.rank([('speech','gamma dot app.',4)])[0][0]['id'],'gamma.app')

    @patch.dict('os.environ',{'BRAVE_KEY':'test'})
    @patch('http.client.HTTPSConnection')
    def test_search_mock(self,conn):
        response=conn.return_value.getresponse.return_value
        response.status=200
        response.read.return_value=json.dumps({'web':{'results':[
            {'url':'https://gamma.app.fake.org','title':'Gamma'},
            {'url':'https://www.figma.com','title':'Figma design'}
        ]}}).encode()
        self.assertEqual(providers.search([db.CAT['figma.com']]),{'figma.com'})
