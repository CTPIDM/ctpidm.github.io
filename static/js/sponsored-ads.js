/* CTPIDM Sponsored Ads rotator — five slides, same true-dissolve technique
   as the hero carousel: the incoming slide goes fully opaque UNDERNEATH,
   the outgoing slide melts away on top over 2s. Grind Ridder stays first on
   landing; the remaining slides play in shuffled order, re-shuffled after
   every full cycle. Auto-advance every 11 seconds (wrapping). Prev/next
   arrows step through the current shuffled order. Slide 1 links to the
   Grind Ridder store products page (new tab); slide 2 links to /advertise/;
   slide 3 links to the Grind Ridder store landing page (new tab); slides 4
   and 5 link to /advertise/. Includes
   the FIN-DSP fix: a leaving slide's link is untabbable and unclickable,
   and the leaving layer is retired once its dissolve ends, so no stale
   slide can sit on top and steal clicks from the held slide. */
(function(){
  var viewport=document.getElementById('ad-viewport');
  if(!viewport) return;
  var slides=[].slice.call(viewport.querySelectorAll('.ad-slide'));
  var prevBtn=document.getElementById('adPrev');
  var nextBtn=document.getElementById('adNext');
  if(!slides.length) return;
  var adIdx=0, timer=null, pos=0;
  /* Mobile delivery: ad slides after the first (Grind Ridder stays eager)
     carry data-src/data-srcset (+ <source data-srcset>) and fetch nothing
     until shown. Load a slide's real sources just before it is displayed. */
  function loadAd(slide){
    var img=slide.querySelector('img');
    if(!img || !img.hasAttribute('data-src')) return;
    var pic=img.parentNode;
    var source=pic ? pic.querySelector('source') : null;
    if(source && source.hasAttribute('data-srcset')) source.setAttribute('srcset', source.getAttribute('data-srcset'));
    img.setAttribute('srcset', img.getAttribute('data-srcset'));
    img.setAttribute('src', img.getAttribute('data-src'));
    img.removeAttribute('data-src');
    img.removeAttribute('data-srcset');
    if(source) source.removeAttribute('data-srcset');
  }
  /* Play order: slide 0 (Grind Ridder) always first, the rest shuffled. */
  var order=[0];
  function shuffleTail(){
    var tail=[];
    for(var i=1;i<slides.length;i++) tail.push(i);
    for(var j=tail.length-1;j>0;j--){
      var k=Math.floor(Math.random()*(j+1));
      var t=tail[j]; tail[j]=tail[k]; tail[k]=t;
    }
    order=[0].concat(tail);
  }
  shuffleTail();
  var reduceMotion=false;
  try{ reduceMotion=window.matchMedia('(prefers-reduced-motion: reduce)').matches; }catch(e){}
  function showAd(idx,manual){
    var prevSlide=slides[adIdx];
    adIdx=(idx+slides.length)%slides.length;
    var nextSlide=slides[adIdx];
    loadAd(nextSlide);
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
  function step(dir){
    pos=(pos+dir+order.length)%order.length;
    if(dir>0 && pos===0) shuffleTail();
    return order[pos];
  }
  function nextAd(){
    var target=step(1);
    var img=slides[target].querySelector('img');
    loadAd(slides[target]);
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
  if(prevBtn) prevBtn.addEventListener('click',function(){ showAd(step(-1),true); });
  if(nextBtn) nextBtn.addEventListener('click',function(){ showAd(step(1),true); });
  /* Hover pauses; mouse OFF releases by advancing immediately, then
     auto-rotate continues every 11s. No off mode. */
  viewport.addEventListener('mouseenter',stop);
  viewport.addEventListener('mouseleave',function(){ nextAd(); start(); });
  document.addEventListener('visibilitychange',function(){ if(document.hidden){ stop(); } else { start(); } });
  showAd(0,false);
  start();
})();
