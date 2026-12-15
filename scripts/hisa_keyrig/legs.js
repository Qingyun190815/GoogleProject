// Hisa, 809 x 1944 full-length key. The two silhouettes are intentionally
// asymmetric. In particular the lit edge and both ankle widths differ.
;(() => {
  'use strict'
  const right = {
    s:-1,k:'R',box:[257,1020,391,1810],foot:[264,1713,373,1870],
    leg:`M272 1145
      C279.7 1183 288.8 1222 289 1260
      C288.5 1307 269.4 1353 271 1400
      C274.8 1457 284.2 1513 292 1570
      C295.8 1607 301.4 1643 303 1680
      C303.7 1698 294.6 1717 299 1735
      L297.5 1744 L303 1772 H350 L356 1744 L355 1735
      C361.1 1717 349.8 1698 350 1680
      C346.5 1660 348.6 1640 348 1620
      C349.2 1550 360.4 1480 366 1410
      C365.6 1387 363.2 1363 364 1340
      C361.9 1310 376.4 1280 377 1250
      C375.2 1215 376.2 1180 380 1145
      Q383 1102 386 1033 H264 Q265 1110 272 1145Z`,
    shade:[272,380,'#854f40','#443435','#3d3032','#362b30'],
    shoe:`M298 1737 Q302 1739 311 1733
      Q333 1723 349 1744 L355 1737 Q361 1745 364 1770 L363 1781
      Q368 1800 365.5 1811 Q361 1819 362 1827
      C367 1849 361 1866 320 1865.7
      C295 1865.7 272 1862 275 1843 L277 1819 Q295 1736 298 1737Z`
  }
  const left = {
    s:1,k:'L',box:[414,1020,557,1810],foot:[441,1713,557,1870],
    leg:`M423 1145
      C427 1180 427.1 1215 427 1250
      C429.2 1280 443.4 1310 442 1340
      C442.7 1363 439.2 1387 441 1410
      C447.2 1480 458.8 1550 460 1620
      C460.4 1640 461.1 1660 460 1680
      C459.2 1698 450 1717 455 1735
      L453 1746 L461 1772 H507 L513 1747 L511 1735
      C514.5 1717 505.9 1698 505 1680
      C505.1 1643 510.8 1607 515 1570
      C521 1513 533.5 1457 534 1400
      C536.1 1353 515.8 1307 515 1260
      C513.5 1222 522.2 1183 530 1145
      Q539 1100 542 1033 H417 Q418 1103 423 1145Z`,
    shade:[423,530,'#3d2d2f','#342b2d','#3e3133','#392e33'],
    shoe:`M455 1736 L461 1748 Q470 1728 490 1730
      Q506 1732 511 1747 L512 1738
      Q519 1754 522.5 1770 Q531 1804 535.5 1827
      C539 1844 543 1866 494 1865.7
      C463 1865.7 443 1856 452 1820
      L447 1811 Q446 1791 449 1781 Q446 1758 455 1736Z`
  }
  window.hisaFeet=function(piece,body) {
    for(const {s,k,box,foot,leg,shade,shoe} of [right,left]){
      piece('Leg'+k,'Legs','legs',box,36,g=>{
        const [x0,x1,a,b,c,d]=shade
        const under=g.createLinearGradient(x0,0,x1,0)
        under.addColorStop(0,a);under.addColorStop(.12,b)
        under.addColorStop(.65,c);under.addColorStop(1,d)
        // Continuous dark fabric extends 110 px under the pleats. Keeping
        // skirt pixels off the stockings avoids a second hem as they sway.
        g.save()
        g.clip(new Path2D(leg))
        g.fillStyle=under
        g.fillRect(250,1032,306,742)
        g.drawImage(body,250,1145,306,605,250,1145,306,605)
        g.restore()
      },{s})
      piece('Loafer'+k,'Legs','shoes',foot,28,g=>{
        g.save()
        g.clip(new Path2D(shoe))
        g.drawImage(body,0,0)
        g.restore()
      },{s})
    }
  }
})()
