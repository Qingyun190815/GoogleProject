// Takei Hisa, in the full resolution local coordinates of the front portrait.
// The eye apertures, lashes and irises have separate degrees of freedom.
// The live renderer projects each feature separately. The export painter
// at the end also supports the split iris/lash masks used by the native rig.
;(() => {
  'use strict'
  const {min, max} = Math
  const unit = n => min(1,max(0,n))
  const signed = n => min(1,max(-1,n))
  const mix = (a,b,k) => a + (b-a)*k
  const paths = new Map()
  function path(d) {
    if (!paths.has(d)) paths.set(d,new Path2D(d))
    return paths.get(d)
  }
  function linear(g,x1,y1,x2,y2,...keys){
    const f=g.createLinearGradient(x1,y1,x2,y2)
    for(let i=0;i<keys.length;i+=2) f.addColorStop(keys[i],keys[i+1])
    return f
  }
  function fill(g,color,d) {
    g.fillStyle=color
    if (d) g.fill(path(d)); else g.fill()
  }
  function oval(g,c,x,y,w,h,angle=0) {
    g.beginPath()
    g.ellipse(x,y,w,h,angle,0,Math.PI*2)
    fill(g,c)
  }
  function bloom(g,x,y,w,h,color) {
    g.save()
    g.translate(x,y)
    g.scale(w,h)
    const haze=g.createRadialGradient(0,0,0,0,0,1)
    haze.addColorStop(0,color)
    haze.addColorStop(1,color.slice(0,7)+'00')
    g.fillStyle=haze
    g.fillRect(-1,-1,2,2)
    g.restore()
  }

  // Reconstruct the small patch of skin occluded by the original still eyes.
  // Leave the blush lines in place, including their irregular painted edges.
  function underpaint(g){
    const skin=linear(g,0,292,0,442,0,'#fed4c2',.53,'#fed3c2',.77,'#fed3c2',1,'#feccbd')
    fill(g,skin,'M424 305 L439 304 Q443 337 459 355 Q449 339 456 304 Q491 304 528 323 L528 413 Q513 435 493 435 Q452 438 435 425 Q402 409 405 373 L406 355 Q406 344 409 339 C411 349 416 363 424 372 Q414 341 424 305Z')
    fill(g,skin,'M590 322 Q624 304 669 301 Q671 319 665 325 Q676 316 677 300 L699 301 Q720 343 689 371 Q708 354 714 338 Q717 350 719 375 Q717 413 695 420 Q674 438 634 434 L601 426Z')
    // Continue the hairlines under the lash tips and eyebrows with tapered
    // strokes. They stay in the same place during a wink or frown.
    fill(g,skin,'M417 306 L429 304 L423 351 L417 343Z M435 303 H461 V346 L446 341Z M668 302 H680 V317 H668Z M693 303 L702 303 L708 316 H694Z')
    fill(g,linear(g,404,303,404,318,0,'#c45c58',1,'#b65956'),'M399 306 L408 306 L406 313 L397 315 Z')
    fill(g,'#eea18f','M419 302 L425 302 Q414 330 425 374 Q409 347 419 302Z')
    fill(g,linear(g,410,301,410,357,0,'#fa9180',.39,'#f77e73',1,'#f7957a'),
        'M407 302 L420 302 Q412 331 424 372 Q405 333 407 302Z')
    fill(g,'#813b35','M409 302 Q406 316 403 328 Q405 315 406.5 306Z')
    fill(g,'#893933','M408 300 Q407 345 425 374 Q407 347 408 300Z')
    fill(g,'#954943','M421 298 Q413 342 425 374 Q410 346 421 298Z')
    fill(g,'#eea494','M451 302 L456 302 Q447 340 459 354 L455 351Z')
    fill(g,'#fb897a','M440 300 L453 300 Q448 329 455 347 Q443 325 440 300Z')
    fill(g,'#975444','M439 299 Q445 332 459 354 Q443 336 439 299Z')
    fill(g,'#894237','M453 296 Q448 333 459 354 Q446 335 453 296Z')
    fill(g,'#93504b','M671 299 C672 307 671 314 668 322 Q675 310 675 299Z')
    fill(g,'#e79788','M698 301 L704 302 Q715 344 690 370 Q713 343 698 301Z')
    fill(g,'#c95e61','M704 305 L714 305 Q715 353 690 370 Q717 341 704 305Z')
    fill(g,'#7f3636','M702 297 Q722 351 690 370 Q720 347 702 297Z')
    fill(g,'#f99284','M387 381 Q391 380 394 378 L398 387 Q390 388 387 381Z')
    fill(g,'#b3534d','M391 363 Q397 387 401 406 Q396 393 391 363Z')
    fill(g,'#f79081','M394 367 Q401 390 402 392 L399 389Z')
    fill(g,'#eb9c8b','M399 359 Q404 369 405 372 Q404 385 409 409 Q401 400 399 359Z')
    fill(g,'#803835','M399 352 Q398 376 404 398 Q399 372 400 352Z')
    fill(g,'#ee9d91','M718 363 L723 359 Q721 386 716 400 Q718 380 718 363Z')
    fill(g,'#f1827b','M723 368 L726 368 L730 379 Q740 384 737 386 Q730 384 721 392 Z')
    fill(g,'#893f3f','M723 358 Q722 380 718 405 Q723 381 724 358Z')
    fill(g,'#923c3e','M735 356 Q735 373 730 391 Q734 381 736 357Z')
    fill(g,'#8b3d37c9','M712 337 Q706 362 690 370 Q706 358 714 332 Z')
    // Broad, very light transitions into the warm complexion.
    bloom(g,448,439,69,33,'#ff908211')
    bloom(g,677,437,72,32,'#ff958319')
    bloom(g,564,531,59,22,'#ffd3c2ff')
    fill(g,linear(g,516,530,618,530,0,'#fed3c2',.48,'#fdd2c1',1,'#fdd1bf'),
      'M523 519 Q559 524 609 518 L609 534 Q555 559 521 533Z')
  }

  // Local eye space always has the lateral canthus on the left.
  function iris(g,p,mirror) {
    const gazeX=signed(p.gazeX||0), gazeY=signed(p.gazeY||0)
    const light=signed(p.light||0)
    const size=min(1.15,max(.78,p.pupil||1))
    g.save()
    const dx=(mirror?-1:1)*gazeX
    // Compress the iris slightly towards the temples as the eyeball rotates.
    g.translate((mirror?465.7:472)+(dx<0?20.4:18.7)*dx,394.6+gazeY*12.5)
    if(mirror) g.scale(-1,1)
    const scale=.78+.22*size
    g.scale(scale*(1-.073*gazeX*gazeX),scale*(1-.04*gazeY*gazeY))
    const rim=linear(g,0,-33,0,34,0,'#231222',.45,'#32182b',1,'#52243e')
    oval(g,rim,0,0,31.9,36.5)
    const gem=linear(g,0,-31,0,34,0,'#30172f',.30,'#51274f',.57,'#6e3565',.84,'#b05c93',1,'#e28bab')
    oval(g,gem,0,0,28.9,34.2)
    g.save()
    g.clip()
    // Layered violet reflections: the aperture never scales the painted pupil.
    fill(g,'#41193e4a','M-31 -12 Q-4 -29 30 -7 V20 Q-2 -4 -31 17Z')
    g.save()
    g.translate(1.4*light-1.9*gazeX,1.4*gazeY-1.3*light)
    fill(g,'#e995d23d','M-34 5 Q-6 -10 34 5 V36 H-34Z')
    fill(g,'#ffc4ec29','M-33 16 Q-4 -7 34 14 Q16 4 1 5 Q-16 5 -33 16')
    oval(g,'#37132950',-.5,1,16.4,20.8)
    oval(g,'#e995cc33',-.5,2.5,14.8,18)
    const glow=linear(g,0,9,0,35,0,'#ed91c079',1,'#f9aecfd4')
    oval(g,glow,.4,25,15.5,15.5)
    bloom(g,.4,24,22,14,'#ffdfe542')
    fill(g,'#ffdaed70','M-21 21 Q-8 36 12 29 Q-10 39 -21 21')
    fill(g,'#fdeaff68','M-24 14 L-21 19 L-23 18 Z M18 26 L20 21 L20 24Z')
    g.restore()
    g.save()
    g.scale(size,size)
    oval(g,'#321429dc',0,0,9.3,12.3)
    oval(g,linear(g,0,-11,0,10,0,'#44203f',1,'#5c294c'),0,0,8.4,11.4)
    g.restore()
    g.save()
    g.translate(-gazeX+light,-gazeY)
    fill(g,'#d58fd146','M-20 -14 Q-17 -20 1 -18 Q-10 -15 -14 -9 Q-22 -10 -20 -14')
    oval(g,'#dfa2e02b',-16,-12,3.5,2.8,-.6)
    if(mirror) fill(g,'#c882c75d','M7 -18 Q16 -19 20 -12 Q21 -9 15 -9 Q14 -13 7 -18')
    else oval(g,'#c882c778',15,-10,3,3.6,-.67)
    g.restore()
    g.restore()
    const lx=-24+2.4*light-3.8*gazeX, ly=5-light*1.6-3*gazeY
    bloom(g,lx,ly,13,10,'#ffe7f354')
    oval(g,'#fff9fa',lx,ly,7.9+.45*light,5.25+.34*light,-.46)
    oval(g,'#fff5fff0',23+light-1.7*gazeX,15-1.5*gazeY,3.9,.34*light+1.7,.34)
    g.restore()
  }

  function eyebrow(g,raise,tilt,anger,sad,blink){
    g.save()
    // Brow elevation has more travel than depression. When lowered, limit
    // the inner edge to avoid intersecting the animated crease.
    const lift=raise*(raise>0?22:13)
    const rotation=min(.20+.004*lift,tilt*.2+anger*.08-sad*.12)
    g.translate(455+3*anger+2*sad,310-lift+blink*2)
    g.rotate(rotation)
    g.translate(-455,-310)
    // Only a faint tapered line is visible through the side fringe.
    const edge=linear(g,390,0,520,0,0,'#79323400',.25,'#73342ea1',.57,'#753636',1,'#522526')
    const color=linear(g,410,0,520,0,0,'#9049431a',.4,'#a9544a',.78,'#d36d5f',1,'#863737')
    g.beginPath()
    g.moveTo(391,316)
    const arch=raise*4-anger*1.7
    g.bezierCurveTo(423,300+sad*6-arch,501,307-anger*4-arch,524,332-8*sad)
    g.bezierCurveTo(495,316-anger*4-arch,435,299+sad*7-arch,391,316)
    fill(g,color)
    g.strokeStyle=edge; g.lineWidth=.95;g.stroke()
    g.restore()
  }
  function eye(g,p,mirror,layer){
    const side=mirror?'R':'L',raise=signed(p['brow'+side]||0)
    const tilt=signed(p['slope'+side]||0)
    const smile=unit(p.smile||0),sad=unit(p.sad||0),anger=unit(p.frown||0)
    const sleepy=unit(p.sleepy||0),surprise=unit(p.surprise||0)
    const blink=unit(p['blink'+side]||0)
    const squint=unit(.125*smile+.42*sleepy+.11*anger+.08*sad)
    const closed=mix(squint,1,blink)
    const happy=smile*blink
    const open=1-closed
    const follow=signed(p.gazeY||0)*open
    g.save()
    if (mirror){ g.translate(1121,-1); g.scale(-1,1) }
    const whole=!layer||layer==='eye'+side
    if(!layer||layer==='brow'+side) eyebrow(g,raise,tilt,anger,sad,blink)
    if(!whole && layer!=='lid'+side && layer!=='white'+side){
      if(layer==='iris'+side) iris(g,p,mirror)
      g.restore()
      return
    }
    if(whole || layer==='lid'+side){
      g.save()
      const down=max(0,-raise)
      g.translate(0,blink*5-raise*5+anger*3+8*down+follow*1.8)
      g.globalAlpha*=1-.63*down
      fill(g,linear(g,472,334,521,351,0,'#af474300',.57,'#b14b4870',1,'#ff6f635d'),
          'M471 335 Q525 341 521 359 Q505 338 471 335')
      fill(g,linear(g,475,334,518,354,0,'#a64e4100',.63,'#a64e4182',1,'#a64e4100'),
          'M476 335 Q507 338 520 358 Q506 340 476 335')
      g.restore()
    }
    // Common end points prevent a pinhole as the eyes shut.
    const x0=418,x3=511
    const y0=mix(385,400,closed)-happy*2+follow*1.9
    const y3=mix(389,405,closed)+anger*4-happy*4+follow*2.1
    const blinkHeight=414-31*happy
    const t1=mix(362-11*surprise-3*raise-5*anger+3*sad,blinkHeight-2,closed)+follow*5
    const t2=mix(367-10*surprise-2*raise+9*anger-4*sad,blinkHeight+3,closed)+follow*5
    const tx=mix(443,444,closed), ux=mix(483,482,closed)
    // The relaxed lower lid has a flat central segment and tapered corners.
    // Converge its two cubics onto the exact de Casteljau split of the
    // upper lid, so a closed smile has no residual slit at either corner.
    const [mx,my]=point(.5,x0,y0,tx,t1,ux,t2,x3,y3)
    const lift=3.6*smile-2.2*surprise-2.8*follow
    const catchUp=closed*closed
    const lower=[
      mix(424,(x0+tx)*.5,catchUp),mix(417-lift,(y0+t1)*.5,catchUp),
      mix(444,(x0+2*tx+ux)*.25,catchUp),mix(427-lift,(y0+2*t1+t2)*.25,catchUp),
      mix(471,mx,catchUp),mix(426.6-lift,my,catchUp),
      mix(499,(tx+2*ux+x3)*.25,catchUp),mix(426.2-lift,(t1+2*t2+y3)*.25,catchUp),
      mix(515,(ux+x3)*.5,catchUp),mix(425-lift,(t2+y3)*.5,catchUp)
    ]
    const [ax,ay,bx,by,cx,cy,dx,dy,ex,ey]=lower
    const upper=()=>g.bezierCurveTo(tx,t1,ux,t2,x3,y3)
    const back=()=>{
      g.bezierCurveTo(ex,ey,dx,dy,cx,cy)
      g.bezierCurveTo(bx,by,ax,ay,x0,y0)
    }
    if(open>.003 && (whole||layer==='white'+side)){
      g.save()
      g.beginPath();g.moveTo(x0,y0);upper();back()
      fill(g,linear(g,417,385,502,426,0,'#fad9d6',.45,'#fce6e4',1,'#fff1ef'))
      g.clip()
      if(whole) iris(g,p,mirror)
      g.beginPath();g.moveTo(x0-8,y0-52);g.lineTo(x0-6,y0+24)
      g.bezierCurveTo(tx,t1+12,ux,t2+12,x3+5,y3+13)
      g.lineTo(x3+8,y0-52);g.closePath()
      fill(g,linear(g,417,0,511,0,0,'#7c345864',.28,'#6c244224',.55,'#56224327',1,'#82385861'))
      // A sliver of light on the tear film tracks the lower lid.
      g.beginPath();g.moveTo(x3,y3);back()
      g.strokeStyle='#ffdbe468';g.lineWidth=3.4;g.stroke()
      g.restore()
    }
    if(layer==='white'+side){ g.restore(); return }
    if(open>.003){
      // Fine, interrupted lower lash line following the lower lid.
      g.save()
      g.globalAlpha*=open
      g.beginPath();g.moveTo(x3,y3);back()
      g.strokeStyle=linear(g,426,0,509,0,0,'#92282200',.275,'#661f2100',.36,'#622324af',.57,'#35131ce3',.81,'#572029d4',.91,'#821e2900')
      g.lineWidth=1.72;g.stroke()
      const lowerAt=t=>t<.5 ? point(t*2,x0,y0,ax,ay,bx,by,cx,cy)
                            : point(t*2-1,cx,cy,dx,dy,ex,ey,x3,y3)
      for(const t of [.273,.32,.39,.465,.565,.675]){
        const [x,y]=lowerAt(t)
        g.beginPath()
        g.moveTo(x+1.2,y-.32)
        g.quadraticCurveTo(x-.85,y-.2,x-3.5+10*(t-.28),y+2.8)
        g.lineTo(x-.7,y);g.closePath()
        fill(g,t<.34?'#be60509e':'#68232ac2')
      }
      g.restore()
    }
    function point(t,x0,y0,x1,y1,x2,y2,x3,y3){
      const u=1-t
      return [u**3*x0+3*u*u*t*x1+3*t*t*u*x2+t**3*x3,
              u**3*y0+3*u*u*t*y1+3*t*t*u*y2+t**3*y3]
    }
    const thick=6.1+2.8*open
    const wing=x0-12+4*closed
    const ink=linear(g,402,y0-6,518,y3,0,'#67302b',.52,'#38191a',1,'#502222')
    const edge=[wing,y0-5.7,tx-6*open,t1-thick-1,ux+1,t2-thick-6*open,x3+9,y3+7*open-2*closed+3*happy]
    const outer=389+8*closed
    g.beginPath()
    g.moveTo(outer,y0-1-5*closed)
    g.quadraticCurveTo(outer+10,y0-1-5*closed,wing,y0-5.7)
    g.bezierCurveTo(...edge.slice(2))
    g.quadraticCurveTo(x3+5,y3+3.4*open,x3,y3)
    g.bezierCurveTo(ux,t2,tx,t1,x0,y0)
    g.quadraticCurveTo(x0-1,y0+15*open,x0+13*open,y0+29*open)
    g.quadraticCurveTo(wing+9,y0+18*open,wing,y0+.4-3*closed)
    g.closePath()
    fill(g,ink)
    g.save()
    g.clip()
    g.beginPath();g.moveTo(x0-8,y0)
    g.bezierCurveTo(tx-4,t1-5,ux,t2-5,x3+4,y3+3)
    g.strokeStyle=linear(g,407,0,516,0,0,'#bc685000',.56,'#e4926933',1,'#bc685000')
    g.lineWidth=2.7;g.stroke()
    g.restore()
    if(open>.01){
      // The inner corner fans into fine, separate tapered strokes.
      g.save();g.globalAlpha*=open
      const [x,y]=point(.672,...edge)
      g.beginPath();g.moveTo(x-3,y+1.5)
      g.quadraticCurveTo(x+12,y+.4,x3+8,y3-3)
      g.quadraticCurveTo(x+14,y+3,x+1,y+5.2)
      fill(g,ink)
      g.beginPath();g.moveTo(x0-8,y0-2)
      g.quadraticCurveTo(x0-4,y0+10*open,x0-3,y0+17*open)
      g.quadraticCurveTo(x0-7,y0+9*open,x0-11,y0)
      fill(g,ink)
      g.restore()
    }
    // Fan the lash tips from fixed arc coordinates along the moving lid.
    for(const [t,w,h] of [[.091,14,1.2],[.23,17,1.4],[.44,13,5.2]]){
      const [x,y]=point(t,...edge)
      g.beginPath()
      g.moveTo(x+4,y+1.35)
      g.quadraticCurveTo(x-7,y-1,x-w,y-h-5*closed)
      g.quadraticCurveTo(x-6,y+.65,x+1,y+2.25)
      g.closePath();fill(g,ink)
    }
    // Tapered pink eye socket crease.
    g.beginPath()
    const foldY=closed*14-happy*7-surprise*7-raise*3+follow*3
    g.moveTo(440,355+foldY)
    g.bezierCurveTo(468,350+foldY,508,359+foldY,522,377+foldY+anger*5)
    g.bezierCurveTo(506,363+foldY,468,352+foldY,440,355+foldY)
    fill(g,linear(g,440,350,522,375,0,'#a43d4019',.54,'#7d3831c1',1,'#ee665e63'))
    g.restore()
  }

  function lips(g,p) {
    const open=unit(p.open||0),form=signed(p.form??.46),asym=signed(p.asym||0)
    const round=unit(p.round||0)*unit(3.4*open)
    const teeth=unit(p.teeth??.6),tongue=unit(p.tongue??.25)
    const wide=(.924+.165*form+.055*open)*(1-.49*round)
    const left=-34,right=34
    const cornerLift=-form*(form>0?14.8:11.9)*(1-.21*open)
    const top=-9.5*open-3.4*round
    const gap=(33+3*round-1.2*form)*open
    const bottom=top+gap
    const yl=mix(cornerLift-2*asym,top+gap*.47,round)
    const yr=mix(cornerLift+5*asym-.4,top+gap*.48,round)
    // Round phonemes converge on vertical corners while a smile opens
    // downwards from a much flatter upper lip. Both contours meet exactly
    // when open=0, even for asymmetrical forms.
    const corner=mix(23,34,round)
    const middle=mix(10.5,17.5,round)
    const topSide=mix(-4.1*form+top*.55,top+gap*.13,round)
    const lowSide=topSide+gap*mix(.58,.73,round)
    const lowCorner=corner+open*(1-round)*(4+3*form)
    g.save()
    g.translate(567.5+asym*2,532)
    g.scale(wide,1)
    bloom(g,0,bottom+4.3,28,9,'#fa747748')
    oval(g,'#fffbf2d9',-8+asym,bottom+5.3,3.4+round,.84,.19)
    const upper=()=>{
      g.moveTo(left,yl)
      g.bezierCurveTo(-corner,topSide,-middle,top,0,top)
      g.bezierCurveTo(middle,top,corner,topSide,right,yr)
    }
    const lower=()=>{
      g.bezierCurveTo(lowCorner,lowSide,middle,bottom,0,bottom)
      g.bezierCurveTo(-middle,bottom,-lowCorner,lowSide,left,yl)
    }
    if(open>.001){
      g.save()
      g.beginPath();upper()
      lower()
      fill(g,linear(g,0,top,0,bottom,0,'#762e3c',.45,'#ac454b',1,'#ed8a83'))
      g.clip()
      const crest=bottom-(.19+.36*tongue)*gap
      const x=tongue*2+asym*2
      oval(g,linear(g,0,crest,0,bottom,0,'#e97977',1,'#ffb2a0'),x,crest+14,25+3*tongue,14)
      oval(g,'#ffb4aa70',x-5,crest+3,5.5,1.3,-.11)
      if(teeth>0){
        const depth=top+teeth*min(9.3,.49*gap)*(1-.95*round)
        g.beginPath();g.moveTo(-39,top-15);g.lineTo(39,top-15);g.lineTo(34,depth-4)
        g.quadraticCurveTo(0,depth+4,-34,depth-4);g.closePath()
        fill(g,linear(g,0,top,0,depth,0,'#ffded7',1,'#fffaf0'))
      }
      fill(g,linear(g,-34,0,34,0,0,'#792c39bb',.43,'#85314200',.57,'#85314200',1,'#792c39c4'),
        'M-35 -26 H35 V35 H-35Z')
      g.restore()
      g.save()
      g.beginPath();g.moveTo(right,yr)
      lower()
      g.lineWidth=1.1
      g.globalAlpha*=unit(open*8)
      g.strokeStyle='#7f3129cb'
      g.stroke()
      g.restore()
    }
    g.beginPath();upper()
    g.strokeStyle=linear(g,-34,0,34,0,0,'#542224',.35,'#8e3f32ab',.5,'#92382d0d',.65,'#8d3429a1',1,'#562124')
    g.lineWidth=1.3
    g.lineCap='round'
    g.stroke()
    const dot=(1-.53*open)*(1-.42*round)
    oval(g,'#592522',left+dot,yl+.4,2*dot,1.2*dot,form*.82)
    oval(g,'#592522',right-dot,yr+.4,2*dot,1.2*dot,-form*.82)
    g.restore()
  }

  // Live pass in 1122 × 1402 portrait units. Do not rasterize here or paint
  // skin behind these curves. The caller supplies each feature's transform.
  window.hisaExpression=function hisaExpression(g,p,part){
    switch(part){
      case 'eyeL': case 'browL': eye(g,p,false,part);break
      case 'eyeR': case 'browR': eye(g,p,true,part);break
      case 'mouth': lips(g,p);break
    }
  }
  window.hisaFeatures=function hisaFeatures(g,p,front,layer){
    g.save()
    if(!layer || layer==='clean') underpaint(g)
    const warmth=unit((p.shy||0)+.23*(p.smile||0))
    if(warmth && (!layer || layer==='blush')){
      g.save()
      g.globalAlpha*=warmth
      bloom(g,463,457,52,32,'#ff646862')
      bloom(g,664,455,52,32,'#ff646862')
      bloom(g,562,480,29,18,'#ff786348')
      g.restore()
    }
    eye(g,p,false,layer)
    eye(g,p,true,layer)
    if(!layer||layer==='mouth') lips(g,p)
    g.restore()
  }
})()
