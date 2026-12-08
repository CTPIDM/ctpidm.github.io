/* CTPIDM hero carousel — CTPVerse-style rotating banner over the 62
   UFO/UAP and CTP images. True dissolve: the incoming slide goes fully
   opaque UNDERNEATH, the outgoing slide melts away on top over 1s.
   Random auto-advance every 5 seconds (dissolve to a random slide,
   never the one showing).
   Prev/next arrows and swipe stay linear through DOM order. Every slide is
   a link to #on-the-record (the "Disclosure on the Record" gallery).
   Includes the FIN-DSP fix: a leaving slide's link is untabbable and
   unclickable, and the leaving layer is retired once its dissolve ends,
   so no stale slide can sit on top and steal clicks from the held slide. */
(function(){
  var banner=document.getElementById('hero-banner');
  if(!banner) return;
  var captions=[
    'Disc craft over palm trees \u00b7 Green-tinted capture',
    'Paperboy, 1976 \u00b7 Cigar-shaped UFO overhead \u00b7 Artist\u0027s reconstruction \u00b7 UFO Chronicles Podcast, Ep. 168',
    'Esp\u00edrito Santo, Brazil, May 29, 1991',
    'Triangular CTP Space Systems craft',
    'Mixquic, Mexico, November 2, 2004',
    'The Rocket Tyranny Equation infographic',
    'Beijing, China, February 3, 1995',
    'CTP Space Systems, CTP Space Cruiser',
    'Kannarraville, Utah, USA, June 6, 1996',
    'Resofactor and CTP Craft',
    'Santa Monica, California, USA, 1990',
    'C-Energy orbs',
    'Scottsdale, Arizona, USA, October 3, 1995',
    'Sun and Earth, gravity',
    'Topanga Canyon, California, USA, 1997',
    'UFO over airport, second view',
    'Gulf Breeze, Florida, USA, 1994',
    'CTP Space Cruiser\u2122',
    'Denver, Colorado, USA, 1991',
    'CTPcraft w/ CEMAS\u2122 Arrays',
    'Tepoztl\u00e1n, Mexico, June 7, 1992',
    'CTPcraft maneuvers',
    'Fyffe, Alabama, USA, 1976',
    'CTP space cruiser',
    'Bryce Canyon, Utah, USA, July 1996',
    'CTP gravitics \u2014 manned space travel, transformed',
    'Milan, Italy, November 27, 2004',
    'CTP Energy Science \u2014 the book',
    'Milan, Italy, May 8, 2005',
    'CTP-EOS Installer',
    'Canaima, Venezuela, 1990',
    'CTP EXO \u2014 next-gen exo-space exploration',
    'Cylindrical craft \u2014 CTP Spaceliner\u2122 \u2014 New York, 1950',
    'CTP Industrial Space Platform \u2014 blueprint',
    'CTP and the telescope',
    'CTP University lecture hall',
    'CTP Spaceliner\u2122',
    'CTP diamond craft',
    'CTP Space Systems platform',
    'CTP Space Systems diamond craft',
    'Three CTP orbs, white, blue and black',
    'CE entity, chrome with green glowing eyes and green holographic data panels',
    'Wireframe CE entity in profile holding a glowing orb with a small figure inside, above the clouds',
    'UFOs over the White House',
    'Silver disc UFO over snow-capped mountains',
    'CTP craft CEMAS arrays',
    'Bright orb craft in a grey sky',
    'Dark disc craft with dome and blue light',
    'Metallic sphere craft in a cloudy blue sky',
    'Classic saucer craft with dome',
    'Dark sphere craft above trees',
    'Dark disc craft in a grey sky',
    'Distant orb craft above trees',
    'Bright sphere craft above a power line',
    'Red disc near St. George — Cosmo Special, 1974',
    'Flying saucer visiting a temple — Cosmo Special, 1974',
    'UFO light trails — Cosmo Special, 1974',
    'Writing lights — Cosmo Special, 1974',
    'Disc over a cliff — Cosmo Special, 1974',
    'Flying saucer over Oregon — Cosmo Special, 1974',
    'Reticle sighting — Cosmo Special, 1974',
    'Belgium, 1989\u20131990 \u00b7 Three lights in triangular formation over a night road \u00b7 Artist\u0027s reconstruction'
  ];
  var slides=[].slice.call(banner.querySelectorAll('.hero-slide'));
  var captionEl=document.getElementById('heroCaption');
  var countEl=document.getElementById('heroCount');
  var prevBtn=document.getElementById('heroPrev');
  var nextBtn=document.getElementById('heroNext');
  if(!slides.length) return;
  /* Mobile delivery: slides after the first carry data-src/data-srcset
     (and the <picture> <source> carries data-srcset) and fetch nothing
     until shown. Load a slide's real sources just before it is displayed,
     so the phone downloads only the visible slide on load — and the
     <picture> media query serves it the -800 file regardless of DPR. */
  function loadSlide(slide){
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
  var heroIdx=0, timer=null;
  var reduceMotion=false;
  try{ reduceMotion=window.matchMedia('(prefers-reduced-motion: reduce)').matches; }catch(e){}
  function showHero(idx,manual){
    var prevSlide=slides[heroIdx];
    heroIdx=(idx+slides.length)%slides.length;
    var nextSlide=slides[heroIdx];
    loadSlide(nextSlide);
    slides.forEach(function(s){
      var link=s.querySelector('a');
      if(s===nextSlide){
        /* Incoming slide goes fully opaque UNDERNEATH at once; the outgoing
           one dissolves away on top of it (see .is-leaving in the CSS). */
        s.classList.remove('is-leaving');
        s.classList.add('is-active');
        s.removeAttribute('aria-hidden');
        if(link){ link.removeAttribute('tabindex'); link.style.pointerEvents='auto'; }
      } else if(s===prevSlide){
        s.classList.remove('is-active');
        s.classList.add('is-leaving');
        s.setAttribute('aria-hidden','true');
        if(link){ link.setAttribute('tabindex','-1'); link.style.pointerEvents='none'; }
        /* Retire the leaving layer once its dissolve ends, so no stale
           slide can sit on top and steal clicks from the held slide. */
        setTimeout(function(){
          if(s.classList.contains('is-leaving') && !s.classList.contains('is-active')){
            s.classList.remove('is-leaving');
          }
        }, 1100);
      } else {
        s.classList.remove('is-active');
        s.classList.remove('is-leaving');
        s.setAttribute('aria-hidden','true');
        if(link){ link.setAttribute('tabindex','-1'); link.style.pointerEvents='none'; }
      }
    });
    if(captionEl) captionEl.textContent=captions[heroIdx]||'';
    if(countEl) countEl.textContent='Hero '+(heroIdx+1)+' of '+slides.length;
    if(manual) restart();
  }
  /* Auto-advance is RANDOM: each automatic step dissolves to a random
     slide (never the one showing), so the Hero X of 62 counter jumps and
     the rotation never repeats a pattern. The prev / next arrows and
     swipes stay linear through DOM order as well. */
  function nextHero(){
    var target=heroIdx;
    while(target===heroIdx && slides.length>1){ target=Math.floor(Math.random()*slides.length); }
    var img=slides[target].querySelector('img');
    loadSlide(slides[target]);
    var done=false;
    function go(){ if(!done){ done=true; showHero(target,false); } }
    /* Dissolving into an image that has not decoded yet pops in mid-fade
       and reads as a chop. Wait for the target to decode first, but never
       stall the rotation on a slow image — 600ms at most. */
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
    timer=setInterval(nextHero,5000);
  }
  function restart(){ start(); }
  if(prevBtn) prevBtn.addEventListener('click',function(){ showHero(heroIdx-1,true); });
  if(nextBtn) nextBtn.addEventListener('click',function(){ showHero(heroIdx+1,true); });
  /* Touch swipe — swipe left for the next hero, swipe right for the previous one.
     Works alongside the prev / next arrows, the caption and the Hero X of 52 counter. */
  var swipeX=null, swipeY=null;
  function swipeStart(x,y){ swipeX=x; swipeY=y; }
  function swipeEnd(x,y){
    if(swipeX===null || x===null) { swipeX=null; swipeY=null; return; }
    var dx=x-swipeX, dy=y-swipeY;
    swipeX=null; swipeY=null;
    if(Math.abs(dx)>=40 && Math.abs(dx)>Math.abs(dy)*1.4){
      if(dx<0){ showHero(heroIdx+1,true); } else { showHero(heroIdx-1,true); }
    }
  }
  banner.addEventListener('touchstart',function(e){
    if(e.touches && e.touches.length===1){ swipeStart(e.touches[0].clientX,e.touches[0].clientY); stop(); }
  },{passive:true});
  var lastTouchNav=0;
  banner.addEventListener('touchend',function(e){
    var t=e.changedTouches && e.changedTouches[0];
    lastTouchNav=Date.now();
    swipeEnd(t?t.clientX:null, t?t.clientY:null);
    start();
  },{passive:true});
  banner.addEventListener('touchcancel',function(){ swipeX=null; swipeY=null; start(); },{passive:true});
  /* Pointer Events fallback for browsers / webviews that report swipes as pointer drags */
  var ptrDown=false;
  banner.addEventListener('pointerdown',function(e){
    if(e.pointerType==='mouse') return;
    if(Date.now()-lastTouchNav<700) return; /* same gesture already handled as a touch */
    ptrDown=true; swipeStart(e.clientX,e.clientY);
  });
  banner.addEventListener('pointerup',function(e){
    if(!ptrDown) return;
    ptrDown=false;
    if(Date.now()-lastTouchNav<700) { swipeX=null; swipeY=null; return; }
    swipeEnd(e.clientX,e.clientY);
  });
  banner.addEventListener('pointercancel',function(){ ptrDown=false; swipeX=null; swipeY=null; });
  banner.addEventListener('mouseenter',stop);
  banner.addEventListener('mouseleave',start);
  banner.addEventListener('focusin',stop);
  banner.addEventListener('focusout',start);
  document.addEventListener('visibilitychange',function(){ if(document.hidden){ stop(); } else { start(); } });
  showHero(0,false);
  start();
})();
