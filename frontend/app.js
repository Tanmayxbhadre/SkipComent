async function request(path, options) {
  const response = await fetch('/api/' + path, options)
  const data = await response.json()
  if (!response.ok) throw Error(data.message || 'Unable to read this result.')
  return data
}
const json = body => ({method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)})

export async function analyse(mode, value, context, update) {
  const body = ['video','image'].includes(mode)
    ? {method:'POST', headers:{'Content-Type':value.type,'X-Context':encodeURIComponent(context)},body:value}
    : json({[mode]:value})
  const start = await request('analyze/'+mode,body)
  if (!start.job_id) return start
  for (let i=0;i<1800;i++) {
    const job = await request('jobs/'+start.job_id)
    if (job.status==='failed') throw Error(job.stage)
    if (job.status==='completed') return {...await request('results/'+job.result_id),cached:start.cached}
    update(job.stage)
    await new Promise(resolve=>setTimeout(resolve,400))
  }
  throw Error('Processing timed out.')
}

function mount() {
  const $ = selector=>document.querySelector(selector)
  const icons = {
    url:'M10 13a5 5 0 0 0 7 0l4-4a5 5 0 0 0-7-7l-2 2M14 11a5 5 0 0 0-7 0l-4 4a5 5 0 0 0 7 7l2-2',
    image:'M3 3h18v18H3z M3 17l5-5 4 4 4-5 5 6M8 7v1',
    video:'M3 5h13v14H3z M16 10l6-4v12l-6-4',
    text:'M4 7V4h16v3M12 4v16M8 20h8',
    light:'M20 15A9 9 0 0 1 9 3a9 9 0 1 0 11 12Z',
    dark:'M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0'
  }
  function icon(key) {
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg')
    for(const [k,v] of Object.entries({width:18,height:18,viewBox:'0 0 24 24',stroke:'currentColor','stroke-width':1.9,'stroke-linecap':'round','stroke-linejoin':'round',fill:'none','aria-hidden':true})) svg.setAttribute(k,v)
    const path=document.createElementNS(svg.namespaceURI,'path')
    path.setAttribute('d',icons[key]);svg.append(path);return svg
  }
  function theme(mode) {
    document.documentElement.dataset.mode=mode
    $('#theme').replaceChildren(icon(mode))
    localStorage.setItem('theme',mode)
  }
  theme(localStorage.getItem('theme') || (matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'))
  $('#theme').onclick=()=>theme(document.documentElement.dataset.mode==='dark'?'light':'dark')
  const tabs=[...document.querySelectorAll('nav button')]
  const file=$('#file'),url=$('#url'),desc=$('#description'),status=$('#status'),results=$('#results')
  let mode
  function select(key) {
    mode=key
    tabs.forEach(t=>t.setAttribute('aria-pressed',t.dataset.mode===key))
    url.hidden=key!=='url'; url.required=!url.hidden
    desc.hidden=!url.hidden;desc.required=key==='text'
    desc.placeholder=desc.required?'What did it do? Include names, spoken clues or on-screen words.':'Optional context or transcript'
    file.hidden=['url','text'].includes(key);file.required=!file.hidden;file.value=''
    file.accept=key==='image'?'image/jpeg,image/png,image/webp':'video/mp4,video/quicktime,video/webm'
    $('#hint').textContent={url:'Social links require a screenshot or description. Approved direct video links work here.',image:'Your own PNG, JPEG or WebP · Up to 8 MB',video:'Your own MP4, MOV or WebM · Up to 90 seconds and 32 MB',text:'Include as many distinctive details as you remember.'}[key]
    results.replaceChildren();status.textContent=''
  }
  tabs.forEach(t=>{t.prepend(icon(t.dataset.mode));t.onclick=()=>select(t.dataset.mode)})
  select('url')
  function add(parent,tag,text,cls='') {
    const el=document.createElement(tag);el.textContent=text;el.className=cls;parent.append(el);return el
  }
  function card(r,id) {
    const article=add(results,'article','')
    add(article,'h3',r.name)
    add(article,'p',r.description)
    add(article,'p',[r.category,...r.platforms,r.pricing].filter(Boolean).join(' · '))
    add(article,'span',r.confidence_label+' · '+r.confidence_score+'/100 evidence score','score')
    const list=add(article,'ul','')
    r.evidence.forEach(x=>add(list,'li',x))
    const actions=add(article,'div','','actions')
    const link=add(actions,'a','Official website ↗','primary')
    link.href=r.official_url;link.target='_blank';link.rel='noopener noreferrer'
    const copy=add(actions,'button','Copy link')
    copy.onclick=async()=>{try{await navigator.clipboard.writeText(r.official_url);copy.textContent='Copied'}catch{copy.textContent=r.official_url}}
    for(const correct of [true,false]) {
      const btn=add(actions,'button',correct?'Correct':'Incorrect')
      btn.onclick=async()=>{
        try{
          await request('feedback',json({result_id:id,resource_id:r.id,correct}))
          actions.querySelectorAll('button').forEach(x=>x.removeAttribute('aria-pressed'))
          btn.setAttribute('aria-pressed',true)
        }catch(e){status.textContent=e.message}
      }
    }
  }
  $('form').onsubmit=async e=>{
    e.preventDefault()
    const controls=[...$('form').elements]
    controls.forEach(c=>c.disabled=true)
    results.replaceChildren();status.textContent='Submitting…'
    try{
      const data=await analyse(mode,mode==='url'?url.value.trim():mode==='text'?desc.value:file.files[0],desc.value,s=>status.textContent=s)
      status.textContent=[data.analysis_method!=='none' && (data.cached?'Cached · ':'')+data.analysis_method.replaceAll('_',' '),data.message,...data.notes||[]].filter(Boolean).join('\n')
      data.resources.forEach(r=>card(r,data.id))
      if(data.alternatives?.length){
        add(results,'h2','Possible alternatives')
        data.alternatives.forEach(r=>card(r,data.id))
      }
    }catch(e){status.textContent=e.message}
    finally{controls.forEach(c=>c.disabled=false)}
  }
}
if(typeof document!=='undefined') mount()
