// DOM interactions against the actual HTTP handler. jsdom has no layout engine.
const {JSDOM}=require('jsdom')
const assert=require('node:assert/strict')
const worker=require('node:child_process').spawn(process.env.PYTHON||'python3',['-m','tests.integration.bridge'],{stdio:['pipe','pipe','inherit']})
const lines=require('node:readline').createInterface({input:worker.stdout})[Symbol.asyncIterator]()
const wait=ms=>new Promise(ok=>setTimeout(ok,ms))
async function http(path,{method='GET',headers={},body=''}={}){
  worker.stdin.write(JSON.stringify({path,method,headers:{...headers,'User-Agent':'SkipComment DOM tests'},data:Buffer.from(body).toString('base64')})+'\n')
  const [code,text]=JSON.parse((await lines.next()).value)
  return new Response(text,{status:code})
}
const token=crypto.randomUUID().replaceAll('-','')
let win,doc,script
async function until(test){
  for(let i=0;i<150;i++){if(test())return;await wait(20)}
  throw Error('UI timeout '+doc.body.textContent.slice(0,350))
}
async function visit(path,width=390,state={}){
  if(win)win.close()
  win=new JSDOM(await (await http(path)).text(),{runScripts:'outside-only',url:'http://127.0.0.1:8787'+path}).window
  doc=win.document
  Object.assign(win,{innerWidth:width,fetch:http,matchMedia:()=>({matches:false}),structuredClone,confirm:()=>true})
  win.HTMLDialogElement.prototype.showModal=function(){this.open=true}
  win.HTMLDialogElement.prototype.close=function(){this.open=false}
  win.localStorage.visitor=token
  Object.assign(win.localStorage,state)
  win.eval(script+';window.analyse=analyse')
  await until(()=>doc.querySelector('main h1,main h2,main article'))
  for(const el of doc.querySelectorAll('button,select,input:not([hidden]),textarea')){
    assert.ok(el.textContent.trim()||el.getAttribute('aria-label')||el.hidden,el.outerHTML)
  }
}
const get=s=>doc.querySelector(s)
const click=text=>[...doc.querySelectorAll('button')].find(b=>b.textContent===text).click()
async function run(){
  script=(await (await http('/app.js')).text()).replace(/^export /gm,'')
  for(const width of [320,360,375,390,412,430,768,1024,1440]){
    await visit('/',width)
    assert.ok(get('.composer .primary'))
    assert.match(get('.home-page').textContent,/Recently discovered/)
    assert.equal(get('.composer .primary').textContent,'Find link')
    get('#theme').click();assert.equal(doc.documentElement.dataset.theme,'dark')
  }
  get('#login').click();assert.match(get('dialog').textContent,/not configured/)
  get('dialog button').click()
  const url=get('input[type=url]')
  url.value='https://www.instagram.com/reel/ABC1234/'
  url.dispatchEvent(new win.Event('input'))
  get('form').requestSubmit()
  assert.equal(get('.provider').textContent,'Instagram Reel')
  assert.equal(url.value,'https://www.instagram.com/reel/ABC1234/')
  await until(()=>get('#progress').textContent.includes('No Instagram professional account is connected'))
  assert.doesNotMatch(get('#progress').textContent,/YouTube metadata/)
  click('Caption or description')
  assert.equal(get('textarea').hidden,false)
  click('Link')
  url.value='https://www.instagram.com/p/DhcOuINDKQM/?igsh=example'
  url.dispatchEvent(new win.Event('input'))
  assert.equal(get('.provider').textContent,'Instagram post')
  get('form').requestSubmit()
  await until(()=>get('#progress').textContent.includes('No Instagram professional account is connected'))
  assert.doesNotMatch(get('#progress').textContent,/YouTube metadata/)
  assert.ok([...doc.querySelectorAll('#progress button')].some(b=>b.textContent==='Screenshot'))
  click('Caption or description')
  assert.equal(get('textarea').hidden,false)
  get('button[aria-label="Save Figma"]').click()
  const library=win.localStorage.library
  assert.ok('figma.com' in JSON.parse(library).saved)
  await visit('/saved',390,{library})
  click('New collection');get('dialog input').value='Design';click('Save')
  const move=get('select')
  move.selectedIndex=1;move.onchange()
  assert.equal(JSON.parse(win.localStorage.library).saved['figma.com'],'Design')
  await until(()=>get('select')?.selectedIndex===1)
  await visit('/explore?scope=local')
  assert.equal(doc.querySelectorAll('.card').length,12)
  click('Next');click('List view');assert.ok(get('.list'))
  get('main input').value='Supabase';get('main input').oninput()
  assert.equal(doc.querySelectorAll('.card').length,1)
  await visit('/explore')
  await until(()=>doc.querySelectorAll('.card').length===12)
  get('main input').value='Supabase';get('main input').oninput()
  await until(()=>doc.querySelectorAll('.card').length===1)
  await visit('/trending')
  await until(()=>doc.body.textContent.includes('Not enough activity'))
  assert.match(doc.body.textContent,/Not enough activity/)
  await visit('/resource/gamma')
  assert.equal(get('h1').textContent,'Gamma')
  assert.ok(get('link[rel=canonical]').href.endsWith('/resource/gamma'))
  const result=await win.eval("analyse('text','gamma.app figma.com','',''.toString.bind(''))")
  await visit('/results/'+result.id)
  assert.equal(doc.querySelectorAll('main>.simple-result').length,2)
  assert.ok(get('meta[name=robots]').content.includes('noindex'))
  click('Report or confirm');click('Send feedback')
  await until(()=>get('#toast').textContent.includes('saved'))
  await visit('/share?url=https%3A%2F%2Fyoutu.be%2Fabcdefghijk')
  assert.equal(get('input[type=url]').value,'https://youtu.be/abcdefghijk')
  console.log('DOM flows passed across nine window settings. No visual layout measurement.')
}
run().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>{win?.close();worker.stdin.end()})
