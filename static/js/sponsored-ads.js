/* CTPIDM Sponsored Ads rotator — two slides, same true-dissolve technique
   as the hero carousel: the incoming slide goes fully opaque UNDERNEATH,
   the outgoing slide melts away on top over 2s. Linear auto-advance every
   11 seconds (wrapping). Prev/next arrows step through DOM order.
   Slide 1 links to the Grind Ridder store (new tab); slide 2 opens a
   mailto to media@ctp-energy.com. Includes the FIN-DSP fix: a leaving
   slide's link is untabbable and unclickable, and the leaving layer is
   retired once its dissolve ends, so no stale slide can sit on top and
   steal clicks from the held slide. */
(function(){
  var viewport=document.getElementById('ad-viewport');
  if(!viewport) return;
  var slides=[].slice.call(viewport.querySelectorAll('.ad-slide'));
  var prevBtn=document.getElementById('adPrev');
  var nextBtn=document.getElementById('adNext');
  if(!slides.length) return;
  var adIdx=0, timer=null;
  var reduceMotion=false;
  try{ reduceMotion=window.matchMedia('(prefers-reduced-motion: reduce)').matches; }catch(e){}
  function showAd(idx,manual){
    var prevSlide=slides[adIdx];
    adIdx=(idx+slides.length)%slides.length;
    var nextSlide=slides[adIdx];
    slides.forEach(function(s){
      var link=s.querySelector('a');
      if(s===nextSlide){
        s.classList.remove('is-leaving');
        s.classList.add('is-active');
        s.removeAttribute('aria-hidden');
        if(link){ link.removeAttribute('tabindex'); link.style.pointerEvents='auto'; }
      } else if(s===prevSlide){
        s.classList.remove('is-active');
        s.classList.add('is-leaving');
        s.setAttribute('aria-hidden','true');
        if(link){ link.setAttribute('tabindex','-1'); link.style.pointerEvents='none'; }
        setTimeout(function(){
          if(s.classList.contains('is-leaving') && !s.classList.contains('is-active')){
            s.classList.remove('is-leaving');
          }
        }, 2100);
      } else {
        s.classList.remove('is-active');
        s.classList.remove('is-leaving');
        s.setAttribute('aria-hidden','true');
        if(link){ link.setAttribute('tabindex','-1'); link.style.pointerEvents='none'; }
      }
    });
    if(manual) restart();
  }
  function nextAd(){
    var target=(adIdx+1)%slides.length;
    var img=slides[target].querySelector('img');
    var done=false;
    function go(){ if(!done){ done=true; showAd(target,false); } }
    /* Never dissolve into an image that has not decoded yet — wait for it,
       but never stall the rotation on a slow image: 600ms at most. */
    if(img && img.decode){
      var p=null;
      try{ p=img.decode(); }catch(e){}
      if(p && p.then){ p.then(go,go); setTimeout(go,600); } else { go(); }
    } else { go(); }
  }
  function stop(){ if(timer){ clearInterval(timer); timer=null; } }
  function start(){
    stop();
    if(reduceMotion || slides.length<2) return;
    timer=setInterval(nextAd,11000);
  }
  function restart(){ start(); }
  if(prevBtn) prevBtn.addEventListener('click',function(){ showAd(adIdx-1,true); });
  if(nextBtn) nextBtn.addEventListener('click',function(){ showAd(adIdx+1,true); });
  viewport.addEventListener('mouseenter',stop);
  viewport.addEventListener('mouseleave',start);
  viewport.addEventListener('focusin',stop);
  viewport.addEventListener('focusout',start);
  document.addEventListener('visibilitychange',function(){ if(document.hidden){ stop(); } else { start(); } });
  showAd(0,false);
  start();
})();
