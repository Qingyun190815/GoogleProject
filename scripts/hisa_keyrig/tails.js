// Front portrait, 1122 × 1402. Control points follow the same two-link projection
// as the ties, so the silk bands, highlights and wisps have no raster boundary.
;(()=>{
'use strict'
window.hisaTails=function(g,p,project,curve){
  const light=Math.min(1,Math.max(-1,(p.light||0)*.52-(p.yaw||0)*.43+(p.roll||0)*.18))
  const lift=2.9*(p.pitch||0)-3*light
  g.save()
  g.lineJoin=g.lineCap='round'
  for(const s of [-1,1]){
    // Fine flyaways trail the main curl slightly. This secondary bend tends
    // to zero at the elastic, even if the head changes direction abruptly.
    const k=s<0?'R':'L', h=p.hair||{}
    const lag=(h['tailTip'+k]||0)*.22-(h['back'+k]||0)*.29+(h['side'+k]||0)*.12
    let wisp=0
    const point=(x,y)=>{
      const t=Math.min(1,Math.max(0,(y-622)/200))
      return project(s,x+wisp*lag*t*t*(3-2*t),y)
    }
    // Keep ink in the projected world system, independent of output zoom.
    const root=s<0?416:716
    const [ax,ay]=point(root-8,615),[bx,by]=point(root+8,615)
    const unit=Math.hypot(bx-ax,by-ay)/16
    function grad(x,y,u,v,...stops){
      const ramp=g.createLinearGradient(...point(x,y),...point(u,v))
      stops.forEach((c,i)=>ramp.addColorStop(i/(stops.length-1),c))
      return ramp
    }
    function paint(d,color,line,width=1,dx=0,dy=0){
      const path=curve(d,dx||dy?(x,y)=>point(x+dx,y+dy):point)
      if(color){g.fillStyle=color;g.fill(path)}
      if(line){g.lineWidth=width*unit;g.strokeStyle=line;g.stroke(path)}
      return path
    }
    function shine(d,color){
      paint(d,color,null,0,light*(s<0?3:4),lift)
    }
    const wine='#72272e',sienna='#9e383b'
    // Keep the small contact shade under the lower curl, clear of neck and room.
    const contact=s<0?
      'M372 688 C321 815 414 806 434 857 Q449 913 412 927 C482 922 463 816 435 769 Q403 740 401 693Z':
      'M716 709 C675 772 630 793 655 878 Q674 928 709 928 C675 916 671 869 691 834 Q741 791 759 759 L751 706Z'
    paint(contact,grad(root,721,root,914,'#36172e00','#38183248','#18072a3b'),null,0,4+2*light,6)
    if(s<0){
      const rim=grad(349,646,380,842,'#fffbcb','#ffeab0','#ff956e','#d54e4a')
      const border=grad(343,660,461,711,'#db7647','#ac443b','#702633')
      const fire=grad(327,657,343,778,'#ffab67','#fff5bf','#f68769','#d25451')
      // Window-lit loose strands behind the lock.
      wisp=.95
      paint('M399 621 C370 665 294 657 300 748 Q302 767 315 777 Q301 765 300 744 C297 661 372 667 399 621Z',fire,'#c15a3a',.62)
      paint('M398 626 C376 665 332 680 315 719 Q292 776 329 780 Q294 775 317 718 C334 681 378 665 398 626Z',fire)
      paint('M406 615 C375 642 312 721 333 756 Q338 768 349 771 C329 749 358 690 377 671 L413 630Z',grad(347,672,378,692,'#ffdda0','#ee7564','#b04646'),border,.95)
      paint('M394 623 C374 654 326 699 329 747 Q331 691 394 623Z','#fff9d6')
      paint('M427 620 Q438 616 445 638 C470 693 478 737 453 765 Q434 785 412 777 Q461 778 465 724 Q465 745 443 764 L429 762 Q463 752 459 722 Q458 697 444 671 Q457 731 428 744 Q460 709 427 620Z',grad(455,639,448,769,'#b5464d','#f37a75','#bd4751','#f38178'),wine,.87)
      paint('M446 644 Q461 676 466 714 Q464 693 446 644Z','#f5877c')
      wisp=0
      paint('M408 624 Q426 602 439 632 C453 664 442 712 421 753 L407 759 L384 676Z',grad(423,630,444,744,'#b4474d','#f07c78','#d65b60','#b44b54'),wine,1.13)
      paint('M435 637 Q447 685 416 725 Q425 706 435 637Z','#a64048')
      paint('M428 619 Q442 682 415 727 Q453 688 428 619Z','#963b45aa')
      paint('M434 648 C439 670 430 703 413 726 C433 692 429 684 434 648Z','#ffb49a72')
      // Tip flicks and flyaways tucked underneath the central curl.
      wisp=.62
      paint('M422 744 C454 784 486 807 502 801 C479 808 453 787 421 769Z','#f58977',sienna,.76)
      paint('M421 754 C490 810 498 881 458 881 C492 881 472 804 430 787Z',grad(482,769,466,874,'#ee8079','#d76160','#ed7973'),wine,.84)
      paint('M441 777 Q483 821 479 857 Q480 817 441 777Z','#f3917e91')
      paint('M419 795 C454 852 441 913 402 909 Q439 906 432 847Z','#ee776e',wine,.68)
      wisp=0
      // Heavy sweep with a hollow between the rim strand and the underside.
      const sweep=paint('M400 616 C381 648 328 710 336 794 C340 840 378 864 407 849 C378 861 334 833 353 737 C343 827 412 815 434 858 C449 904 429 932 406 928 C451 934 487 848 445 783 C403 728 411 660 422 614Z',
        grad(410,616,390,920,'#ad454d','#fc9681','#ff9781','#f88678','#e06b6b','#e26b6c','#f27b72'),border,1.24)
      g.save();g.clip(sweep)
      paint('M411 615 C349 723 392 770 431 807 C462 846 445 915 416 932 Q458 891 429 833 C405 781 337 760 411 615Z','#aa40445e')
      paint('M409 621 C365 671 384 730 411 753 C430 773 464 803 472 869 L459 895 Q465 822 416 762 Q361 703 409 621Z','#93383d77')
      paint('M408 623 Q392 662 406 711 Q376 668 408 623Z','#ae454cc9')
      paint('M369 690 Q340 748 375 806 Q344 782 352 732 Q341 817 370 849 Q346 839 341 816 L334 811 L333 731Z',rim)
      paint('M391 666 C332 781 383 818 410 832 C354 806 340 768 391 666Z','#fdc39c')
      paint('M372 703 Q352 766 398 802 Q441 840 443 900 C435 844 407 838 377 797 Q342 748 372 703Z','#a33d42a0')
      paint('M371 704 Q353 764 393 800 Q430 826 437 872 L406 839 Q345 788 371 704Z','#ad444632')
      paint('M367 700 Q353 763 392 796 Q432 825 434 858 C428 826 348 787 367 700Z','#92333694')
      paint('M398 637 Q381 687 414 723 Q372 684 398 637Z','#ffb0958a')
      paint('M393 731 C420 773 466 808 454 897 Q456 850 438 814 Q405 755 393 731Z','#ffaf9742')
      paint('M372 750 Q419 798 437 855 Q425 800 372 750Z','#9d363965')
      paint('M364 725 C361 784 421 795 435 857 C413 800 361 796 364 725Z','#7f2b3275')
      paint('M383 651 C348 715 314 817 374 845 Q306 831 337 710Z',rim)
      paint('M375 663 C346 709 329 799 350 825 Q328 805 362 695Z','#fff7c6b1')
      g.globalAlpha*=.92+.07*light
      shine('M369 689 Q365 722 378 740 Q373 703 385 711 L390 716 L388 702 L396 718 L394 703 L402 719 L400 706 L410 717 L403 698 L405 707 L396 692 L399 709 L392 694 L393 706 L388 694 L388 706 L381 704 Q378 692 382 674 L374 703 L374 692 L368 711Z',grad(372,691,408,719,'#fff0bd','#ffe5b7','#ffcf9e'))
      shine('M368 670 Q364 733 394 762 Q358 729 368 670Z','#fff6bccc')
      shine('M371 730 Q381 755 405 773 L386 751 L390 760Z','#ffdcb190')
      shine('M389 702 Q381 689 388 660 Q381 677 389 702Z M403 729 L416 745 L412 738Z','#ffefc5ad')
      g.restore()
      paint('M414 613 C392 686 413 733 454 776 C426 752 388 723 394 653Z',grad(399,614,409,754,'#bc4d51','#ee7573','#fa9081','#f78b7e'))
      paint('M414 613 C402 636 386 699 432 754 Q445 771 460 781 Q392 714 414 613Z','#96373eae')
      paint('M408 614 Q390 657 400 687 Q392 636 408 614Z','#a23f44')
      paint('M416 615 Q409 645 413 679 L425 642 L416 686 Q441 645 425 621Z','#ac424641')
      paint('M375 728 C395 767 412 782 425 819 Q413 781 375 728Z','#98383b91')
      paint('M360 753 Q362 817 395 841 Q367 817 360 753Z','#d25f57',wine,.37)
    }else{
      const border=grad(684,653,739,819,'#772c34','#963c40','#672536','#87333d')
      const outer=grad(713,628,701,899,'#b44552','#ec7170','#f5857c','#e97070','#e16c6d')
      // Thin outside loop. The lower part of its arc recedes behind the tie.
      wisp=.93
      paint('M731 619 C749 658 787 666 807 718 C825 763 797 794 759 784 C809 792 822 761 804 721 C784 681 757 671 731 640Z',outer,wine,1)
      paint('M748 647 Q783 675 803 708 Q776 672 748 647Z','#ffc3a786')
      paint('M762 677 C798 740 785 816 723 816 Q784 806 762 677Z','#8c3645b0')
      wisp=.3
      paint('M714 631 C699 637 653 735 693 766 L700 750 C662 718 717 654 714 631Z','#e97072',border,1.04)
      paint('M692 676 Q650 774 704 764 Q648 781 692 676Z','#f4847a',wine,.56)
      wisp=0
      paint('M699 625 C677 688 740 801 697 826 Q786 787 763 696 C750 655 735 627 731 618Z',grad(698,614,738,803,'#ac3f4b','#f9817e','#c8595a','#a44b53','#84343e'),border,1.32)
      paint('M699 666 Q686 726 701 745 Q697 708 699 666Z','#93313f')
      paint('M706 630 Q689 670 707 706 L716 670 L712 639 L717 671 L728 642 L715 619Z','#fc8e83a8')
      paint('M720 620 C739 680 703 744 680 763 Q742 714 720 620Z','#8a30409a')
      paint('M740 640 C788 725 783 796 703 804 Q783 800 740 640Z','#8d3441')
      wisp=.43
      paint('M729 623 Q777 679 784 741 C796 806 760 846 709 835 C767 841 792 782 764 713Z',outer,wine,1.02)
      paint('M749 662 C785 699 792 785 769 806 Q791 756 749 662Z','#ffa18a78')
      paint('M763 688 C789 759 752 804 709 805 C753 797 779 752 763 688Z','#f07872',wine,.72)
      paint('M668 814 C683 887 703 912 728 907 Q682 917 670 838Z','#da6365',wine,.96)
      // Inside kick, then the broad ribbon which rolls over it.
      paint('M669 832 C680 886 695 913 728 907 C701 911 683 887 672 833Z','#e4736c')
      wisp=0
      const sweep=paint('M708 620 C728 685 696 724 669 756 C641 789 616 811 635 871 C620 826 642 797 675 781 C636 832 624 918 668 922 C637 916 634 888 653 846 C644 892 677 930 711 928 C686 925 670 894 683 854 C705 789 775 800 767 723 C761 670 739 634 729 618Z',outer,border,1.2)
      g.save();g.clip(sweep)
      paint('M703 611 Q736 684 678 746 Q744 684 719 606Z','#9739429e')
      paint('M730 624 C774 712 703 752 678 779 Q630 822 643 867 Q640 804 681 777 C725 749 807 702 730 624Z','#a9474e')
      paint('M708 615 Q756 651 678 774 Q793 718 726 615Z','#ff948442')
      paint('M739 641 Q778 700 695 771 C757 696 742 673 739 641Z','#8d3043a8')
      paint('M734 645 Q725 723 650 782 Q717 741 734 645Z','#ffac9266')
      paint('M755 682 C775 765 672 780 676 861 Q678 830 737 795 Q805 750 755 682Z','#a4404ca1')
      paint('M767 722 Q764 768 704 805 Q763 766 767 722Z','#93353eb0')
      paint('M724 733 C708 762 670 781 663 819 Q674 788 724 733Z','#9a314062')
      paint('M712 785 Q685 805 681 842 Q709 795 745 786 L703 819 L676 858 Q676 834 712 785Z','#8a324272')
      paint('M680 767 C650 800 623 825 635 862 C624 811 653 792 680 767Z','#8d3242ad')
      paint('M681 780 Q645 815 650 880 Q653 812 681 780Z','#99364491')
      paint('M709 757 C675 802 670 842 682 898 Q662 824 709 757Z','#aa414c')
      paint('M754 638 C745 753 651 793 678 890 Q662 840 715 758 C737 723 756 694 754 638Z','#ffab8d56')
      paint('M719 622 C738 659 681 755 640 793 Q690 751 711 712 Q729 673 719 622Z','#ffbe9f69')
      paint('M662 804 Q644 852 664 894 Q644 860 662 804Z','#ffa58d50')
      paint('M667 811 C673 856 661 920 703 929 Q655 914 667 811Z','#ff997f44')
      g.globalAlpha*=.84+.12*light
      shine('M649 784 L674 753 L671 760 L680 747 L676 757 L695 739 L690 751 L704 736 L698 746 L702 743 L683 761 L688 753 L674 765 L676 761Z','#ffd4a98f')
      shine('M696 766 L713 751 L710 757 L719 750 L709 763 L711 759 L702 769 L705 760Z','#ffe1bd72')
      shine('M720 686 L716 706 L723 693 L709 719 L712 709Z M652 809 L662 802 L656 814 L674 795 L662 815 L663 809 L648 826Z','#ffd7b167')
      shine('M676 793 L694 774 L687 786 L704 766 L694 783 L697 775Z','#ffecce65')
      g.restore()
      paint('M672 784 C633 808 634 836 644 853 Q631 816 672 784Z','#b14550b0')
      paint('M684 832 Q676 866 692 885 Q681 867 684 832Z','#a9424b',wine,.33)
      paint('M705 624 Q693 634 692 647 Q694 632 700 623Z','#be4e54')
    }

    // Two overlapping wraps with separate top edge and contact shadow.
    const l=s<0
    const band=grad(root-25,609,root+25,611,l?'#f28154':'#621525','#972232','#b82537','#831624','#531321')
    const gloss=grad(root-20,609,root+18,614,l?'#ffe3a7':'#b43540','#f15b5a','#bb3241','#7a1c2f')
    paint(l?'M392 617 C383 597 430 590 441 611 Q444 615 440 622 Q416 600 392 617Z':
            'M692 624 C680 600 730 595 740 613 Q743 619 738 625 Q718 601 692 624Z',band,'#491222',1.43)
    paint(l?'M394 608 Q408 592 431 605 Q408 596 394 612Z':
            'M695 612 Q707 598 733 609 Q707 602 695 615Z',gloss)
    paint(l?'M393 626 C381 606 434 598 441 617 Q443 622 440 628 Q416 602 393 626Z':
            'M694 633 C681 613 732 600 740 621 Q742 627 739 629 Q721 607 694 633Z',band,'#4b1422',1.53)
    paint(l?'M393 619 C396 608 427 605 435 615 C415 605 398 616 393 623Z':
            'M696 623 C701 612 725 608 735 619 Q716 607 696 626Z',gloss)
    paint(l?'M392 622 Q407 604 440 626 Q411 603 392 622Z':
            'M693 630 Q706 606 739 627 Q713 606 693 630Z','#4d0b1bbd')
    const shift=light*3
    paint(l?'M402 609 Q405 606 407 609 L404 611Z':'M717 612 Q720 609 722 612 L720 614Z','#ffd6ad76',null,0,shift,0)
    paint(l?'M392 626 C406 610 424 608 439 627 Q420 613 392 626Z':
            'M694 633 C702 614 724 612 739 629 Q717 611 694 633Z','#55142587')
  }
  g.restore()
}
})()

