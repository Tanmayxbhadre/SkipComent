import {analyse,request} from '../../frontend/app.js'
import {spawn} from 'node:child_process'
import {createInterface} from 'node:readline'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const worker=spawn(process.env.PYTHON||'python3',['-m','tests.integration.bridge'],{stdio:['pipe','pipe','inherit']})
const lines=createInterface({input:worker.stdout})[Symbol.asyncIterator]()
global.fetch=async(path,{method='GET',headers={},body=''}={})=>{
  const data=Buffer.from(body instanceof Blob?await body.arrayBuffer():body).toString('base64')
  worker.stdin.write(JSON.stringify({method,headers,data,path})+'\n')
  const [code,text]=JSON.parse((await lines.next()).value)
  return new Response(text,{status:code})
}
try {
  for(const path of ['/','/style.css','/app.js','/api/health']) assert.equal((await fetch(path)).status,200)
  const check=(mode,value,extra='')=>analyse(mode,value,extra,console.log)
  const a=await check('text','Try gamma.app or figma.com')
  assert.equal(a.resources.length,2)
  assert.equal((await check('text','Try gamma.app or figma.com')).cached,true)
  assert.equal((await check('url','https://www.instagram.com/reel/ABC1234/')).status,'needs_input')
  assert.equal((await check('text','a private download')).resources.length,0)
  assert.equal((await fetch('/api/resources/gamma.app')).status,200)
  const feedback=await request('feedback',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({result_id:a.id,resource_id:'gamma.app',correct:true})})
  assert.equal(feedback.saved,true)
  if(process.argv[2]){
    const image=new Blob([readFileSync(process.argv[2])],{type:'image/png'})
    assert.ok((await check('image',image)).resources.length)
  }
  if(process.argv[3]){
    const video=new Blob([readFileSync(process.argv[3])],{type:'video/mp4'})
    const result=await check('video',video)
    assert.ok(result.resources.some(r=>r.timestamp!==null))
  }
  console.log('Frontend API integration passed')
} finally {worker.stdin.end()}
