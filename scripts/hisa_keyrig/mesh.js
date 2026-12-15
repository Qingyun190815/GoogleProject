// Shared skinning kernel. The native writer samples this bind pose and its keys;
// the local performer evaluates the rotations and spring chain continuously.
;(()=>{
'use strict'
const {hypot,sin,cos,abs,min,max,exp}=Math
const sat=t=>min(1,max(0,t))
const ramp=(x,a,b)=>{const t=sat((x-a)/(b-a));return t*t*(3-2*t)}
const neutral={yaw:0,pitch:0,roll:0,body:0,weight:0,breath:0,shoulder:0,open:0,form:.46,pupil:1,
  blinkL:0,blinkR:0,gazeX:0,gazeY:0,browL:0,browR:0,armL:0,armR:0,flexL:0,flexR:0,wristL:0,wristR:0}
const bind=(x,y,a)=>{const c=cos(a),s=sin(a);return (u,v)=>[x+(u-x)*c-(v-y)*s,y+(u-x)*s+(v-y)*c]}
function grid(n){
  const [x,y,r,b]=n.box,cols=Math.ceil((r-x)/n.step),rows=Math.ceil((b-y)/n.step)
  const points=[],idx=[]
  for(let j=0;j<=rows;j++)for(let i=0;i<=cols;i++){
    const a=points.length/2
    points.push(x+(r-x)*i/cols,y+(b-y)*j/rows)
    if(i<cols&&j<rows)idx.push(a,a+cols+1,a+1,a+1,a+cols+1,a+cols+2)
  }
  n.uv=new Float32Array(points)
  n.indices=new Uint16Array(idx)
  n.world=new Float32Array(points.length)
  return n
}
function fit(art){
  // Eye centres, nose and mandible on the tilted key, registered in portrait units.
  const Sx=1122/art.turn.width,Sy=1402/art.turn.height
  const a=Math.atan2(-40*Sy,181*Sx)
  const inv=bind(558,390,-a)
  const [nose]=inv(542*Sx,471*Sy), [jaw]=inv(594*Sx,610*Sy)
  return {roll:a,nose:nose-565,chin:jaw-567,eyeRatio:hypot(181*Sx,40*Sy)/181}
}
function skin(raw,guide){
  const p=Object.assign({},neutral,raw),h=p.hair||{}
  const {body,weight,shoulder,yaw,pitch,roll,breath}=p
  const drift=weight*13+body*6, shoulderAngle=shoulder*.105+.022*weight
  const lean=body*17+weight*7+roll*3
  const up=breath*3.4
  const chest=bind(400,403,shoulderAngle)
  const pelvis=(x,y)=>[x+drift,y+weight*(x-400)*.018]
  function trunk(x,y){
    const t=ramp(y,716,398)
    const [u,v]=chest(x,y)
    const b=ramp(y,693,478)
    return [x+drift+t*(lean+u-x)+body*(1-((x-400)/174)**2)*b*6+(x-400)*.011*breath*b,
      y+t*(v-y)-b*up+weight*(x-400)*.018*(1-t)]
  }
  const [anchorX,anchorY]=trunk(400,304)
  const headAngle=-guide.roll*1.19*roll+shoulderAngle*.39
  const headTurn=bind(566,571,headAngle)
  function skull(x,y){
    const side=x<566?'R':'L',dx=x-566
    const top=ramp(y,32,349),bottom=ramp(y,472,607)
    const face=exp(-((dx*dx)/92500))*top
    const nearNose=exp(-((dx*dx+(y-457)**2)/5700))
    const fall=ramp(abs(dx),113,267)
    const fringe=(h['fringe'+side]||0)*ramp(y,72,258)*(1-ramp(y,264,352))
    const wisp=(h['side'+side]||0)*ramp(y,140,535)*fall
    const breeze=(h.center||0)*ramp(y,42,196)*(1-ramp(y,224,320))
    // Project the rounded skull separately from the nose and cheek plane.
    const depth=7+face*(37-8*bottom)+nearNose*(abs(guide.nose)*.49)
    const chinSide=bottom*(1-fall)*(abs(guide.chin)*.22-1)
    let u=x+yaw*(depth+chinSide)-dx*yaw*yaw*.039*top+fringe+wisp+breeze
    let v=y+pitch*(6+face*28+nearNose*6-9*bottom)-pitch*pitch*.025*(y-336)
    v+=p.open*7*bottom*(1-fall)+yaw*dx*.016*top
    u+=yaw*(1-guide.eyeRatio)*dx*.12
    const [a,b]=headTurn(u,v)
    return [anchorX+(a-566)*.477+4*yaw,anchorY+(b-609)*.477+pitch*2]
  }
  const arms={},tails={}
  for(const s of [-1,1]){
    const a=hisaArm.pose(p,s),b=hisaArm.bones[s]
    const pivots=[[...b.shoulder,a.upper],[...b.elbow,a.lower],[...b.wrist,a.hand],...b.fingers.map((f,i)=>[...f,a.digits[i]])]
    const bones=pivots.map(v=>bind(...v))
    const [X,Y]=trunk(...a.shoulder)
    arms[s]=(i,x,y)=>{
      if(i>=3)[x,y]=bones[i](x,y)
      if(i>=2)[x,y]=bones[2](x,y)
      if(i>=1)[x,y]=bones[1](x,y)
      const [u,v]=bones[0](x,y)
      return [u+X-a.shoulder[0],v+Y-a.shoulder[1]]
    }
    const x0=s<0?416:716, y0=614
    const [tx,ty]=skull(x0,y0)
    const k=s<0?'R':'L'
    const root=(h['back'+k]||0)*.66,tip=(h['tailTip'+k]||0)
    tails[s]=(x,y)=>{
      const d=y-y0,t=sat(d/299)
      const ang=headAngle*(1-.87*t)+.0028*(root*(1-t)+tip*t)
      const dx=x-x0
      return [tx+.477*(cos(ang)*dx-sin(ang)*d)+t*(root*.47+tip*.28-3*yaw),
        ty+.477*(sin(ang)*dx+cos(ang)*d)-t*abs(tip)*.13]
    }
  }
  function vertex(n,x,y){
    const {s,space}=n,k=s<0?'R':'L'
    if(space==='head')return skull(x,y)
    if(space==='tail')return tails[s](x,y)
    if(space==='torso'||space==='scarf'||space==='neck'){
      let u=400+(x-566)*.492,v=324+(y-646)*.5+max(0,y-1020)*.085
      if(space==='neck'){
        const neck=ramp(y,683,564)
        u+=neck*(yaw*6+roll*4)
        v+=neck*(pitch*8)
      }else if(space==='scarf'){
        const q=ramp(y,992,1380)
        const w=(h[x<570?'ribbonR':'ribbonL']||0)
        const mean=((h.ribbonL||0)+(h.ribbonR||0))/2
        u+=q*(mean+(w-mean)*ramp(y,1240,1350))*.75
        v-=q*abs(w)*.16
      }
      return trunk(u,v)
    }
    if(space==='arm')return arms[s](n.bone,x,y)
    if(space==='sleeve'){
      const a=arms[s](0,x,y)
      const t=ramp(y,399,545),b=trunk(x,y), lag=(h['sleeve'+k]||0)*ramp(y,426,575)
      const blend=.74+.26*t
      return [b[0]+(a[0]-b[0])*blend+lag*.38,b[1]+(a[1]-b[1])*blend+lag*.09]
    }
    if(space==='skirt'){
      const t=ramp(y,704,1142)
      const [u,v]=pelvis(x,y), pleat=(h.pleatR||0)*(1-ramp(x,274,527))+(h.pleatL||0)*ramp(x,274,527)
      return [u+t*((h.skirt||0)*.92+pleat*.53+.21*pleat*sin((x-220)*.12)+body*9),
        v+t*((h.hem||0)*.26*sin((x-200)/44)+.012*pleat*(x-404)/5-weight*(x-400)*.012)]
    }
    if(space==='legs'){
      const t=1-ramp(y,1125,1723), knee=ramp(y,1115,1260)*(1-ramp(y,1260,1723))
      return [x+t*drift+knee*(weight*7+s*body*3),y+t*(weight*(x-400)*.018+abs(weight)*2)]
    }
    return [x,y]
  }
  return {origin:[anchorX,anchorY],vertex,apply(n){
    for(let j=0;j<n.uv.length;j+=2){
      const xy=vertex(n,n.uv[j],n.uv[j+1])
      n.world[j]=xy[0];n.world[j+1]=xy[1]
    }
    return n.world
  }}
}
window.HisaMesh={grid,skin,fit,neutral}
})()
