// ArtMesh construction, in unscaled coordinates of the three supplied key drawings.
// The bind pose lives in body.png space. Portrait vertices keep their original density.
;(()=>{
'use strict'
const fill=(g,d,c)=>{g.fillStyle=c;g.fill(new Path2D(d))}
const line=(g,d,c,w)=>{g.strokeStyle=c;g.lineWidth=w;g.stroke(new Path2D(d))}
const gradient=(g,x,y,u,v,colors)=>{
  const b=g.createLinearGradient(x,y,u,v)
  colors.forEach((c,i)=>b.addColorStop(i/(colors.length-1),c))
  return b
}
const crop=(g,img,d)=>{g.save();g.clip(new Path2D(d),'evenodd');g.drawImage(img,0,0);g.restore()}
const head=`M257 505 C228 467 224 409 261 310 L278 260 C308 135 438 -13 568 28 C593 17 636 25 680 47 C782 99 817 180 845 289 C863 344 897 446 860 507 Q858 573 805 589 Q779 618 740 607 L698 617 Q668 620 637 596 L634 573 C609 590 573 610 567 610 Q559 611 500 576 L500 598 Q480 621 437 611 L396 605 Q351 621 319 590 Q273 579 257 505Z `
const crown='M543 159 Q463 231 455 352 Q424 305 447 260 Q401 343 409 378 L266 477 L215 399 L225 0 H890 V335 L726 367 Q709 225 681 224 Q697 275 669 326 Q688 273 622 220 Q595 190 582 171 Q590 229 637 278 Q551 229 549 187 Q562 245 590 274 Q549 247 543 159Z'
const cheekL='M197 0 H556 Q553 105 514 169 Q417 248 403 377 Q392 415 421 475 Q438 544 509 580 L515 638 H178Z'
const cheekR='M567 0 H913 V642 L623 637 Q661 568 665 542 C675 491 741 415 722 334 Q724 223 590 161Z'
const face='M388 359 Q412 228 538 140 Q720 179 743 365 Q743 466 707 527 L649 566 Q576 609 567 610 Q550 609 478 562 C432 529 385 458 388 359Z'
window.hisaArtwork=function({body,front,turn},bodyOnly=false){
  const nodes=[]
  function piece(id,group,space,box,step,paint,extra={}){
    const [x,y,r,b]=box,c=document.createElement('canvas')
    c.width=r-x;c.height=b-y
    const g=c.getContext('2d')
    g.translate(-x,-y);g.lineJoin=g.lineCap='round'
    paint(g)
    const node={id,group,space,box,step,canvas:c,paint,...extra}
    nodes.push(node)
    return node
  }
  const paint=(src,d)=>g=>crop(g,src,d)
  hisaFeet(piece,body)
  const skirt='M308 686 Q208 849 190 1107 Q193 1112 218 1113 L223 1126 L239 1124 L268 1136 L273 1129 L325 1141 L329 1134 L384 1144 L386 1137 L443 1142 L444 1136 L502 1138 L502 1131 L555 1128 L554 1122 L594 1117 L594 1109 L616 1101 Q579 865 500 686Z'
  for(const [label,start,end] of [['Left',183,330],['Center',327,477],['Right',474,626]]){
    piece('Skirt'+label,'Skirt','skirt',[start,679,end,1152],18,g=>{
      fill(g,skirt,'#27243e')
      g.save();g.clip(new Path2D(skirt))
      g.clip(new Path2D('M285 715 Q406 743 517 714 L650 1160 L150 1160Z'))
      g.drawImage(body,0,0);g.restore()
    })
  }
  for(const s of [-1,1]){
    const l=s<0,k=l?'R':'L'
    const items=['upper','lower','palm','little','ring','middle','index','thumb']
    for(const [i,id] of items.entries()){
      const b=l?[[207,543,296,698],[157,600,287,909],[114,831,214,1030]]:[[500,543,593,698],[514,600,649,909],[580,831,690,1030]]
      piece(k+'_'+id,'Arm'+k,'arm',b[Math.min(i,2)],i>1?44:52,g=>hisaArm(g,{},body,s,id),{s,bone:i})
    }
    piece('Sleeve'+k,'Sleeve'+k,'sleeve',l?[181,368,316,592]:[487,368,617,592],23,g=>{
      const d=l?'M238 391 Q251 378 289 426 L306 489 L294 585 C257 581 222 574 189 559 Q201 522 211 485 Q227 405 238 391Z':
        'M557 390 C574 403 576 451 588 494 Q601 534 607 558 Q564 581 507 583 L493 477 Q527 414 557 390Z'
      fill(g,d,'#f3dce0')
      g.save();g.clip(new Path2D(d));g.drawImage(body,0,0);g.restore()
      g.save();g.clip(new Path2D(d))
      fill(g,l?'M238 391 L312 380 L320 527 Q282 443 238 391':'M559 388 L490 390 L489 524 Q520 426 559 388','#f4dfe1')
      g.restore()
    },{s})
  }
  // Hidden shoulder and neck extensions stay inside the collar when the head leans.
  piece('ShoulderBase','Uniform','torso',[199,348,918,1140],52,g=>{
    const d='M261 746 Q218 778 213 844 Q261 859 319 965 L350 1050 H769 Q802 907 916 844 Q892 739 843 733 L700 688 H409Z'
    fill(g,d,gradient(g,240,750,880,945,['#ffebdf','#fff4ec','#f4dfe2','#f6e8e6']))
    line(g,'M262 745 Q240 761 229 799 M850 733 Q881 740 899 784','#8d5451',2)
  })
  piece('Blouse','Uniform','torso',[281,702,839,1386],29,g=>{
    const d='M306 1362 L325 1285 Q329 1263 348 1245 Q293 974 343 805 L534 729 L783 809 Q841 996 780 1240 Q787 1271 807 1364 Q565 1393 306 1362Z'
    crop(g,front,d)
    // Underpaint the moving ribbon, restoring the hem even in a strong gust.
    g.save();g.clip(new Path2D(d))
    fill(g,'M521 943 L612 948 C667 1078 669 1232 634 1364 L473 1364 C469 1161 490 1046 521 943',gradient(g,486,944,622,1355,['#e6c3ca','#fff1ec','#fce7e8','#fae5e4']))
    fill(g,'M475 1120 L532 1042 L493 1179 L457 1210Z','#e9c5cf')
    line(g,'M471 1333 Q570 1340 640 1334','#b78a8f',1.5)
    fill(g,'M348 1263 Q492 1306 594 1241 L783 1253 L805 1362 Q571 1392 307 1362Z',gradient(g,325,1341,787,1226,['#ffe8d6','#f8dfdc','#f6deda','#e8c9d0']))
    line(g,'M317 1316 Q548 1356 792 1315','#ae8188',1.65)
    line(g,'M312 1361 Q571 1394 804 1363','#8b5859',1.65)
    g.restore()
  })
  if(bodyOnly){
    // The live neck is drawn with the portrait. Continue the back of the
    // collar under its moving sides and keep the insert tucked under both flaps.
    piece('CollarLining','Uniform','torso',[447,632,690,948],16,g=>{
      fill(g,'M459 663 Q472 647 490 647 L646 647 Q663 647 677 662 L656 707 L478 707Z',
        gradient(g,471,643,486,692,['#39374e','#252338','#1c1e31']))
      line(g,'M472 647 H661','#412c40',2.1)
      fill(g,'M481 707 L649 707 L577 937 L557 937Z',
        gradient(g,523,748,569,869,['#fff6ef','#f7e5e5','#edcfda']))
    })
  }else piece('Neck','Skin','neck',[449,451,688,947],20,g=>{
    const d='M503 491 L635 491 Q620 658 658 681 L672 722 L632 758 L506 757 L466 723 L491 672 Q517 634 503 491Z'
    fill(g,d,gradient(g,537,558,540,722,['#bc715f','#f1a997','#ffd5bc']))
    crop(g,front,'M502 580 Q552 610 566 611 Q593 605 634 577 Q626 673 657 690 L645 731 L632 755 Q575 727 506 755 L479 686 Q512 681 502 580Z')
    fill(g,'M504 538 L633 541 L633 603 Q610 625 568 640 Q532 624 504 599Z',gradient(g,524,546,540,637,['#9b584c','#ac6255','#c88371']))
    fill(g,'M501 758 Q565 721 636 757 L578 936 L556 934Z',gradient(g,533,756,589,846,['#fff1e9','#f7e5e5','#edcfda']))
    line(g,'M502 755 Q568 725 633 755','#8b5748',1.7)
    line(g,'M502 563 Q509 653 492 675 M634 570 Q629 651 643 674','#95514d',1.8)
  })
  piece('SailorCollar','Uniform','torso',[224,634,905,979],22,g=>{
    const d='M241 751 Q252 726 347 703 Q422 684 472 647 L503 647 L479 685 Q546 853 568 948 Q606 805 658 685 L634 647 L661 647 Q726 695 866 735 Q883 741 890 766 C850 722 834 839 715 934 Q628 946 587 963 L545 968 Q503 947 423 929 Q334 852 277 765 Q249 732 241 751Z'
    g.save();g.clip(new Path2D(d))
    fill(g,d,'#37406b')
    for(const flip of [false,true]){
      g.save()
      if(flip){g.translate(1136,0);g.scale(-1,1)}
      g.beginPath();g.rect(210,625,359,363);g.clip()
      const flap='M234 746 Q450 680 474 632 L512 631 L500 692 L574 953 Q453 865 398 860 Q291 826 234 746'
      fill(g,'M212 629 H576 V968 H212Z',gradient(g,361,810,502,961,['#22263e','#465f97','#2f406e']))
      fill(g,'M381 862 Q450 902 491 901 Q545 914 568 957 Q528 923 496 929 Q438 922 381 862','#263152')
      fill(g,'M401 889 Q462 922 525 934 L450 929Z','#5772a3')
      fill(g,'M426 910 Q476 946 508 930 Q537 938 561 962 L475 947Z','#455f93')
      fill(g,flap,gradient(g,325,665,533,882,['#4a4564','#2f304c','#393855','#484766']))
      fill(g,'M464 646 L509 639 L488 678 Q442 719 464 646','#27263e')
      line(g,'M255 757 Q312 831 411 859 C480 878 542 895 568 950','#201d32',3)
      g.clip(new Path2D(flap))
      line(g,'M315 692 C397 803 465 796 507 825 Q548 846 577 882','#fff0e9',10)
      line(g,'M282 708 C378 820 449 815 502 846 Q542 866 577 915','#f8e1e5',10)
      g.restore()
    }
    g.restore();line(g,d,'#412c40',2.1)
  })
  piece('Scarf','Uniform','scarf',[480,978,662,1366],21,paint(front,'M539 994 Q500 1104 494 1186 Q495 1268 521 1353 L570 1242 Q583 1309 628 1361 Q652 1208 641 1123 Q622 1035 598 993Z'))
  piece('Knot','Uniform','torso',[519,934,617,1016],27,paint(front,'M527 958 Q566 936 608 958 L603 1005 Q571 985 535 1005Z'))
  if(bodyOnly)return nodes
  // Only the native file exporter needs the texture-based head.
  function headpiece(id,d,box,step){
    piece(id,'Head','head',box,step,g=>{
      g.save()
      g.clip(new Path2D(head+` M258 494 C237 450 243 382 273 310 Q253 373 264 427 Q253 469 258 494Z
       M270 483 Q272 545 307 568 Q282 549 270 483Z
       M329 581 Q351 616 374 604 Q345 596 329 581Z M456 612 Q480 616 494 598 Q475 610 456 612Z M753 605 Q780 615 797 586 Q778 602 753 605Z M807 585 Q846 575 850 535 Q835 571 807 585Z M832 544 Q855 523 847 474 Q844 522 832 544Z M860 494 Q889 447 849 345 Q858 425 860 494Z`),'evenodd')
      if(d)g.clip(new Path2D(d))
      g.drawImage(front,0,0)
      hisaFeatures(g,{form:.46,pupil:1},front,'clean')
      g.restore()
    })
  }
  headpiece('BobR',cheekL,[222,17,560,627],17)
  headpiece('BobL',cheekR,[562,15,892,628],17)
  headpiece('Skin',face,[369,130,761,620],14)
  headpiece('Bangs',crown,[224,9,884,486],15)
  for (const s of [-1,1]){
    const l=s<0,k=l?'R':'L'
    piece('Tail'+k,'Hair','tail',l?[289,590,508,944]:[618,591,825,940],14,g=>{
      // Trace the exact visible locks between the band, shoulder and sailor stripes.
      const left=`M391 619 Q414 606 438 619 C450 646 451 681 440 705 Q435 728 427 743
      Q442 780 464 798 Q448 793 441 776 C467 817 484 893 421 928 C463 867 422 837 388 828
      Q352 804 355 734 Q330 811 384 845 Q312 799 346 706 Q360 671 391 624Z`
      const right=`M696 618 Q717 605 737 618 Q751 650 763 675 C792 733 783 758 742 790
      Q669 826 683 882 Q691 905 710 914 Q676 903 675 871 Q676 904 700 925
      Q650 898 655 844 Q645 867 648 898 Q635 863 650 825 C664 774 702 754 698 728
      Q689 680 696 618Z`
      crop(g,front,l?left:right)
      if(l){
        line(g,'M440 629 C460 668 490 740 435 769 M390 633 C327 702 262 691 322 776 M379 651 C338 710 289 827 391 851 M451 795 C479 830 498 875 460 884','#9d4546',1.6)
        line(g,'M390 634 C327 703 272 684 323 774 M380 653 C334 731 306 795 341 829','#ffb688',1.66)
        line(g,'M441 641 Q486 735 438 768','#df6862',4.4)
        line(g,'M449 790 C498 853 459 878 454 908 M410 830 C436 862 435 882 420 902','#a24947',1.25)
      }else{
        line(g,'M738 631 C768 683 846 711 795 780 M741 638 C789 697 822 813 716 840 M696 632 Q648 725 691 750 M682 760 Q606 841 642 868','#a54445',2)
        line(g,'M744 644 C789 709 814 804 721 837 M696 633 Q659 730 691 749 M678 769 Q619 829 642 862','#e17971',3)
      }
    },{s})
    piece('Band'+k,'Hair','tail',l?[381,587,454,640]:[681,589,749,641],13,paint(front,l?'M390 615 Q410 584 442 610 L442 629 Q415 606 391 626Z':'M691 616 Q718 589 741 614 L741 630 Q716 608 692 633Z'),{s})
  }
  // A single dynamic pass for the studio. The file exporter also requests
  // individual lashes, irises, mouth keyforms etc. from the same painter.
  const faceBounds=[375,278,750,584]
  piece('Expression','Expression','head',faceBounds,12,()=>{},{dynamic:true,webOnly:true})
  return nodes
}
})()
