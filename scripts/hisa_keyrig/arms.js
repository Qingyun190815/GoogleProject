// Takei Hisa • front key art, 809 x 1944. All coordinates are in the source
// canvas, including the hidden overlap at each hinge. No scaling of the limbs.
;(() => {
  'use strict'
  const deg = Math.PI / 180
  const unit = v => Math.max(0, Math.min(1, v || 0))
  const signed = v => Math.max(-1, Math.min(1, v || 0))
  const names = ['little', 'ring', 'middle', 'index', 'thumb']
  const bones = {
    '-1': {
      shoulder:[269,420], elbow:[247,650], wrist:[183.5,870],
      fingers:[[131,985],[146,985],[157,976],[164,957],[179,952]],
      cuff:'M226.9 575 L227.8 558 Q228 551 236 552 L284 561 Q290 563 287 574 L283 588Z',
      // The upper cap lies inside the cuff; the other caps lie under the bend.
      upper:`M226.4 569 Q254 578 285 582 C280 607 276.3 628 274 650
             C274 665 262 677 247 677 C232 677 220 665 220 650
             C225.5 628 225.6 607 226.4 569Z`,
      lower:`M220 650 C224 635 232 623 247 623 C262 623 274 635 274 650
             C274 678 267.3 707 256 735 C243.9 767 227 798 215 830
             C210.2 843 203.1 857 200.8 870 C200.8 879.5 193 887 183.5 887
             C174 887 166.1 879.5 166.1 870
             C180.1 826.7 190.7 783.3 196.1 740 C199.9 710 207.7 680 220 650Z`,
      palm:`M166.1 870 C169.4 860.5 174 853 183.5 853 C193 853 200.8 860.5 200.8 870
            C196.8 890 204.4 910 192 930 Q188 937 186 955 L171.7 955
            Q174 945 174 935 Q170 941 167 946 Q167 953 168.5 960
            L160 960 Q160 972 163.5 979 L151.6 979 Q152 983 153 987
            L139.7 987 L138.3 981 L137 988 L125.5 988 L124.5 970
            L133.5 941 Q134 934 134 930 C145.9 910 157 890 166.1 870Z`,
      little:`M125 984 Q131 978 137.6 984 C135 993 139 1008 128 1013.5
              Q125 1015 125.5 1010Z`,
      ring:`M139 983 Q145 978 152 983 C153 996 167 1009 158.5 1021
            Q154.5 1024 153 1018 C151 1008 143 1002 139 983Z`,
      middle:`M151 975 Q156 968 162 975 Q165 984 172 989
              C178 994 179 1005 174 1002.7 Q169 996 164.5 993.6
              Q157 988 151 975Z`,
      index:`M159.5 956 Q164 953 168 956 Q168 963 173 966
             Q177 980 171 976 Q167 974 160 965Z`,
      thumb:`M172.4 952 Q179 946 186 952 Q185 970 180 981
             Q175 984 172 975 Q170 965 172.4 952Z`
    },
    '1': {
      shoulder:[530,420], elbow:[551.5,650], wrist:[615.5,870],
      fingers:[[668,985],[653,985],[642,976],[635,957],[620,952]],
      cuff:'M516 587 L512 571 Q511 565 518 563 L561 552 Q568 551 569 558 L569 575Z',
      upper:`M514 582 Q544 579 569.5 568 C571 607 571.5 628 577 650
             C577 664 565.5 675.5 551.5 675.5 C537.5 675.5 526 664 526 650
             C521.8 628 519.1 607 514 582Z`,
      lower:`M526 650 C526 636 537.5 624.5 551.5 624.5 C565.5 624.5 573 636 577 650
             C590.9 680 596.4 710 602 740 C608.4 783 618.4 827 632.9 870
             C632.9 879.7 625.2 887.5 615.5 887.5 C605.8 887.5 598 879.7 598 870
             C594.7 857 590 843 585.1 830
             C572.6 798 558.4 767 545.1 735 C534.3 707 526 678 526 650Z`,
      palm:`M598 870 C598 860.3 605.8 852.5 615.5 852.5 C625.2 852.5 629.2 860.3 632.9 870
            C641.4 890 652.6 910 663 930
            Q662 937 674 968 L674.5 988 L663 988 L661 979
            L658.5 988 L645 988 L647 979 L635 979 Q640 970 639.5 960
            L630 960 Q631 951 630 944 L624 934 Q624 943 626.5 955
            L612 955 Q610 935 606 930 C595 910 598.5 890 598 870Z`,
      little:`M662 984 Q668 977 674 984 L675.5 1011 Q667 1015 664 999Z`,
      ring:`M646 983 Q653 978 660 983 Q657 995 652 1002 Q648 1008 646 1019
            Q645 1023 641 1019 Q636 1014 641 1000 Q645 993 646 983Z`,
      middle:`M636.5 975 Q642 970 648 975 Q644 990 637 995
              Q631 998 628 1003 Q624 1006 624 1000
              Q624 993 632 986Z`,
      index:`M630.5 956 Q635 951 639.5 956 L639.5 966 Q632 977 626 977
             Q622 977 625 967 Q629 965 630.5 956Z`,
      thumb:`M612 952 Q619 946 626 952 Q629 978 621 982
             Q616 984 612 952Z`
    }
  }
  for (const b of Object.values(bones)) {
    for (const key of ['cuff', 'upper', 'lower', 'palm', ...names]) b[key] = new Path2D(b[key])
  }

  // Lift and bend are joint axes for the native exporter. In the room only
  // wrist rotation, finger curl and gentle shoulder inertia are active.
  function pose(p,side) {
    const b = bones[side], suffix = side < 0 ? 'R' : 'L'
    const lift = unit(p['arm'+suffix]), bend = unit(p['flex'+suffix])
    const wrist = signed(p['wrist'+suffix])
    const lag = signed((p.hair?.['arm'+suffix] || 0)/11)
    const upper = -side*deg*(69*lift + 1.6*lag)
    const lower = -side*deg*(100*bend - 10*lift + 3*lag)
    const hand = deg*(33*wrist - 6*side*lag)
    const spread = .28*lift
    const curl = .22*bend + .24*wrist + .12*lag
    const digits = [
      5*spread + 9*curl, -3*spread + 11*curl, -8*spread + 9*curl,
      6*spread + 7*curl, -14*spread + 6*curl
    ].map((v,i)=>-side*deg*(v+10*signed(p[names[i]+suffix])))
    return {shoulder:b.shoulder, elbow:b.elbow, wrist:b.wrist, upper, lower, hand, digits}
  }

  function pivot(g,[x,y],angle) {
    if (!angle) return
    g.translate(x,y)
    g.rotate(angle)
    g.translate(-x,-y)
  }
  function texture(g,body,path) {
    g.save()
    g.clip(path)
    g.drawImage(body,0,0)
    g.restore()
  }
  // The named passes are also usable as isolated layers for authoring.
  function hisaArm(g,p,body,side,part='all') {
    const b=bones[side], a=pose(p,side)
    const all=part==='all', wholeHand=all || part==='hand'
    g.save()
    pivot(g,b.shoulder,a.upper)
    if (all || part==='upper') {
      // The cuff sways separately. Extend its shadow on the upper arm so
      // the skin remains continuous at the extremes of the secondary swing.
      const shade=g.createLinearGradient(b.shoulder[0]+side*42,565,b.shoulder[0]-side*16,565)
      shade.addColorStop(0,side<0?'#e59a86':'#d39387')
      shade.addColorStop(1,side<0?'#d2897c':'#c9837b')
      g.fillStyle=shade
      g.fill(b.cuff)
      texture(g,body,b.upper)
    }
    pivot(g,b.elbow,a.lower)
    if (all || part==='lower') texture(g,body,b.lower)
    pivot(g,b.wrist,a.hand)
    if (wholeHand || part==='palm') texture(g,body,b.palm)
    for(let i=0;i<names.length;i++){
      if(!wholeHand && part!==names[i]) continue
      g.save()
      pivot(g,b.fingers[i],a.digits[i])
      texture(g,body,b[names[i]])
      g.restore()
    }
    g.restore()
    return a
  }
  window.hisaArm=Object.assign(hisaArm,{pose,bones})
})()
