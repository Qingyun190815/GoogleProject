// Pose controller for the key art rig. Positive yaw looks screen-right.
// Capture names are anatomical; the face painter takes screen-space labels.
;(()=>{
'use strict'
const {sin,cos,min,max,abs,exp}=Math, clip=(x,a=-1,b=1)=>min(b,max(a,x)),unit=x=>clip(x,0,1)
const ease=x=>{const u=unit(x);return u*u*(3-2*u)}
const between=(a,b)=>a+(b-a)*Math.random()
const length={signature:3.25,wink:1.22,nod:1.69}
window.createMotion=function(canvas,profile,obs){
  let t=0,last=null,focusUntil=-1,lx=0,ly=0,action='',start=0,old=null
  const memory={},pendula={},events=new AbortController()
  if(!obs)canvas.addEventListener('pointermove',e=>{
    const r=canvas.getBoundingClientRect()
    lx=clip(((e.clientX-r.left)/r.width-window.studioState.x)*2.55)
    ly=clip(((e.clientY-r.top)/r.height-window.studioState.y)*2.15)
    focusUntil=t+1.55
  },{signal:events.signal})
  const cue=k=>{if(!Object.hasOwn(length,k))return 0;action=k;start=t;return length[k]}
  const pulse=(x,a,b,c,d)=>ease((x-a)/(b-a))*ease((d-x)/(d-c))
  // Event times live on the controller. The relay sends the resulting lids and
  // gaze, so a connected browser source never has to reproduce a random choice.
  let blinkAt=between(1.4,3.6),closing=-1,duration=.26,second=false
  let glanceAt=between(.7,1.6),gx=0,gy=0
  function idleEyes(sleepy,tracked,looking){
    if(tracked){
      closing=-1;second=false;blinkAt=t+1.25
    }else if(t>=blinkAt){
      closing=t
      duration=between(.215,.30)*(1+.56*sleepy)
      const repeat=!second&&Math.random()<.16
      blinkAt=t+duration+(repeat?between(.095,.195):between(2.05,5.25))
      second=repeat
    }
    const blink=pulse((t-closing)/duration,0,.33,.49,1)
    if(looking){
      gx=gy=0;glanceAt=t+.42
    }else if(t>=glanceAt&&blink<.12){
      // Long fixations with occasional shorter looks back towards the lens.
      const center=abs(gx)>.1&&Math.random()<.62
      gx=between(-1,1)*(center ? .045 : .255)
      gy=between(-1,1)*(center ? .028 : .115)
      glanceAt=t+between(.95,3.95)*(1+.31*sleepy)
    }
    return blink
  }
  function pose(st,remote){
    const f=remote?{}:window.sampleCapture?.()||{},manual=k=>(st.manual[k]||0)*.01
    const mood=k=>Number(st.mood===k),awake=st.breath?1:0
    const smile=max(mood('smile'),f.smile||0),shy=mood('shy'),frown=max(f.frown||0,mood('angry')),sad=mood('sad')
    const surprise=max(f.surprise||0,mood('surprise')),sleepy=mood('sleepy')
    const att=ease((focusUntil-t)/.55),lilt=awake*(.57*sin(t*.86)+.37*sin(t*.52))
    const breath=awake*(sin(1.47*t-.27*sin(.61*t))*.86+.14*sin(2.94*t))
    const blink=idleEyes(sleepy,remote||f.blinkL!=null||f.blinkR!=null,
      remote||!awake||att>0||f.gazeX!=null||f.gazeY!=null)
    // A measured zero is a closed mouth, including silence from the mic.
    const demo=st.manual.demo&&f.open==null
    const phrase=demo?pulse(t%3.67,0,.14,3.01,3.45):0
    const syllable=phrase*unit(.33+.33*sin(t*14.5+.48*sin(t*3.1))+.24*cos(t*8.2)-.19*sin(t*22.1))
    const vowel=phrase*unit(.44+.46*cos(t*4.83)-.22*sin(t*8.1))
    // Sliders trim the centre without also reducing tracking sensitivity.
    const add=(axis,v)=>clip(manual(axis)+v)
    const yaw=add('yaw',f.yaw??(.22*lilt+.58*lx*att-.16*shy))
    const pitch=add('pitch',f.pitch??(.085*breath+.073*lilt+.34*ly*att+.21*shy+.23*sleepy+.14*sad))
    const roll=add('roll',f.roll??(-.125*lilt-.12*lx*att-.27*shy+.17*smile))
    const brows=.54*surprise-.36*frown-.15*sleepy+.17*smile
    const p={yaw,pitch,roll,weight:lilt,body:clip(.52*yaw+.31*lilt),breath,smile,shy,frown,sad,surprise,sleepy,
      gazeX:clip(f.gazeX??(att*lx*.76+gx-.18*yaw)),gazeY:clip(f.gazeY??(att*ly*.59+gy+.28*shy+.22*sleepy)),
      pupil:1+.022*breath-.1*surprise+.035*shy,
      browL:clip((f.browR||0)+brows+.14*sad-.13*roll),browR:clip((f.browL||0)+brows-.08*sad+.15*roll),
      blinkL:max(f.blinkR??blink,manual('winkL')),blinkR:max(f.blinkL??blink,manual('winkR')),
      open:unit(max(f.open??syllable,manual('mouth'),.54*mood('surprise'))),
      round:unit(max(f.round??vowel,.73*mood('surprise'))),
      form:clip(.46+manual('form')+(f.form??(.11*syllable-.43*vowel))+.61*smile-.51*surprise-1.35*frown-1.29*sad-.25*sleepy),
      asym:clip(f.asym??(.21*smile)),
      shoulder:add('shoulder',(f.shoulder||0)+.15*lilt-.29*roll),wind:manual('wind')}
    for(const k of ['L','R']){
      p['wrist'+k]=add('wrist'+k,(f['wrist'+k]||0)+.06*lilt)
    }
    const u=t-start
    if(u>length[action])action=''
    const move=(a,b,c,d,fields)=>{
      const h=pulse(u,a,b,c,d)
      for(const k in fields)p[k]+=(fields[k]-p[k])*h
    }
    switch(action){
      case 'signature':
        move(0,.27,2.29,3.08,{gazeX:.22,gazeY:-.035,browR:.44})
        move(.08,.95,2.09,3.16,{yaw:-.76,pitch:-.09,roll:-.79})
        move(.22,1.08,2.17,3.25,{body:.27,shoulder:.2})
        move(.48,1.12,2.26,3.17,{smile:.38,form:.82,asym:.32})
        break
      case 'wink':
        move(0,.31,.66,1.22,{smile:.81,form:.97,roll:-.4,browR:.39})
        move(.12,.24,.57,.73,{blinkL:1,blinkR:0})
        break
      case 'nod':
        move(0,.46,.6,1.02,{pitch:.84,blinkL:1,blinkR:1,breath:-1,gazeY:.5})
        move(.65,1.17,1.28,1.69,{pitch:-.2,form:.8})
        break
    }
    // Derive secondary channels after gestures, including asymmetric brow raises.
    p.slopeL=clip(-.5*p.browL+.08*p.roll)
    p.slopeR=clip(-.5*p.browR-.08*p.roll)
    p.light=clip(.76*p.pitch-.48*p.yaw+.21*p.roll+.15*breath+.09*lilt)
    p.teeth=unit(f.teeth??((.46+.36*p.form+.16*p.smile+.12*p.open)*(1-.72*p.round)))
    p.tongue=unit(f.tongue??(p.open*(.88-.52*p.round)+.12*syllable))
    return p
  }
  function step(st,ms,remote){
    const dt=last===null?1/60:clip((ms-last)*.001,.001,.064);t+=dt;last=ms
    const p=pose(st,remote)
    for(const k in p){
      const v=Number.isFinite(remote?.[k])?remote[k]:p[k]
      const f=k.startsWith('blink')?62:remote?48:
        /^(open|round|tongue|teeth|asym|form)$/.test(k)?32:
        k.startsWith('gaze')?24:k==='body'?7.8:k==='shoulder'?9:16
      p[k]=memory[k]=v+((memory[k]??v)-v)*exp(-dt*f)
    }
    // Each chain has a faster attachment followed by a freely settling end.
    // Substep both masses together, even on a slow browser-source frame.
    const h={},prev=old||p,n=Math.ceil(180*dt),sub=dt/n
    function spring(k,goal,f,z,limit=22){
      const a=pendula[k]??={base:0,speed:0,end:0,v:0}
      if(!st.physical){a.base=a.speed=a.end=a.v=0}
      else{
        const target=clip(goal,-limit,limit),fast=f*1.86
        for(let i=0;i<n;i++){
          a.speed+=(fast*fast*(target-a.base)-1.52*fast*a.speed)*sub
          a.base+=sub*a.speed
          a.v+=(f*f*(a.base-a.end)-2*z*f*a.v)*sub
          a.end+=sub*a.v
        }
      }
      return h[k]=clip(.18*a.base+.82*a.end,-limit,limit)
    }
    const velocity=k=>clip((p[k]-prev[k])/(dt*3.2))
    // The relay strips hair, so wind must be reconstructed from synced pose
    // values only. No local clock or random phase is used in this section.
    const wind=p.wind*(14+2.6*p.breath+1.8*p.weight-1.2*p.light)
    const head=10*p.roll-16*velocity('roll')-9*velocity('yaw')+1.9*p.breath
    const trunk=wind-11*velocity('body')+6*p.weight-3*velocity('shoulder')
    spring('center',(head+wind)*.32+velocity('pitch'),20,.58,8)
    const skirt=spring('skirt',trunk*1.12,7.6,.68,24)
    spring('hem',skirt*.49,11.4,.55,12)
    for(const k of ['L','R']){
      const s=k==='L'?1:-1,sideWind=wind*(1+s*(.105+.08*p.yaw-.06*p.weight))
      const lift=s*(2.9*velocity('pitch')+1.35*p.pitch-.9*p.breath)
      const air=head+sideWind
      // Displacements are in the original portrait's pixels, positive right.
      spring('fringe'+k,air*.38-lift,18+s,.59,9)
      spring('side'+k,air*.54-lift*.59+s*1.5*p.weight,14-s,.64,11)
      const root=spring('back'+k,air-.8*lift,12+s,.66)
      spring('tailTip'+k,root*.91+air*.52+.25*sideWind-1.9*lift,9-s*.71,.53,31)
      spring('pleat'+k,skirt*.53+s*p.weight*2.4,13.3+s,.57)
      spring('ribbon'+k,trunk*1.3+p.breath*(1+1.2*s)+sideWind-wind,10+s*.84,.58,29)
      // Small passive follow-through only, with the hands below the elbows.
      const arm=spring('arm'+k,-s*2*velocity('body')-1.5*velocity('shoulder'),14,.77,3)
      spring('sleeve'+k,.42*sideWind+.91*arm,13+s,.59,12)
    }
    old=p;p.hair=h
    return p
  }
  return {step,cue,dispose:()=>events.abort(),chains:19}
}
})()
