"""Build an offline browser regression page from real HTTP-handler responses.

Run scripts/check.sh first to generate .local/samples/0.png. Open the generated
file in a browser. The page tests DOM interactions using recorded API responses.
"""
import base64
import json
import os
import tempfile
import time
from pathlib import Path

os.environ.update(LINKLENS_TEST='1', YOUTUBE_API_KEY='', BRAVE_KEY='', VISION_MODEL='', INSTAGRAM_USER_ID='', INSTAGRAM_ACCESS_TOKEN='')
from backend import db, app
from tests.integration.bridge import request


def main():
    with tempfile.TemporaryDirectory() as folder:
        db.FILE = Path(folder) / 'browser.sqlite'
        db.setup()
        headers = {'X-Visitor': 'a' * 32, 'Content-Type': 'application/json'}
        fixtures = {}

        def call(method, path, body=b'', extra=None):
            code, raw = request(method, path, body, {**headers, **(extra or {})})
            return [code, json.loads(raw)]

        for path in ['directory', 'account/status', 'health']:
            fixtures['/api/' + path] = call('GET', '/api/' + path)
        for url in ['https://www.instagram.com/p/DhcOuINDKQM/',
                    'https://www.instagram.com/reel/ABC1234/',
                    'https://www.youtube.com/shorts/abcdefghijk',
                    'https://example.org/unknown']:
            fixtures[url] = call('POST', '/api/analyze/url', json.dumps({'url': url}).encode())

        image = Path('.local/samples/0.png').read_bytes()
        starts = {
            'text': call('POST', '/api/analyze/text', b'{"text":"Try gamma.app"}'),
            'unknown': call('POST', '/api/analyze/text', b'{"text":"Unknown private tool"}'),
            'image': call('POST', '/api/analyze/image', image, {'Content-Type': 'image/png'}),
        }
        for key, start in starts.items():
            fixtures[key] = start
            job = start[1]['job_id']
            for _ in range(1000):
                status = call('GET', '/api/jobs/' + job)
                if status[1]['status'] == 'completed':
                    break
                if status[1]['status'] == 'failed':
                    raise RuntimeError(status)
                time.sleep(.02)
            else:
                raise RuntimeError('Job timed out')
            fixtures['/api/jobs/' + job] = status
            fixtures['/api/results/' + job] = call('GET', '/api/results/' + job)

        script = Path('frontend/app.js').read_text().replace('export ', '').replace('location.assign(', 'window.testNavigate(')
        css = Path('frontend/style.css').read_text()
        html = Path('frontend/index.html').read_text()
        html = html.replace('<link rel="icon" href="/mark.svg"><link rel="manifest" href="/manifest.webmanifest">', '')
        html = html.replace('<link rel="stylesheet" href="/style.css"><script type="module" src="/app.js"></script>', '<style>' + css + '</style>')
        html = html.replace('src="/mark.svg"', 'src="data:image/svg+xml,' + Path('frontend/mark.svg').read_text().replace('#', '%23').replace('"', "'") + '"')
        setup = """
        const fixtures = FIXTURES;
        window.fetch = async (path, opts={}) => {
          let entry = fixtures[path];
          if(path === '/api/analyze/url') entry = fixtures[JSON.parse(opts.body).url];
          if(path === '/api/analyze/text') entry = fixtures[JSON.parse(opts.body).text === 'Try gamma.app' ? 'text' : 'unknown'];
          if(path === '/api/analyze/image') entry = fixtures.image;
          if(!entry) entry = [200, {ok:true}];
          return new Response(JSON.stringify(entry[1]), {status:entry[0], headers:{'Content-Type':'application/json'}});
        };
        """.replace('FIXTURES', json.dumps(fixtures).replace('<', '\\u003c'))
        checks = """
        window.testNavigate = path => {
          if(!path.startsWith('/results/')) throw Error('Unexpected navigation');
          main.replaceChildren();
          window.rendered = results(path.slice(9));
        };
        const sleep = ms => new Promise(r => setTimeout(r, ms));
        async function waitFor(test) {
          for(let i=0;i<500;i++){if(test())return;await sleep(20)}
          throw Error('Timed out: '+document.querySelector('main').textContent.slice(0,300));
        }
        const check = (value, message) => {if(!value)throw Error(message)};
        const click = (root, label) => {
          const button=[...root.querySelectorAll('button')].find(b=>b.textContent===label);
          check(button,'Missing '+label);button.click();
        };
        (async()=>{
          const report=document.createElement('pre');report.id='test-report';document.body.prepend(report);
          const pass=s=>report.textContent+='PASS '+s+'\\n';
          await waitFor(()=>document.querySelector('.composer'));
          for(const url of ['https://www.instagram.com/p/DhcOuINDKQM/',
                            'https://www.instagram.com/reel/ABC1234/',
                            'https://www.youtube.com/shorts/abcdefghijk']) {
            const input=document.querySelector('input[type=url]');
            input.value=url;input.dispatchEvent(new Event('input'));
            document.querySelector('form').requestSubmit();
            await waitFor(()=>document.querySelector('#progress button'));
            check(document.querySelector('#progress').textContent.includes('caption'),'Missing fallback');
            pass(url);
          }
          click(document.querySelector('#progress'),'Caption or description');
          const desc=document.querySelector('textarea');check(!desc.hidden,'Caption hidden');
          desc.value='Try gamma.app';desc.dispatchEvent(new Event('input'));
          document.querySelector('form').requestSubmit();
          await waitFor(()=>document.querySelector('main h2')?.textContent.includes('Identified'));
          check(document.querySelector('main article'),'Missing result card');pass('caption result');
          main.replaceChildren();home();
          const bytes=Uint8Array.from(atob(IMAGE),c=>c.charCodeAt(0));
          const transfer=new DataTransfer();
          transfer.items.add(new File([bytes],'sample.png',{type:'image/png'}));
          const input=document.querySelector('input[type=file]');
          input.files=transfer.files;input.dispatchEvent(new Event('change'));
          check(document.querySelector('form small').textContent.includes('sample.png'),'Upload not attached');
          document.querySelector('form').requestSubmit();
          await waitFor(()=>document.querySelector('main .notice'));
          check(document.querySelector('main .notice').textContent.includes('user uploaded screenshot'),'Wrong upload result');
          pass('screenshot upload result');
          main.replaceChildren();home();
          const url=document.querySelector('input[type=url]');
          url.value='https://example.org/unknown';url.dispatchEvent(new Event('input'));
          document.querySelector('form').requestSubmit();
          await waitFor(()=>document.querySelector('#progress').textContent.includes('Check the input'));
          pass('unknown URL rejected');
          report.textContent+='All browser checks passed.';
        })().catch(e=>{document.body.prepend(Object.assign(document.createElement('pre'),{textContent:'FAIL '+e.stack}))});
        """.replace('IMAGE', json.dumps(base64.b64encode(image).decode()))
        html = html.replace('</body>', '<script>' + setup + '\n' + script + '\n' + checks + '</script></body>')
        Path('.local/browser-flow.html').write_text(html)
        print('Open .local/browser-flow.html in a browser')
    app.POOL.shutdown()


if __name__ == '__main__':
    main()
