const browser=typeof document!=='undefined'
const random=()=>crypto.randomUUID().replaceAll('-','')
const visitor=browser?(localStorage.visitor ||= random()):random()
export async function request(path,options={}) {
  const response=await fetch('/api/'+path,{...options,headers:{...options.headers,'X-Visitor':visitor}})
  const data=await response.json()
  if(!response.ok) throw Error(data.message||'Result expired or unavailable.')
  return data
}
const json=body=>({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
const post=(path,body)=>request(path,json(body))
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms))
async function poll(id,update) {
  let failures=0
  for(;;){
    let job
    try{job=await request('jobs/'+id);failures=0}
    catch(e){
      if(!(e instanceof TypeError)||++failures>5)throw e
      update('Connection lost. Reconnecting…')
      await delay(500*2**failures);continue
    }
    if(['failed','cancelled'].includes(job.status))throw Error(job.stage)
    if(job.status==='completed')return request('results/'+id)
    update(job.stage)
    await delay(420)
  }
}
export async function analyse(mode,value,context,update,started=()=>{},prior=null,instagramUsername=null) {
  const body=['video','image'].includes(mode)
    ?{method:'POST',headers:{'Content-Type':value.type,'X-Context':encodeURIComponent(context)},body:value}
    :json({[mode]:value,...(mode==='url'&&instagramUsername?{instagram_username:instagramUsername}:{})})
  if(prior&&mode!=='url')body.headers['X-Prior']=prior
  const start=await request('analyze/'+mode,body)
  if(!start.job_id)return start
  started(start.job_id)
  return {...await poll(start.job_id,update),cached:start.cached}
}
const paths={
  scan:'M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5M8 12h8m-4-4v8',
  layers:'m12 3 9 5-9 5-9-5 9-5m-9 9 9 5 9-5m-18 4 9 5 9-5',
  bookmark:'M6 3h12v18l-6-4-6 4z',arrow:'M4 12h16m-6-6 6 6-6 6',
  link:'M10 13a5 5 0 0 0 7 0l4-4a5 5 0 0 0-7-7l-2 2M14 11a5 5 0 0 0-7 0l-4 4a5 5 0 0 0 7 7l2-2',
  image:'M3 3h18v18H3z M3 17l5-5 4 4 4-5 5 6M8 7v1',
  video:'M3 5h13v14H3z M16 10l6-4v12l-6-4',text:'M4 7V4h16v3M12 4v16M8 20h8',
  light:'M20 15A9 9 0 0 1 9 3a9 9 0 1 0 11 12Z',dark:'M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0',
  paste:'M8 5H5v16h14V5h-3M9 3h6v4H9zM9 12h6m-6 4h4',close:'m6 6 12 12M18 6 6 18',
  explore:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',trend:'M2 18l8-8 4 4 8-9m-7 0h7v7',
  instagram:'M8 3h8a5 5 0 0 1 5 5v8a5 5 0 0 1-5 5H8a5 5 0 0 1-5-5V8a5 5 0 0 1 5-5M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0m1-5h.1',
  youtube:'M4 5q8-1 16 0 3 0 3 7t-3 7q-8 1-16 0-3 0-3-7t3-7M10 9l5 3-5 3z'
}
function icon(name){
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg')
  for(const [k,v] of Object.entries({viewBox:'0 0 24 24',fill:'none',stroke:'currentColor','stroke-width':1.8,'stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':true}))svg.setAttribute(k,v)
  const path=document.createElementNS(svg.namespaceURI,'path')
  path.setAttribute('d',paths[name]);svg.append(path);return svg
}
const $=selector=>document.querySelector(selector)
function add(parent,tag,text='',cls=''){
  const el=document.createElement(tag);el.className=cls;el.textContent=text;parent.append(el);return el
}
function btn(parent,text,click,cls='',glyph){
  const b=add(parent,'button','',cls);b.type='button';b.title=text;b.setAttribute('aria-label',text)
  if(glyph)b.append(icon(glyph))
  if(cls!=='icon')add(b,'span',text)
  b.onclick=async()=>{try{await click(b)}catch(e){notify(e.message)}}
  return b
}
function link(parent,text,href,cls=''){const a=add(parent,'a',text,cls);a.href=href;return a}
function field(parent,label,value=''){
  const el=add(parent,'input');el.placeholder=label;el.setAttribute('aria-label',label);el.value=value;return el
}
function select(parent,label,values,onchange){
  const el=add(parent,'select');el.setAttribute('aria-label',label)
  values.forEach(x=>add(el,'option',x).value=x);el.onchange=onchange;return el
}
function modal(title){
  const d=$('#dialog');d.replaceChildren()
  const row=add(d,'div','','split');add(row,'h2',title)
  btn(row,'Close',()=>d.close(),'icon','close')
  if(!d.open)d.showModal()
  return d
}
let timer
function notify(text){
  const el=$('#toast');el.textContent=text;clearTimeout(timer)
  timer=setTimeout(()=>el.textContent='',3700)
}
const read=(storage,key,initial)=>JSON.parse(storage.getItem(key)||'null')||initial
let state=browser?read(localStorage,'library',{saved:{},collections:[],history:[]}):null
let personal=null
let signed=false,main,catalog=[],categories=[],sync=Promise.resolve()
function persist(){
  if(!signed)localStorage.library=JSON.stringify(state)
  else {
    const copy=structuredClone(state)
    sync=sync.then(()=>post('account/sync',{library:copy})).catch(()=>notify('Sync failed. Keep this page open and retry.'))
  }
}
function observe(r,action){
  if(signed&&personal?.consent&&personal.enabled)post('interactions',{resource_id:r.id,action}).catch(()=>{})
}
function event(r,action,result_id){
  if(r.id.startsWith('ext-'))return
  post('event',{resource_id:r.id,action,result_id}).catch(()=>{})
}
function toggle(r,b){
  const removing=r.id in state.saved
  if(removing)delete state.saved[r.id]
  else {state.saved[r.id]='';event(r,'save')}
  observe(r,removing?'unsave':'save')
  persist()
  if(location.pathname==='/saved'){
    notify(removing?'Removed from saved':'Saved')
    return saved()
  }
  b.setAttribute('aria-pressed',r.id in state.saved)
  const label=(r.id in state.saved?'Remove saved ':'Save ')+r.name
  b.setAttribute('aria-label',label);b.title=label
  if(b.querySelector('span'))b.querySelector('span').textContent=r.id in state.saved?'Remove saved':'Save'
  notify(r.id in state.saved?'Saved':'Removed from saved')
}
function saveButton(parent,r,compact=false){
  const b=btn(parent,'Save '+(compact?r.name:''),el=>toggle(r,el),compact?'icon':'','bookmark')
  b.setAttribute('aria-pressed',r.id in state.saved)
  const label=(r.id in state.saved?'Remove saved ':'Save ')+r.name
  b.setAttribute('aria-label',label);b.title=label
  if(!compact)b.querySelector('span').textContent=r.id in state.saved?'Remove saved':'Save'
}
function section(title,to){
  const s=add(main,'section'),top=add(s,'div','','split')
  add(top,'h2',title)
  if(to)link(top,'View all →',to,'more')
  return s
}
function identity(parent,r,detail=false,headingTag='h1'){
  const box=add(parent,'div','','identity')
  add(box,'span',r.name.slice(0,2),'badge').setAttribute('aria-hidden',true)
  const copy=add(box,'div')
  if(detail)add(copy,headingTag,r.name)
  else link(copy,r.name,'/resource/'+r.slug)
  add(copy,'small',detail?r.id:r.category)
}
function cards(parent,items,view='grid',custom){
  const wrap=add(parent,'div','',view)
  for(const r of items){
    const a=add(wrap,'article','','card'),top=add(a,'div','','split')
    identity(top,r);saveButton(top,r,true);add(a,'p',r.description)
    if(custom)custom(a,r)
  }
  return wrap
}
const picks=()=>['figma','gamma','supabase','canva','zotero','lichess'].map(s=>catalog.find(r=>r.slug===s)).filter(Boolean)
function home(){
  const hero=add(main,'section','','hero discovery-hero')
  const intro=add(hero,'div','','hero-intro')
  const eyebrow=add(intro,'div','','eyebrow')
  eyebrow.append(icon('scan'));add(eyebrow,'span','RESOURCE DISCOVERY')
  const title=add(intro,'h1','Found it in a video?')
  add(title,'br');add(title,'em','Find the link.')
  add(intro,'p','Turn a screenshot, caption or video into a starting point for finding the official website.')
  const badges=add(intro,'div','','hero-badges')
  for(const [glyph,label] of [['image','Screenshots'],['text','Captions'],['video','Videos']]){
    const badge=add(badges,'span','','hero-badge');badge.append(icon(glyph));add(badge,'span',label)
  }
  composer(hero)
  const guide=add(main,'section','','guide')
  const heading=add(guide,'div','','guide-heading')
  const label=add(heading,'div','','eyebrow');label.append(icon('layers'));add(label,'span','HOW IT WORKS')
  add(heading,'h2','From a clue to a useful link')
  const steps=add(guide,'div','','guide-steps')
  for(const [n,glyph,name,copy] of [
    ['01','image','Add a clue','Upload a screenshot or video, or paste the caption.'],
    ['02','scan','Review the match','Check the evidence and confidence shown with each result.'],
    ['03','link','Visit the publisher','Open the reviewed website when a match is identified.']
  ]){
    const card=add(steps,'article','','guide-card')
    const top=add(card,'div','','guide-card-top')
    const symbol=add(top,'span','','guide-icon');symbol.append(icon(glyph))
    add(top,'span',n,'step-number')
    add(card,'h3',name);add(card,'p',copy)
  }
  const recent=state.history.map(id=>catalog.find(r=>r.id===id)).filter(Boolean)
  if(signed&&personal&&!personal.onboarded)link(main,'Choose your interests','/interests','button')
  if(recent.length)cards(section('Recently discovered','/saved'),recent.slice(0,3))
  if(signed&&personal?.enabled){
    const target=section('For You','/for-you')
    request('recommendations?limit=3').then(data=>{if(data.resources.length)cards(target,data.resources)}).catch(()=>{})
  }
  const hot=catalog.filter(r=>r.trend).sort((a,b)=>b.trend-a.trend)
  cards(section(hot.length?'Trending on SkipComment':'Curated picks',hot.length?'/trending?scope=local':'/explore'),hot.length?hot.slice(0,3):picks().slice(0,3))
  const row=add(section('Browse categories'), 'div','','row')
  for(const k of ['AI Tools','Developer Tools','Design','Games','Student Resources','Open Source'])
    link(row,k,'/explore?category='+encodeURIComponent(k),'button chip')
}
function instagramKind(value){
  const match=/^https:\/\/(?:(?:www|m)\.)?instagram\.com\/(p|reels?)\/[a-zA-Z0-9_-]{5,32}\/?(?:[?#][^\s]*)?$/.exec(value.trim())
  return match ? (match[1]==='p'?'post':'Reel') : null
}
function composer(container){
  const form=add(container,'form','','composer')
  const head=add(form,'div','','composer-head')
  const mark=add(head,'span','','composer-mark');mark.append(icon('scan'))
  const heading=add(head,'div')
  add(heading,'small','DISCOVERY WORKSPACE');add(heading,'h2','Find a resource')
  const fieldLabel=add(form,'label','Paste a video or post link','field-label')
  fieldLabel.htmlFor='discovery-input'
  const entry=add(form,'div','','entry')
  const glyph=icon('link');entry.append(glyph)
  const draft=read(sessionStorage,'draft',{})
  let prior=draft.prior||null
  const url=field(entry,'Paste an Instagram post, Reel or video link…',draft.url||'')
  url.id='discovery-input';url.type='url';url.autocomplete='off';url.inputMode='url'
  const desc=add(entry,'textarea');desc.rows=3;desc.maxLength=3000;desc.value=draft.text||''
  desc.setAttribute('aria-label','Caption or description')
  const paste=btn(entry,'Paste link',async()=>{try{url.value=(await navigator.clipboard.readText()).trim();url.oninput()}catch{url.focus();notify('Paste your link into the field.')}},'icon','paste')
  const clear=btn(entry,'Clear input',()=>{url.value='';desc.value='';file=null;prior=null;sessionStorage.removeItem('draft');mode('url');url.focus()},'icon','close')
  const fileInput=add(form,'input');fileInput.type='file';fileInput.hidden=true
  const discovery=add(form,'details','','instagram-discovery')
  discovery.hidden=true
  add(discovery,'summary','Look up a professional creator')
  const username=field(discovery,'Creator Instagram username (without @)')
  username.maxLength=30;username.autocomplete='off'
  username.pattern='[A-Za-z0-9._]{1,30}'
  add(discovery,'small','Optional. Works for accessible professional accounts only.')
  let discoveryEnabled=false
  request('health').then(h=>{discoveryEnabled=!!h.instagram_discovery;detect()}).catch(()=>{})
  const note=add(form,'small')
  const tools=add(form,'div','','split'),options=add(tools,'div','','row')
  let file=null,current='url',busy=false
  function upload(k){fileInput.accept=k==='video'?'video/webm,video/mp4,video/quicktime':'image/png,image/jpeg,image/webp';fileInput.click()}
  const buttons={}
  for(const [key,label] of [['image','Screenshot'],['video','Video'],['text','Describe'],['url','Link']]){
    buttons[key]=btn(options,label,()=>['image','video'].includes(key)?upload(key):mode(key),'plain',key==='url'?'link':key)
  }
  form.insertBefore(options,fieldLabel)
  options.className='input-options'
  options.setAttribute('aria-label','Choose an input type')
  for(const key of ['url','image','video','text'])options.append(buttons[key])
  const submit=add(tools,'button','','primary');submit.type='submit';add(submit,'span','Analyse');submit.append(icon('arrow'))
  add(tools,'small','Only use content you can share.').className='upload-note'
  const provider=add(form,'div','','provider')
  const progress=add(container,'div');progress.id='progress';progress.setAttribute('role','status')
  function detect(){
    provider.replaceChildren()
    let host=''
    try{host=new URL(url.value).hostname.replace(/^(www|m)\./,'')}catch{}
    const instagram=instagramKind(url.value)
    discovery.hidden=!(discoveryEnabled&&current==='url'&&instagram)
    username.disabled=discovery.hidden
    if(current==='url')submit.querySelector('span').textContent='Analyse'
    if(host)provider.append(host==='instagram.com'?(instagram?'Instagram '+instagram:'Instagram'):host==='youtube.com'||host==='youtu.be'?'YouTube':host)
    else {
      for(const [glyph,label] of [['instagram','Instagram'],['youtube','YouTube'],['image','Local uploads']]){
        const item=add(provider,'span','','provider-item');item.append(icon(glyph));add(item,'span',label)
      }
    }
    clear.hidden=!url.value&&!desc.value&&!file&&!prior
    sessionStorage.draft=JSON.stringify({url:url.value,text:desc.value,prior,mode:current})
  }
  url.oninput=()=>{prior=null;progress.replaceChildren();detect()}
  desc.oninput=detect
  function mode(k){
    current=k
    submit.querySelector('span').textContent='Analyse'
    if(k==='text'||k==='url')file=null
    url.disabled=url.hidden=k!=='url';url.required=!url.hidden
    desc.hidden=k==='url';desc.required=k==='text'
    fieldLabel.textContent=k==='url'?'Paste a video or post link':k==='text'?'Caption or description':k==='image'?'Screenshot context':'Video context'
    url.id=k==='url'?'discovery-input':'discovery-link'
    desc.id=k==='url'?'discovery-caption':'discovery-input'
    fieldLabel.htmlFor='discovery-input'
    desc.placeholder=file?'Optional caption or context':'Paste a caption or describe what you saw…'
    paste.hidden=url.hidden
    glyph.replaceChildren(icon(k==='url'?'link':k).firstChild)
    for(const [key,b] of Object.entries(buttons)){
      b.hidden=false
      b.setAttribute('aria-pressed',String(key===k))
    }
    note.textContent=file?file.name+' · Only upload material you can process.':prior?'Keeping your earlier evidence. Clear the input to start over.':url.hidden&&url.value?'Adding context to your link.':''
    const kind=instagramKind(url.value)
    if(url.value&&k!=='url'){
      note.textContent='Your original link is kept for reference. '+(kind?'Instagram '+kind+' content is not read from the link. ':'')+'Only the caption or upload will be analysed.'
    }
    progress.replaceChildren();detect()
    if(k==='text')desc.focus()
  }
  function attach(f){
    if(!f||busy)return
    const video=f.type.startsWith('video/')
    if(!['image/png','image/jpeg','image/webp','video/webm','video/mp4','video/quicktime'].includes(f.type)||f.size>(video?32:8)*1024**2)return notify('Use PNG, JPEG or WebP up to 8 MB, or MP4, MOV or WebM up to 32 MB.')
    file=f;mode(video?'video':'image')
  }
  fileInput.onchange=()=>{attach(fileInput.files[0]);fileInput.value=''}
  form.ondragover=e=>{e.preventDefault();form.classList.add('drag')}
  form.ondragleave=()=>form.classList.remove('drag')
  form.ondrop=e=>{e.preventDefault();form.classList.remove('drag');attach(e.dataTransfer.files[0])}
  form.onpaste=e=>{if(e.clipboardData.files.length){e.preventDefault();attach(e.clipboardData.files[0])}}
  function recovery(msg,metadata,videoId,platform){
    progress.replaceChildren()
    add(progress,'p',msg)
    if(platform==='youtube'&&metadata?.status==='available'){
      const info=add(progress,'div','','notice')
      add(info,'small','YouTube video details')
      add(info,'strong',metadata.title)
      add(info,'p',metadata.channel)
      if(/^[A-Za-z0-9_-]{11}$/.test(videoId||'')){
        const source=link(info,'View on YouTube ↗','https://www.youtube.com/watch?v='+videoId,'more')
        source.target='_blank';source.rel='noopener noreferrer'
      }
    }else if(platform==='youtube'&&metadata?.status==='not_configured'){
      add(progress,'small','YouTube metadata is not configured on this installation.')
    }else if(platform==='youtube'&&metadata?.status==='unavailable'){
      add(progress,'small','YouTube did not return video details. The video may be unavailable or the API request may have failed.')
    }
    const row=add(progress,'div','','row')
    btn(row,'Screenshot',()=>upload('image'),'button','image')
    btn(row,'Video',()=>upload('video'),'button','video')
    btn(row,'Caption or description',()=>mode('text'),'button','text')
  }
  async function run(id){
    if(busy)return
    busy=true;progress.replaceChildren()
    const controls=[...form.elements];controls.forEach(c=>c.disabled=true)
    const stage=add(progress,'p','Checking existing discoveries…')
    const update=s=>stage.textContent=s
    function started(job){
      sessionStorage.job=job
      btn(progress,'Cancel',async b=>{await post('cancel',{job_id:job});b.disabled=true})
    }
    try{
      if(id)started(id)
      if(!id&&current==='url'){
        const health=await request('health')
        if(health.analysis_protocol!==3)throw Error('The local backend is running an older version. Restart SkipComment with ./Launch.command, then retry.')
      }
      const result=id?await poll(id,update):await analyse(current,file||(current==='url'?url.value.trim():desc.value.trim()),desc.value,update,started,prior,current==='url'&&!discovery.hidden?username.value.trim().replace(/^@/,'')||null:null)
      sessionStorage.removeItem('job')
      if(result.status==='needs_input')return recovery(result.message||'Please add a caption, screenshot or video.',result.metadata,result.video_id,result.source_platform)
      sessionStorage['source:'+result.id]=url.value
      if(file||desc.value)sessionStorage['context:'+result.id]=desc.value
      sessionStorage.removeItem('draft')
      location.assign('/results/'+result.id)
    }catch(e){
      const interrupted=e instanceof TypeError && sessionStorage.job
      if(!interrupted)sessionStorage.removeItem('job')
      recovery(e.message)
      if(e.message!=='Cancelled')btn(progress,'Retry',()=>run(interrupted||null))
    }finally{
      busy=false
      controls.forEach(c=>c.disabled=false);url.disabled=url.hidden;username.disabled=discovery.hidden
    }
  }
  form.onsubmit=e=>{e.preventDefault();run()}
  mode(draft.mode==='text'?'text':'url')
  if(sessionStorage.job)run(sessionStorage.job)
}
function directory(trending){
  add(main,'h1',trending?'Trending on SkipComment':'Explore resources')
  add(main,'p',trending?'Based on recent activity here.':'Publisher links reviewed by SkipComment.')
  const bar=add(main,'div','','row filters')
  const query=field(bar,'Search tools, features or domains')
  let page=0,view='grid',timeout,epoch=0
  const reset=()=>{page=0;draw()}
  const group=select(bar,'Category',['All categories',...categories],reset)
  const initial=new URLSearchParams(location.search).get('category')
  if(categories.includes(initial))group.value=initial
  const prices=select(bar,'Pricing',['Any pricing','Free','Free option','Free and paid','Unknown'],reset)
  const platforms=select(bar,'Platform',['All platforms',...new Set(catalog.flatMap(r=>r.platforms))],reset)
  const sort=select(bar,'Sort by',['Alphabetical','Recently discovered','Most saved','Most visited','Trending'],reset)
  if(trending){
    sort.value='Trending';sort.hidden=true
    const range=select(bar,'Period',['Today','This week','This month'],async()=>{
      const seq=++epoch
      try{
        const response=await request('directory?days='+[1,7,30][range.selectedIndex])
        if(seq===epoch){catalog=response.resources;reset()}
      }catch(e){notify(e.message)}
    })
    range.selectedIndex=1
  }
  btn(bar,'List view',b=>{view=view==='grid'?'list':'grid';b.textContent=view==='grid'?'List view':'Grid view';b.setAttribute('aria-label',b.textContent);draw()})
  const output=add(main,'section')
  const label=add(output,'p');label.setAttribute('role','status')
  const body=add(output,'div')
  function draw(){
    body.replaceChildren()
    const q=query.value.toLowerCase().trim()
    let rows=catalog.filter(r=>[r.name,r.id,r.description,...r.tags].join(' ').toLowerCase().includes(q)&&(!group.selectedIndex||r.category===group.value)&&(!prices.selectedIndex||(r.pricing||'Unknown')===prices.value)&&(!platforms.selectedIndex||r.platforms.includes(platforms.value)))
    const key=[null,'discovered','saves','clicks','trend'][sort.selectedIndex]
    rows.sort((a,b)=>(key&&b[key]-a[key])||a.name.localeCompare(b.name))
    let fallback=false
    if(key==='trend'){
      const ranked=rows.filter(r=>r.trend>0)
      if(ranked.length)rows=ranked
      else fallback=true
    }
    label.textContent=fallback?'Not enough activity yet. Showing curated resources.':rows.length+' resources'
    if(!rows.length)label.textContent='No results. Try another search or filter.'
    clearTimeout(timeout)
    if(q.length>=3&&rows.length===1)timeout=setTimeout(()=>event(rows[0],'search'),1000)
    cards(body,rows.slice(page*12,page*12+12),view)
    if(rows.length>12){
      const controls=add(body,'div','','row section')
      btn(controls,'Previous',()=>{page--;draw()}).disabled=!page
      add(controls,'span',(page+1)+' / '+Math.ceil(rows.length/12))
      btn(controls,'Next',()=>{page++;draw()}).disabled=(page+1)*12>=rows.length
    }
  }
  query.oninput=reset;draw()
}
function pageHeading(kicker,title,description,glyph){
  const head=add(main,'div','','workspace-heading')
  const label=add(head,'div','','eyebrow')
  label.append(icon(glyph));add(label,'span',kicker)
  add(head,'h1',title);add(head,'p',description)
  return head
}
function internetDirectory(trending){
  const params=new URLSearchParams(location.search)
  main.className='workspace'
  pageHeading(trending?'SOURCE ACTIVITY':'RESOURCE DIRECTORY',trending?'Internet trends':'Explore resources',
    trending?'Browse recent rankings from individual sources. Positions reflect each source’s activity.':'Search the directory by name, feature, platform or source. Open a listing to review its details.',trending?'trend':'explore')
  const tabs=add(main,'div','','directory-tabs')
  tabs.setAttribute('aria-label','Browse directory')
  link(tabs,trending?'SkipComment activity':'Curated directory',trending?'/trending?scope=local':'/explore?scope=local','button')
  if(trending)for(const [slug,name] of Object.entries({'ai':'AI tools','development':'Development','games':'Games','apps':'Apps','websites':'Websites','open-source':'Open source','design':'Design','education':'Education'})){
    const a=link(tabs,name,'/trending/'+slug,'button chip')
    if(location.pathname==='/trending/'+slug)a.setAttribute('aria-current','page')
  }
  const panel=add(main,'div','','directory-panel')
  const searchRow=add(panel,'div','','directory-search')
  const searchLabel=add(searchRow,'label','','search-label')
  searchLabel.append(icon('explore'))
  const q=field(searchLabel,'Search resources',params.get('q')||'')
  q.maxLength=180
  let page=0,epoch=0,timer,view='grid'
  const reset=()=>{page=0;draw()}
  q.oninput=()=>{clearTimeout(timer);timer=setTimeout(reset,250)}
  const naturalLabel=add(searchRow,'label','','check')
  const natural=add(naturalLabel,'input');natural.type='checkbox'
  add(naturalLabel,'span','Natural-language search')
  const filters=add(panel,'div','','directory-filters')
  function filter(label,values){
    const box=add(filters,'label','','filter-field')
    add(box,'span',label)
    return select(box,label,values,reset)
  }
  const group=filter('Category',['All categories',...new Set([...categories,'Applications'])])
  const categoryMap={'ai':'AI Tools','development':'Developer Tools','games':'Games','apps':'Applications','websites':'Websites','open-source':'Open Source','design':'Design','education':'Education'}
  const initial=params.get('category')||categoryMap[location.pathname.split('/')[2]]
  if(initial&&[...group.options].some(x=>x.value===initial))group.value=initial
  const source=filter('Source',['All sources','curated','github','npm','pypi','huggingface','hackernews'])
  const pricing=filter('Pricing',['Any pricing','Free','Free option','Free and paid','Unknown'])
  const platform=filter('Platform',['All platforms',...new Set(catalog.flatMap(r=>r.platforms||[]))])
  const sort=filter('Sort by',['Relevance','Alphabetical','Recently discovered','Internet rank'])
  sort.selectedIndex=trending?3:0
  const range=filter('Period',['Today','This week','This month']);range.selectedIndex=1
  range.parentElement.hidden=!trending
  const tools=add(panel,'div','','directory-tools')
  const clear=btn(tools,'Clear filters',()=>{
    q.value='';natural.checked=false
    for(const el of [group,source,pricing,platform])el.selectedIndex=0
    sort.selectedIndex=trending?3:0;range.selectedIndex=1
    updateMode();reset()
  },'plain')
  const viewButton=btn(tools,'List view',b=>{
    view=view==='grid'?'list':'grid'
    b.querySelector('span').textContent=view==='grid'?'List view':'Grid view'
    b.setAttribute('aria-label',view==='grid'?'List view':'Grid view')
    draw()
  })
  function updateMode(){
    for(const el of [group,source,pricing,platform,sort,range])el.disabled=natural.checked
  }
  natural.onchange=()=>{updateMode();reset()}
  const output=add(main,'section','','directory-output')
  const status=add(output,'p','','directory-status');status.setAttribute('role','status')
  const body=add(output,'div'),sourceState=add(output,'details','','source-status')
  async function draw(){
    const seq=++epoch
    status.textContent='Loading resources…'
    body.setAttribute('aria-busy','true')
    const p=new URLSearchParams({q:q.value,sort:['relevance','name','new','trend'][sort.selectedIndex],days:[1,7,30][range.selectedIndex],limit:12,offset:page*12})
    for(const [key,el] of Object.entries({category:group,source,pricing,platform}))if(el.selectedIndex)p.set(key,el.value)
    try{
      const data=natural.checked
        ?await request('search?'+new URLSearchParams({q:q.value,limit:12,offset:page*12}))
        :await request('discovery?'+p)
      if(seq!==epoch)return
      body.replaceChildren();sourceState.replaceChildren()
      status.textContent=data.total?data.total+' resources':'No results. Try another search or filter.'
      if(trending&&data.resources.length&&!data.resources.some(r=>r.external_rank!=null))status.textContent='No recent source ranks in this selection. Showing unranked resources.'
      if(natural.checked)status.textContent+=' · Natural-language search'
      if(data.resources.length)cards(body,data.resources,view,(a,r)=>{
        const e=r.source_evidence||[]
        add(a,'small',e.length?e.map(x=>x.source+(x.position?' · position '+x.position:'')+(x.metric?' · '+x.value+' '+x.metric:'')+(x.stale?' · older observation':'')).join(' / '):r.origin==='curated'?'Curated · no external rank':'No source evidence available','card-evidence')
        const row=add(a,'div','','row card-actions')
        const visit=link(row,'Visit ↗',r.official_url,'button');visit.target='_blank';visit.rel='noopener noreferrer'
        btn(row,'Copy link',()=>copy(r.official_url))
      })
      else{
        const empty=add(body,'div','','empty-state')
        add(empty,'h2','No matching resources')
        add(empty,'p','Try a broader term or clear the current filters.')
        btn(empty,'Clear filters',()=>clear.click())
      }
      if(data.total>12){
        const controls=add(body,'div','','row pagination')
        btn(controls,'Previous',()=>{page--;draw()}).disabled=!page
        add(controls,'span',(page+1)+' / '+Math.ceil(data.total/12))
        btn(controls,'Next',()=>{page++;draw()}).disabled=(page+1)*12>=data.total
      }
      add(sourceState,'summary','Source refresh status')
      for(const x of data.sources||[])add(sourceState,'p',x.source+' · '+(x.last_success?'Last successful refresh '+new Date(x.last_success*1000).toLocaleString():'No completed live refresh')+(x.error?' · Last attempt failed':''))
    }catch(e){
      if(seq===epoch){status.textContent='Could not load resources.';body.replaceChildren();const err=add(body,'div','','empty-state');add(err,'p',e.message);btn(err,'Retry',draw)}
    }finally{if(seq===epoch)body.setAttribute('aria-busy','false')}
  }
  draw()
}
function report(r,id){
  const d=modal('Review this match')
  const choice=select(d,'Feedback',['Correct','Incorrect','Wrong website','Resource missing','Broken link','Suggest correction'])
  const suggestion=field(d,'Suggested resource name (optional)');suggestion.maxLength=240
  const error=add(d,'p')
  btn(d,'Send feedback',async()=>{
    try{
      await post('feedback',{resource_id:r.id,result_id:id,reason:choice.value.toLowerCase(),suggestion:suggestion.value})
      d.close();notify('Feedback saved for review.')
    }catch(e){error.textContent=e.message}
  },'primary')
}
async function copy(url){
  try{await navigator.clipboard.writeText(url);notify('Link copied')}
  catch{const f=field(modal('Copy link'),'Link',url);f.readOnly=true;f.select()}
}
function resource(r,result){
  const article=add(main,'article','',result?'result-resource':'resource-profile')
  if(!result){
    const label=add(article,'div','','eyebrow')
    label.append(icon('layers'));add(label,'span','RESOURCE PROFILE')
  }
  identity(article,r,true,result?'h2':'h1')
  add(article,'p',r.description)
  add(article,'small',[r.category,...r.platforms,r.pricing].filter(Boolean).join(' · '))
  if(result){
    add(article,'strong',r.confidence_label+' · '+r.confidence_score+'/100 evidence score')
    const why=add(article,'details');why.open=true
    add(why,'summary','Why this matched')
    const list=add(why,'ul')
    r.evidence.forEach(x=>add(list,'li',x))
    add(why,'small','Evidence scores are not probabilities.')
  }else if(r.tags?.length){
    const tags=add(article,'div','','profile-tags')
    add(tags,'strong','Features')
    for(const tag of r.tags)add(tags,'span',tag,'hero-badge')
  }
  const row=add(article,'div','','row')
  const visit=link(row,'Visit website ↗',r.official_url,'primary button')
  visit.target='_blank';visit.rel='noreferrer noopener';visit.onclick=()=>{event(r,'click');observe(r,'open')}
  btn(row,'Copy link',()=>copy(r.official_url));saveButton(row,r)
  btn(row,'Share',async()=>{
    const url=location.origin+'/resource/'+r.slug
    if(!navigator.share)return copy(url)
    try{await navigator.share({title:r.name,url})}catch(e){if(e.name!=='AbortError')await copy(url)}
  })
  if(result)btn(row,'Report or confirm',()=>report(r,result.id))
  if(r.repository)link(row,'GitHub repository',r.repository,'button')
  if(r.verification||r.reviewed)add(article,'small',[r.verification,r.reviewed?'Catalogue review '+r.reviewed:null].filter(Boolean).join(' · '))
}
function related(items){
  const rows=catalog.filter(x=>!items.some(y=>y.id===x.id)&&items.some(y=>y.category===x.category||y.tags.filter(t=>x.tags.includes(t)).length>=2))
  const free=rows.filter(r=>r.pricing==='Free')
  if(rows.length)cards(section('Similar tools'),rows.slice(0,4))
  if(free.length)cards(section('Free alternatives'),free.slice(0,2))
}
async function results(id){
  main.className='detail'
  const data=await request('results/'+id)
  link(main,'← New search','/','more').onclick=()=>sessionStorage.removeItem('draft')
  const heading=add(main,'div','','results-heading')
  const label=add(heading,'div','','eyebrow');label.append(icon('scan'));add(label,'span','DISCOVERY')
  add(heading,'h1','Analysis results')
  add(heading,'p',data.resources.length+' identified · '+data.alternatives.length+' possible matches')
  const origin=sessionStorage['source:'+id]||''
  const note=add(main,'div','','notice')
  const methods={user_description:'Caption analysis',user_uploaded_screenshot:'Screenshot analysis',user_uploaded_video:'Video analysis',authorized_instagram_caption:'Instagram caption analysis',approved_direct_video:'Video analysis'}
  add(note,'strong',methods[data.analysis_method]||data.analysis_method.replaceAll('_',' '))
  if(origin&&['upload','text','instagram'].includes(data.source_platform))add(note,'small','Original link kept for reference only · '+origin)
  for(const message of [data.message,...data.notes].filter(Boolean))add(note,'p',message)
  btn(note,'Add screenshot or caption',()=>{
    sessionStorage.draft=JSON.stringify({prior:id,url:origin,text:sessionStorage['context:'+id]||'',mode:'text'})
    location.assign('/')
  })
  const all=data.resources
  if(all.length)add(main,'h2',all.length===1?'Identified resource':'Identified resources')
  for(const r of all){
    resource(r,data);state.history=[r.id,...state.history.filter(k=>k!==r.id)].slice(0,24)
    event(r,'discover',id);observe(r,'analysis')
  }
  if(all.length)persist()
  if(data.alternatives.length){
    add(main,'h2','Possible matches','section')
    for(const r of data.alternatives)resource(r,data)
  }
  related(all)
}
function collection(old){
  const d=modal(old?'Rename collection':'New collection')
  const name=field(d,'Collection name',old||'');name.maxLength=40
  const message=add(d,'p')
  btn(d,'Save',()=>{
    const key=name.value.trim()
    if(!key||state.collections.includes(key)||state.collections.length>=40&&!old)return message.textContent='Use a new name. Up to 40 collections.'
    if(old){
      state.collections[state.collections.indexOf(old)]=key
      for(const id in state.saved)if(state.saved[id]===old)state.saved[id]=key
    }else state.collections.push(key)
    persist();d.close();saved()
  },'primary')
}
async function saved(){
  const missing=Object.keys(state.saved).filter(id=>!catalog.some(r=>r.id===id)&&id.startsWith('ext-'))
  const loaded=await Promise.all(missing.map(id=>request('discovered/'+id).catch(()=>null)))
  catalog.push(...loaded.filter(Boolean))
  const unavailable=missing.filter((id,i)=>!loaded[i])
  main.replaceChildren()
  main.className='workspace'
  const head=pageHeading('YOUR LIBRARY','Saved resources',signed?'Your library is synced with your account.':'Your saves and collections are stored in this browser.','bookmark')
  btn(head,'New collection',()=>collection(),'primary')
  const searchBox=add(main,'div','','library-search')
  const search=field(searchBox,'Search your saved resources')
  const groups=add(main,'div','','library-groups')
  const redraw=()=>{
    groups.replaceChildren()
    const term=search.value.toLowerCase().trim()
    if(!Object.keys(state.saved).length&&!state.collections.length){
      const empty=add(groups,'div','','empty-state')
      add(empty,'h2','Your library is empty')
      add(empty,'p','Save resources from Explore to keep them here.')
      link(empty,'Explore resources','/explore','primary button')
      return
    }
    renderGroups(term)
  }
  search.oninput=redraw
  function renderGroups(term){
  for(const group of ['',...state.collections]){
    const items=catalog.filter(r=>state.saved[r.id]===group)
    if(!items.length&&!group&&Object.keys(state.saved).length)continue
    const matching=items.filter(r=>(r.name+' '+r.description+' '+r.category).toLowerCase().includes(term))
    if(term&&!matching.length)continue
    const s=add(groups,'section','','library-group')
    const top=add(s,'div','','split')
    add(top,'h2',group||'Unfiled')
    add(top,'small',matching.length+' resources')
    if(group){
      const bar=add(s,'div','','row')
      btn(bar,'Add resources',()=>{
        const d=modal('Add to '+group)
        const query=field(d,'Search resources')
        const results=add(d,'div')
        const draw=async()=>{
          const data=await request('discovery?'+new URLSearchParams({q:query.value,limit:12}))
          results.replaceChildren()
          for(const r of data.resources)btn(results,r.name,()=>{
            state.saved[r.id]=group;persist();d.close();saved()
          },'button')
        }
        btn(d,'Search',draw);draw().catch(e=>notify(e.message))
      })
      if(signed&&items.length)btn(bar,'Share collection',()=>{
        const d=modal('Share collection publicly')
        add(d,'p','Anyone with the link can view this collection name and its current resource list.')
        const label=add(d,'label','','check'),consent=add(label,'input');consent.type='checkbox'
        add(label,'span','I agree to publish this collection snapshot')
        const out=add(d,'p')
        btn(d,'Create public link',async()=>{
          if(!consent.checked)return out.textContent='Confirm before sharing.'
          const data=await post('collections',{title:group,resources:items.map(r=>r.id),consent:true})
          out.textContent=location.origin+'/shared/'+data.token
          await copy(out.textContent)
        },'primary')
      })
      btn(bar,'Rename',()=>collection(group))
      btn(bar,'Delete collection',()=>{
        if(!confirm('Delete this collection? Its resources will stay saved.'))return
        state.collections=state.collections.filter(x=>x!==group)
        for(const k in state.saved)if(state.saved[k]===group)state.saved[k]=''
        persist();saved()
      })
    }
    if(!items.length)link(s,'Find resources to save →','/explore','more')
    const list=add(s,'div')
    function drawItems(term=''){
      list.replaceChildren()
      cards(list,matching,'grid',(a,r)=>{
      if(group)btn(a,'Remove from collection',()=>{state.saved[r.id]='';persist();saved()})
      const move=select(a,'Move '+r.name,['Unfiled',...state.collections],()=>{
        state.saved[r.id]=move.selectedIndex?move.value:''
        persist();saved()
      })
      move.selectedIndex=state.collections.indexOf(group)+1
      })
    }
    drawItems()
  }
  if(unavailable.length&&!term){
    const s=add(groups,'section','','library-group')
    add(s,'h2','Unavailable saved resources')
    add(s,'p','These listings could not be loaded. Your saves are still stored.')
    btn(s,'Retry loading',saved)
    for(const id of unavailable)btn(s,'Remove '+id,()=>{
      delete state.saved[id];persist();saved()
    })
  }
  const recent=state.history.map(k=>catalog.find(r=>r.id===k)).filter(Boolean)
  if(recent.length&&!term){
    const s=add(groups,'section','','library-group')
    add(s,'h2','Recent discoveries');cards(s,recent)
  }
  if(term&&!groups.children.length)add(groups,'p','No saved resources match your search.').setAttribute('role','status')
  }
  redraw()
}
async function init(){
  main=$('#main');main.replaceChildren()
  const path=location.pathname
  const theme=mode=>{
    localStorage.theme=mode;document.documentElement.dataset.theme=mode
    $('#theme').replaceChildren(icon(mode))
  }
  theme(localStorage.theme||(matchMedia('(prefers-color-scheme:dark)').matches?'dark':'light'))
  $('#theme').onclick=()=>theme(localStorage.theme==='dark'?'light':'dark')
  document.querySelectorAll('nav a').forEach((a,i)=>{
    a.prepend(icon(['explore','trend','explore','bookmark'][i]))
    if(path===a.pathname||(a.pathname==='/trending'&&path.startsWith('/trending/')))a.setAttribute('aria-current','page')
  })
  $('#privacy').onclick=()=>{
    const d=modal('Privacy & history')
    add(d,'p','Only upload media you have permission to process. Temporary files are deleted after processing. Results expire after one hour by default. Recent discoveries store resource IDs only.')
    btn(d,'Clear history and analysis data',async()=>{
      await post('clear',{});sessionStorage.clear();state.history=[];persist();await sync;location.assign('/')
    })
    btn(d,'Delete library and activity',async()=>{
      if(!confirm('Remove all saved items, collections, results and history?'))return
      await post('clear',{});if(signed)await post('account/delete',{})
      localStorage.clear();sessionStorage.clear();location.assign('/')
    })
  }
  if(path==='/share'){
    const params=new URLSearchParams(location.search)
    const url=params.get('url')||params.get('text')?.match(/https:\/\/[^\s]+/)?.[0]
    if(url)sessionStorage.draft=JSON.stringify({url})
    history.replaceState(null,'','/')
  }
  const directoryData=await request('directory')
  catalog=directoryData.resources;categories=directoryData.categories
  if(typeof account==='function')await account()
  else $('#login').onclick=()=>notify('Guest mode. Your saves stay in this browser.')
  if(path==='/for-you')await forYou()
  else if(path==='/settings'||path==='/interests')await settings(path==='/interests')
  else if(path.startsWith('/shared/'))await sharedCollection(path.slice(8))
  else if(path==='/collections')await collectionsPage()
  else if(path==='/explore'||path==='/trending'||path.startsWith('/trending/')){
    if(new URLSearchParams(location.search).get('scope')==='local')directory(path==='/trending')
    else internetDirectory(path.startsWith('/trending'))
  }
  else if(path.startsWith('/results/'))await results(path.slice(9))
  else if(path==='/saved')saved()
  else if(path.startsWith('/resource/')){
    main.className='detail'
    const r=catalog.find(x=>x.slug===path.slice(10))||await request('discovered/'+path.slice(10))
    link(main,'← Back to Explore','/explore','more')
    resource(r)
    observe(r,'view')
    if(r.id.startsWith('ext-')){
      const alternatives=await request('discovery?'+new URLSearchParams({category:r.category,q:r.tags.slice(0,3).join(' '),limit:8,sort:'relevance'}))
      const matches=alternatives.resources.filter(x=>x.id!==r.id).slice(0,4)
      if(matches.length)cards(section('Related listings'),matches)
    }else related([r])
  }else home()
  if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>{})
}
if(browser)init().catch(e=>{add(main,'p',e.message);link(main,'Return home','/','button')})
async function account(){
  const login=$('#login')
  let status
  try{
    if(location.pathname==='/auth/callback'){
      const code=new URLSearchParams(location.search).get('code')
      history.replaceState(null,'','/')
      await post('account/callback',{code})
      location.replace('/saved');return
    }
    status=await request('account/status')
  }catch(e){
    login.onclick=()=>notify(e.message)
    notify('Account unavailable. Guest mode is active.');return
  }
  if(status.authenticated){
    signed=true
    try{personal=(await request('preferences')).preferences}catch{}
    state=status.library||{saved:{},history:[],collections:[]}
    login.textContent='Account'
    if(personal&&!personal.onboarded&&location.pathname!=='/interests'){
      login.title='Account settings'
    }
  }
  login.onclick=()=>{
    const d=modal(signed?'Account':'Sign in')
    if(!status.enabled){
      add(d,'p','Account sync is not configured on this installation. You can still analyse, save and organise resources locally.')
      return
    }
    if(signed){
      link(d,'Settings','/settings','button')
      link(d,'Manage interests','/interests','button')
      const guest=read(localStorage,'library',null)
      if(guest&&Object.keys(guest.saved).length)btn(d,'Import browser saves',async()=>{
        const merged={...guest.saved,...state.saved}
        const groups=[...new Set([...state.collections,...guest.collections])]
        if(groups.length>40)return add(d,'p','Reduce the number of collections before importing.')
        await post('account/sync',{library:{...state,saved:merged,collections:groups}})
        localStorage.removeItem('library');location.reload()
      })
      btn(d,'Sign out',async()=>{await sync;await post('account/logout',{});sessionStorage.clear();localStorage.removeItem('visitor');location.assign('/')})
      return
    }
    const message=add(d,'p')
    const action=(label,fn)=>btn(d,label,async b=>{
      b.disabled=true
      try{await fn()}catch(e){message.textContent=e.message}finally{b.disabled=false}
    })
    action('Continue with Google',async()=>location.assign((await post('account/google',{})).url))
    const email=field(d,'Email address');email.type='email';email.autocomplete='email'
    action('Email me a code',async()=>{
      await post('account/email',{email:email.value})
      message.textContent='Enter the code sent to your inbox.'
      const code=field(d,'One-time code');code.inputMode='numeric';code.autocomplete='one-time-code'
      action('Verify code',async()=>{await post('account/verify',{code:code.value});location.assign('/saved')})
    })
  }
}

async function requirePersonal(){
  if(signed)return true
  add(main,'p','Sign in to manage your interests and recommendations.')
  btn(main,'Sign in',()=>$('#login').click(),'primary')
  link(main,'Explore resources','/explore','button')
  return false
}
async function forYou(){
  add(main,'h1','For You')
  if(!await requirePersonal())return
  link(main,'Manage interests','/interests','button')
  link(main,'Settings','/settings','button')
  const bar=add(main,'div','','row filters')
  const group=select(bar,'Category',['All categories',...categories],()=>draw())
  const platform=select(bar,'Platform',['All platforms','Web','Android','iOS','Windows','Linux','macOS'],()=>draw())
  const price=select(bar,'Pricing',['Any pricing','Free','Free option','Free and paid','Unknown'],()=>draw())
  const body=add(main,'section'),status=add(body,'p');status.setAttribute('role','status')
  const list=add(body,'div')
  let page=0,seq=0
  async function draw(next=0){
    page=typeof next==='number'?next:0
    const id=++seq,q=new URLSearchParams({limit:12,offset:page*12})
    for(const [k,v] of Object.entries({category:group,platform,pricing:price}))if(v.selectedIndex)q.set(k,v.value)
    status.textContent='Loading recommendations…'
    try{
      const data=await request('recommendations?'+q)
      if(id!==seq)return
      list.replaceChildren()
      status.textContent=!data.enabled?'Personalization is disabled. Enable it in Settings.':data.total?data.total+' recommendations':'No recommendations yet. Change filters or interests.'
      cards(list,data.resources,'grid',(a,r)=>{
        const why=add(a,'details');add(why,'summary','Why recommended');add(why,'p',r.reasons.join(' · '))
        const row=add(a,'div','','row')
        const visit=link(row,'Visit ↗',r.official_url,'button');visit.target='_blank';visit.rel='noopener noreferrer';visit.onclick=()=>observe(r,'open')
        const menu=select(row,'Recommendation feedback',['Feedback','Useful','Not interested','Hide resource','More like this','Fewer like this'],async()=>{
          if(!menu.selectedIndex)return
          try{
            await post('recommendations/feedback',{resource_id:r.id,choice:['','useful','irrelevant','hide','more','fewer'][menu.selectedIndex]})
            notify('Feedback saved');draw(page)
          }catch(e){notify(e.message)}
        })
      })
      if(data.total>12){
        const nav=add(list,'div','','row')
        btn(nav,'Previous',()=>draw(page-1)).disabled=!page
        btn(nav,'Next',()=>draw(page+1)).disabled=(page+1)*12>=data.total
      }
    }catch(e){if(id===seq){status.textContent=e.message;btn(list,'Retry',()=>draw())}}
  }
  btn(main,'Review feedback',async()=>{
    const d=modal('Review feedback')
    const data=await request('recommendations/feedback')
    if(!data.feedback.length)add(d,'p','No feedback yet.')
    for(const f of data.feedback){
      const row=add(d,'div','','row')
      add(row,'span',f.resource+' · '+f.choice)
      btn(row,'Undo',async()=>{await post('recommendations/feedback',{resource_id:f.resource,choice:'undo'});row.remove();draw()})
    }
  })
  await draw()
}
async function settings(interestsOnly){
  add(main,'h1',interestsOnly?'Your interests':'Settings')
  if(!await requirePersonal())return
  const data=await request('preferences'),p=data.preferences
  const form=add(main,'form','','settings')
  function checks(title,options,selected){
    const group=add(form,'fieldset');add(group,'legend',title)
    return options.map(value=>{
      const label=add(group,'label','','check'),input=add(label,'input');input.type='checkbox';input.checked=selected.includes(value)
      add(label,'span',value);return {value,input}
    })
  }
  const interests=checks('Interests',data.interests,p.interests)
  const prefs=checks('Preferences',data.options,p.preferences)
  const followed=checks('Follow categories',categories,p.followed)
  const dismissed=checks('Dismiss categories',categories,p.dismissed)
  const privacy=add(form,'fieldset');add(privacy,'legend','Privacy')
  function flag(label,value){
    const l=add(privacy,'label','','check'),i=add(l,'input');i.type='checkbox';i.checked=value;add(l,'span',label);return i
  }
  const enabled=flag('Enable personalization',p.enabled)
  const consent=flag('Allow first-party interaction history',p.consent)
  const message=add(form,'p');message.setAttribute('role','status')
  const submit=add(form,'button','Save preferences','primary');submit.type='submit'
  const selected=arr=>arr.filter(x=>x.input.checked).map(x=>x.value)
  form.onsubmit=async e=>{
    e.preventDefault()
    try{
      personal=(await post('preferences',{interests:selected(interests),preferences:selected(prefs),followed:selected(followed),dismissed:selected(dismissed),enabled:enabled.checked,consent:consent.checked,onboarded:true})).preferences
      message.textContent='Preferences saved.'
      if(interestsOnly)link(message,'Open For You','/for-you','button')
    }catch(err){message.textContent=err.message}
  }
  if(interestsOnly)btn(main,'Skip onboarding',async()=>{await post('preferences',{onboarded:true});location.assign('/')})
  btn(main,'Clear interaction history and feedback',async()=>{await post('personalization/clear',{});notify('History cleared')})
  btn(main,'Delete saved preferences',async()=>{
    if(!confirm('Delete preferences, feedback and shared collections?'))return
    await post('personalization/clear',{all:true});location.reload()
  })
  link(main,'Collections','/collections','button')
  btn(main,'Sign out',()=>$('#login').click())
}
async function collectionsPage(){
  add(main,'h1','Collections')
  link(main,'Manage saved resources','/saved','button')
  if(!await requirePersonal())return
  const data=await request('collections')
  for(const share of data.shares){
    const row=add(main,'div','','row')
    link(row,share.title,'/shared/'+share.token,'button')
    btn(row,'Revoke public link',async()=>{await post('collections',{action:'revoke',token:share.token});row.remove()})
  }
}
async function sharedCollection(token){
  const data=await request('shared/'+token)
  add(main,'h1',data.title);cards(main,data.resources)
}
