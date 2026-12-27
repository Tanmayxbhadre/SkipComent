// Keep all private results and API requests out of the cache.
const cacheName='skip-static-v2'
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('skip-static-')&&k!==cacheName).map(k=>caches.delete(k))))))
self.addEventListener('fetch',e=>{
  const u=new URL(e.request.url)
  if(u.origin!==location.origin||!/^\/(mark\.svg|geist-\d+.woff2)$/.test(u.pathname)) return
  e.respondWith(caches.open(cacheName).then(async c=>{
    const hit=await c.match(e.request)
    if(hit)return hit
    const r=await fetch(e.request)
    if(r.ok)await c.put(e.request,r.clone())
    return r
  }))
})
