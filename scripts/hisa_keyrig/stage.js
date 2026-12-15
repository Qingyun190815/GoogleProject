// The browser source receives only pose channels over the local loopback.
;(()=>{
  const root=document.documentElement
  if(root.classList.contains('room-only'))return
  const output=root.classList.contains('obs')
  const canvas=document.getElementById('avatar'),st=window.studioState
  const target='/sync/Hisa/pose'
  canvas.width=flags.get('uhd')==='1'?3840:1920;canvas.height=canvas.width*9/16
  const ready=window.liveActor={linked:false,model:'Hisa_KeyArt'}
  let last=0,waiting=false,remote=null,seen=-1e6
  async function sync(now,p){
    if(waiting||now-last<30)return
    waiting=true;last=now
    try{
      if(output){
        const result=await fetch(target,{cache:'no-store',signal:AbortSignal.timeout(1400)})
        const q=await result.json()
        if(Number.isFinite(q.yaw)){seen=performance.now();remote=q}
      }else{
        const body=JSON.stringify(p,(k,v)=>k==='hair'?undefined:typeof v==='number'?Math.round(v*1e4)/1e4:v)
        const r=await fetch(target,{method:'POST',headers:{'Content-Type':'application/json'},body,signal:AbortSignal.timeout(1400)})
        document.getElementById('engine').textContent=r.ok?'动作同步中':'动作同步中断'
      }
    }catch{last=now+600}finally{waiting=false}
  }
  function camera(){
    const inset=st.cutout&&st.mode==='match'
    const span=(booth.chin-booth.top)/(inset?Math.min(.312,st.size):st.size)
    const x=inset?.847:st.x,y=inset?.312:st.y
    return {height:span,center:(booth.chin+booth.top)*.5+(.5-y)*span,x:booth.cx+(.5-x)*span*16/9}
  }
  async function run(){
    const performer=await openPerformer(canvas)
    const motion=createMotion(canvas,booth,output)
    ready.cue=motion.cue
    ready.stats={...performer.stats,chains:motion.chains}
    function tick(now){
      const resting=st.mode==='break'
      if(ready.resting!==resting){canvas.style.visibility=resting?'hidden':'';ready.resting=resting}
      ready.linked=!!(output&&remote&&now-seen<510)
      if(!resting){
        const p=ready.pose=motion.step(st,now,ready.linked?remote:null)
        sync(now,p)
        if(!document.hidden||output)performer.draw(p,camera())
      }
      roomFrame(tick)
    }
    roomFrame(tick)
  }
  canvas.addEventListener('contextlost',()=>{ready.lost=true})
  canvas.addEventListener('contextrestored',()=>{ready.lost=false})
  run().catch(e=>{
    ready.error=String(e);console.error(e)
    document.getElementById('engine').textContent='模型加载失败'
    document.getElementById('cameraAlert').hidden=false
    document.getElementById('cameraProblem').textContent=e.message
  })
})()
