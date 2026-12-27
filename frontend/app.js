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
export async function analyse(mode,value,context,update,started=()=>{},prior=null) {
  const body=['video','image'].includes(mode)
    ?{method:'POST',headers:{'Content-Type':value.type,'X-Context':encodeURIComponent(context)},body:value}
    :json({[mode]:value})
  if(prior&&mode!=='url')body.headers['X-Prior']=prior
  const start=await request('analyze/'+mode,body)
  if(!start.job_id)return start
  started(start.job_id)
  return {...await poll(start.job_id,update),cached:start.cached}
}
const paths={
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
let signed=false,main,catalog=[],categories=[],sync=Promise.resolve()
function persist(){
  if(!signed)localStorage.library=JSON.stringify(state)
  else {
    const copy=structuredClone(state)
    sync=sync.then(()=>post('account/sync',{library:copy})).catch(()=>notify('Sync failed. Keep this page open and retry.'))
  }
}
function event(r,action,result_id){
  if(r.id.startsWith('ext-'))return
  post('event',{resource_id:r.id,action,result_id}).catch(()=>{})
}
function toggle(r,b){
  if(r.id in state.saved)delete state.saved[r.id]
  else {state.saved[r.id]='';event(r,'save')}
  persist()
  if(location.pathname==='/saved')return saved()
  b.setAttribute('aria-pressed',r.id in state.saved)
  notify(r.id in state.saved?'Saved':'Removed from saved')
}
function saveButton(parent,r,compact=false){
  const b=btn(parent,'Save '+(compact?r.name:''),el=>toggle(r,el),compact?'icon':'','bookmark')
  b.setAttribute('aria-pressed',r.id in state.saved)
}
function section(title,to){
  const s=add(main,'section'),top=add(s,'div','','split')
  add(top,'h2',title)
  if(to)link(top,'View all →',to,'more')
  return s
}
function identity(parent,r,detail=false){
  const box=add(parent,'div','','identity')
  add(box,'span',r.name.slice(0,2),'badge').setAttribute('aria-hidden',true)
  const copy=add(box,'div')
  if(detail)add(copy,'h1',r.name)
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
  const hero=add(main,'section','','hero'),title=add(hero,'h1','Skip the comment.')
  add(title,'br');add(title,'em','Get the link.')
  add(hero,'p','Find the websites, apps and tools you see in videos.')
  composer(hero)
  const recent=state.history.map(id=>catalog.find(r=>r.id===id)).filter(Boolean)
  if(recent.length)cards(section('Recently discovered','/saved'),recent.slice(0,3))
  const hot=catalog.filter(r=>r.trend).sort((a,b)=>b.trend-a.trend)
  cards(section(hot.length?'Trending on SkipComent':'Curated picks',hot.length?'/trending?scope=local':'/explore'),hot.length?hot.slice(0,3):picks().slice(0,3))
  const row=add(section('Browse categories'), 'div','','row')
  for(const k of ['AI Tools','Developer Tools','Design','Games','Student Resources','Open Source'])
    link(row,k,'/explore?category='+encodeURIComponent(k),'button chip')
}
function instagramKind(value){
  const match=/^https:\/\/(?:(?:www|m)\.)?instagram\.com\/(p|reels?)\/[a-zA-Z0-9_-]{5,32}\/?(?:[?#][^\s]*)?$/.exec(value.trim())
  return match ? (match[1]==='p'?'post':'Reel') : null
}
function composer(container){
  const form=add(container,'form','','composer'),entry=add(form,'div','','entry')
  const glyph=icon('link');entry.append(glyph)
  const draft=read(sessionStorage,'draft',{})
  let prior=draft.prior||null
  const url=field(entry,'Paste an Instagram post, Reel or video link…',draft.url||'')
  url.type='url';url.autocomplete='off';url.inputMode='url'
  const desc=add(entry,'textarea');desc.rows=3;desc.maxLength=3000;desc.value=draft.text||''
  desc.setAttribute('aria-label','Caption or description')
  const paste=btn(entry,'Paste link',async()=>{try{url.value=(await navigator.clipboard.readText()).trim();url.oninput()}catch{url.focus();notify('Paste your link into the field.')}},'icon','paste')
  const clear=btn(entry,'Clear input',()=>{url.value='';desc.value='';file=null;prior=null;sessionStorage.removeItem('draft');mode('url');url.focus()},'icon','close')
  const fileInput=add(form,'input');fileInput.type='file';fileInput.hidden=true
  const note=add(form,'small')
  const tools=add(form,'div','','split'),options=add(tools,'div','','row')
  let file=null,current='url',busy=false
  function upload(k){fileInput.accept=k==='video'?'video/webm,video/mp4,video/quicktime':'image/png,image/jpeg,image/webp';fileInput.click()}
  const buttons={}
  for(const [key,label] of [['image','Screenshot'],['video','Video'],['text','Describe'],['url','Link']]){
    buttons[key]=btn(options,label,()=>['image','video'].includes(key)?upload(key):mode(key),'plain',key==='url'?'link':key)
  }
  const submit=add(tools,'button','','primary');submit.type='submit';add(submit,'span','Analyse');submit.append(icon('arrow'))
  const provider=add(container,'div','','provider')
  const progress=add(container,'div');progress.id='progress';progress.setAttribute('role','status')
  function detect(){
    provider.replaceChildren()
    let host=''
    try{host=new URL(url.value).hostname.replace(/^(www|m)\./,'')}catch{}
    const instagram=instagramKind(url.value)
    if(current==='url')submit.querySelector('span').textContent=instagram?'Add details':'Analyse'
    if(host)provider.append(host==='instagram.com'?(instagram?'Instagram '+instagram:'Instagram'):host==='youtube.com'||host==='youtu.be'?'YouTube':host)
    else provider.append(icon('instagram'),'Instagram',icon('youtube'),'YouTube','·','Authorised uploads')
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
    desc.placeholder=file?'Optional caption or context':'Paste a caption or describe what you saw…'
    paste.hidden=url.hidden
    glyph.replaceChildren(icon(k==='url'?'link':k).firstChild)
    for(const [key,b] of Object.entries(buttons))b.hidden=key===k
    note.textContent=file?file.name+' · Only upload material you can process.':prior?'Keeping your earlier evidence. Clear the input to start over.':url.hidden&&url.value?'Adding context to your link.':''
    const kind=instagramKind(url.value)
    if(kind&&k==='text'){
      note.textContent='SkipComent cannot read this Instagram '+kind+' from the link alone. Paste the caption above or attach a screenshot or video you can share.'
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
  function recovery(msg){
    progress.replaceChildren()
    add(progress,'p',msg)
    const row=add(progress,'div','','row')
    btn(row,'Screenshot',()=>upload('image'),'button','image')
    btn(row,'Video',()=>upload('video'),'button','video')
    btn(row,'Caption or description',()=>mode('text'),'button','text')
  }
  async function run(id){
    if(busy)return
    if(!id&&current==='url'&&instagramKind(url.value)){
      mode('text')
      return
    }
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
      const result=id?await poll(id,update):await analyse(current,file||(current==='url'?url.value.trim():desc.value.trim()),desc.value,update,started,prior)
      sessionStorage.removeItem('job')
      if(result.status==='needs_input')return recovery(result.message||'Please add a caption, screenshot or video.')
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
      controls.forEach(c=>c.disabled=false);url.disabled=url.hidden
    }
  }
  form.onsubmit=e=>{e.preventDefault();run()}
  mode(draft.mode==='text'?'text':'url')
  if(sessionStorage.job)run(sessionStorage.job)
}
function directory(trending){
  add(main,'h1',trending?'Trending on SkipComent':'Explore resources')
  add(main,'p',trending?'Based on recent activity here.':'Publisher links reviewed by SkipComent.')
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
function internetDirectory(trending){
  const params=new URLSearchParams(location.search)
  add(main,'h1',trending?'Internet trends':'Explore resources')
  add(main,'p',trending?'Recent positions from publisher and registry sources. Rankings are not global popularity measurements.':'Browse curated resources and verified registry listings.')
  const links=add(main,'div','','row')
  link(links,trending?'Trending on SkipComent':'Curated directory',trending?'/trending?scope=local':'/explore?scope=local','button')
  if(trending)for(const [slug,name] of Object.entries({'ai':'AI tools','development':'Development','games':'Games','apps':'Apps','websites':'Websites','open-source':'Open source','design':'Design','education':'Education'}))link(links,name,'/trending/'+slug,'button chip')
  const bar=add(main,'div','','row filters')
  let page=0,epoch=0,timer,view='grid'
  const reset=()=>{page=0;draw()}
  const q=field(bar,'Search tools, features or domains',params.get('q')||'')
  q.oninput=()=>{clearTimeout(timer);timer=setTimeout(reset,250)}
  const group=select(bar,'Category',['All categories',...new Set([...categories,'Applications'])],reset)
  const categoryMap={'ai':'AI Tools','development':'Developer Tools','games':'Games','apps':'Applications','websites':'Websites','open-source':'Open Source','design':'Design','education':'Education'}
  const initial=params.get('category')||categoryMap[location.pathname.split('/')[2]]
  if(initial&&[...group.options].some(x=>x.value===initial))group.value=initial
  const source=select(bar,'Source',['All sources','curated','github','npm','pypi','huggingface','hackernews'],reset)
  const pricing=select(bar,'Pricing',['Any pricing','Free','Free option','Free and paid','Unknown'],reset)
  const platform=select(bar,'Platform',['All platforms',...new Set(catalog.flatMap(r=>r.platforms))],reset)
  const sort=select(bar,'Sort by',['Relevance','Alphabetical','Recently discovered','Internet rank'],reset)
  sort.selectedIndex=trending?3:0
  const range=select(bar,'Period',['Today','This week','This month'],reset);range.selectedIndex=1
  range.hidden=!trending
  btn(bar,'List view',b=>{view=view==='grid'?'list':'grid';b.textContent=view==='grid'?'List view':'Grid view';draw()})
  const output=add(main,'section')
  const status=add(output,'p');status.setAttribute('role','status')
  const body=add(output,'div'),sourceState=add(output,'details')
  async function draw(){
    const seq=++epoch
    status.textContent='Loading resources…'
    const p=new URLSearchParams({q:q.value,sort:['relevance','name','new','trend'][sort.selectedIndex],days:[1,7,30][range.selectedIndex],limit:12,offset:page*12})
    for(const [key,el] of Object.entries({category:group,source,pricing,platform}))if(el.selectedIndex)p.set(key,el.value)
    try{
      const data=await request('discovery?'+p)
      if(seq!==epoch)return
      body.replaceChildren();sourceState.replaceChildren()
      status.textContent=data.total?data.total+' resources':'No results. Try another search or filter.'
      if(trending&&!data.resources.some(r=>r.external_rank!==null))status.textContent='Not enough activity yet. No observed source ranks in this selection; showing unranked resources.'
      cards(body,data.resources,view,(a,r)=>{
        const e=r.source_evidence||[]
        add(a,'small',e.length?e.map(x=>x.source+(x.position?' · position '+x.position:'')+(x.metric?' · '+x.value+' '+x.metric:'')+(x.stale?' · older observation':'')).join(' / '):'Curated · no external rank')
        const row=add(a,'div','','row')
        const visit=link(row,'Visit ↗',r.official_url,'button');visit.target='_blank';visit.rel='noopener noreferrer'
        btn(row,'Copy link',()=>copy(r.official_url))
      })
      if(data.total>12){
        const controls=add(body,'div','','row section')
        btn(controls,'Previous',()=>{page--;draw()}).disabled=!page
        add(controls,'span',(page+1)+' / '+Math.ceil(data.total/12))
        btn(controls,'Next',()=>{page++;draw()}).disabled=(page+1)*12>=data.total
      }
      add(sourceState,'summary','Source refresh status')
      for(const x of data.sources)add(sourceState,'p',x.source+' · '+(x.last_success?'Last successful refresh '+new Date(x.last_success*1000).toLocaleString():'No completed live refresh')+(x.error?' · Last attempt failed':''))
    }catch(e){if(seq===epoch){status.textContent=e.message;body.replaceChildren();btn(body,'Retry',draw)}}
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
  const article=add(main,'article')
  identity(article,r,true)
  add(article,'p',r.description)
  add(article,'small',[r.category,...r.platforms,r.pricing].filter(Boolean).join(' · '))
  if(result){
    add(article,'strong',r.confidence_label+' · '+r.confidence_score+'/100 evidence score')
    const why=add(article,'details');why.open=true
    add(why,'summary','Why this matched')
    const list=add(why,'ul')
    r.evidence.forEach(x=>add(list,'li',x))
    add(why,'small','Evidence scores are not probabilities.')
  }else add(article,'p','Features · '+r.tags.join(' · '))
  const row=add(article,'div','','row')
  const visit=link(row,'Visit website ↗',r.official_url,'primary button')
  visit.target='_blank';visit.rel='noreferrer noopener';visit.onclick=()=>event(r,'click')
  btn(row,'Copy link',()=>copy(r.official_url));saveButton(row,r)
  btn(row,'Share',async()=>{
    const url=location.origin+'/resource/'+r.slug
    if(!navigator.share)return copy(url)
    try{await navigator.share({title:r.name,url})}catch(e){if(e.name!=='AbortError')await copy(url)}
  })
  if(result)btn(row,'Report or confirm',()=>report(r,result.id))
  if(r.repository)link(row,'GitHub repository',r.repository,'button')
  add(article,'small',r.verification+' · Catalogue review '+r.reviewed)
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
  const origin=sessionStorage['source:'+id]||''
  const note=add(main,'div','','notice')
  add(note,'strong',data.analysis_method.replaceAll('_',' '))
  if(origin&&data.source_platform==='upload'||origin&&data.source_platform==='text')add(note,'small','Original link kept for reference only · '+origin)
  for(const message of [data.message,...data.notes].filter(Boolean))add(note,'p',message)
  btn(note,'Add information',()=>{
    sessionStorage.draft=JSON.stringify({prior:id,url:origin,text:sessionStorage['context:'+id]||'',mode:'text'})
    location.assign('/')
  })
  const all=data.resources
  if(all.length)add(main,'h2',all.length===1?'Identified resource':'Identified resources')
  for(const r of all){
    resource(r,data);state.history=[r.id,...state.history.filter(k=>k!==r.id)].slice(0,24)
    event(r,'discover',id)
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
  main.replaceChildren()
  const row=add(main,'div','','split')
  add(row,'h1','Saved resources')
  btn(row,'New collection',()=>collection())
  add(main,'p',signed?'Synced with your account':'Stored on this browser')
  for(const group of ['',...state.collections]){
    const items=catalog.filter(r=>state.saved[r.id]===group)
    if(!items.length&&!group&&Object.keys(state.saved).length)continue
    const s=section(group||'Saved')
    if(group){
      const bar=add(s,'div','','row')
      btn(bar,'Rename',()=>collection(group))
      btn(bar,'Delete collection',()=>{
        if(!confirm('Delete this collection? Its resources will stay saved.'))return
        state.collections=state.collections.filter(x=>x!==group)
        for(const k in state.saved)if(state.saved[k]===group)state.saved[k]=''
        persist();saved()
      })
    }
    if(!items.length)link(s,'Find resources to save →','/explore','more')
    cards(s,items,'grid',(a,r)=>{
      const move=select(a,'Move '+r.name,['Unfiled',...state.collections],()=>{
        state.saved[r.id]=move.selectedIndex?move.value:''
        persist();saved()
      })
      move.selectedIndex=state.collections.indexOf(group)+1
    })
  }
  const recent=state.history.map(k=>catalog.find(r=>r.id===k)).filter(Boolean)
  if(recent.length)cards(section('Recent discoveries'),recent)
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
    a.prepend(icon(['explore','trend','bookmark'][i]))
    if(path===a.pathname)a.setAttribute('aria-current','page')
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
  if(path==='/explore'||path==='/trending'||path.startsWith('/trending/')){
    if(new URLSearchParams(location.search).get('scope')==='local')directory(path==='/trending')
    else internetDirectory(path.startsWith('/trending'))
  }
  else if(path.startsWith('/results/'))await results(path.slice(9))
  else if(path==='/saved')saved()
  else if(path.startsWith('/resource/')){
    main.className='detail'
    const r=catalog.find(x=>x.slug===path.slice(10))||await request('discovered/'+path.slice(10));resource(r)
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
    state=status.library||{saved:{},history:[],collections:[]}
    login.textContent='Account'
  }
  login.onclick=()=>{
    const d=modal(signed?'Account':'Sign in')
    if(!status.enabled){
      add(d,'p','Account sync is not configured on this installation. You can still analyse, save and organise resources locally.')
      return
    }
    if(signed){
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
