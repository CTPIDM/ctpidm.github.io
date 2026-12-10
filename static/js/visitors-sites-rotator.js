/* ===== The Visitors — site banner rotator above the List/Grid toolbar =====
   Same matching square assets as the bottom-left CTPVerse Sites module
   (1024 full / 360 mobile). Six sites only: CTP-EOS, CTPETEAMS, CTPENN,
   CTPVerse, CTP Music, CTP Space Systems. Picks a random one (different
   from the one showing) every 5 seconds and swaps the image + link.
   No fade — a plain swap. Starts on CTP-EOS. Only runs on /visitors/. */
(function(){
  var sites=[
    {name:'CTP-EOS',href:'https://ctp-eos.github.io/',img:'/assets/sites/ctp-eos-triangle-logo.jpg',mob:'/assets/sites/ctp-eos-triangle-logo-mobile.jpg'},
    {name:'CTPETEAMS',href:'https://ctpeteams.github.io/',img:'/assets/sites/ctpeteams-logo-400.jpg',mob:'/assets/sites/ctpeteams-logo-400-mobile.jpg'},
    {name:'CTPENN',href:'https://ctpenn.github.io/',img:'/assets/sites/ctpenn-org-avatar.jpg',mob:'/assets/sites/ctpenn-org-avatar-mobile.jpg'},
    {name:'CTPVerse',href:'https://ctpverse.github.io/',img:'/assets/sites/ctpverse-org-avatar.jpg',mob:'/assets/sites/ctpverse-org-avatar-mobile.jpg'},
    {name:'CTP Music',href:'https://ctp-music.github.io/',img:'/assets/sites/ctp-music-org-avatar.jpg',mob:'/assets/sites/ctp-music-org-avatar-mobile.jpg'},
    {name:'CTP Space Systems',href:'https://ctp-space-systems.github.io/',img:'/assets/sites/ctp-space-systems-org-avatar.jpg',mob:'/assets/sites/ctp-space-systems-org-avatar-mobile.jpg'}
  ];
  var link=document.getElementById('visitors-sites-link');
  var img=document.getElementById('visitors-sites-img');
  if(!link||!img||sites.length<2) return;
  var idx=0, timer=null;
  var mq=window.matchMedia?window.matchMedia('(max-width: 767px)'):null;
  function isMobile(){ return !!(mq&&mq.matches); }
  function show(i){
    idx=i;
    link.href=sites[idx].href;
    link.title=sites[idx].name+' — visit the live site';
    img.src=isMobile()&&sites[idx].mob?sites[idx].mob:sites[idx].img;
    img.alt=sites[idx].name;
  }
  function randomNext(){
    var n=idx;
    while(n===idx){ n=Math.floor(Math.random()*sites.length); }
    show(n);
  }
  function stop(){ if(timer){ clearInterval(timer); timer=null; } }
  function start(){
    stop();
    timer=setInterval(randomNext,5000);
  }
  document.addEventListener('visibilitychange',function(){ if(document.hidden){ stop(); } else { start(); } });
  show(0);
  if(mq&&mq.addEventListener){ mq.addEventListener('change',function(){ show(idx); }); }
  else if(mq&&mq.addListener){ mq.addListener(function(){ show(idx); }); }
  start();
})();
