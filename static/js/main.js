(function(){
  "use strict";

  /* ---------- Theme: all 57 CTPVerse themes ---------- */
  var themeSelect = document.getElementById('themeSelect');
  var THEME_KEY = 'ctpidm-theme';
  function applyTheme(){
    document.documentElement.setAttribute('data-theme', themeSelect.value);
    try{ localStorage.setItem(THEME_KEY, themeSelect.value); }catch(e){}
  }
  var currentTheme = document.documentElement.getAttribute('data-theme');
  if(currentTheme){
    for(var i=0;i<themeSelect.options.length;i++){
      if(themeSelect.options[i].value===currentTheme){ themeSelect.value=currentTheme; break; }
    }
  }
  themeSelect.addEventListener('change', applyTheme);
  themeSelect.addEventListener('input', applyTheme);

  /* ---------- Width: Nuke / Full toggle button, left of the theme picker —
     the head bootstrap already applied the width (?width= param, then the
     shared ctp-width key), so this only syncs the button and toggles. ---------- */
  var widthBtn = document.getElementById('widthToggle');
  function syncWidthBtn(){
    var isFull = document.documentElement.getAttribute('data-width') === 'full';
    widthBtn.textContent = isFull ? 'WIDTH: Full' : 'WIDTH: Nuke';
    widthBtn.setAttribute('aria-pressed', isFull ? 'true' : 'false');
  }
  syncWidthBtn();
  widthBtn.addEventListener('click', function(){
    var current = document.documentElement.getAttribute('data-width') || 'nuke';
    var next = current === 'full' ? 'nuke' : 'full';
    document.documentElement.setAttribute('data-width', next);
    try{ localStorage.setItem('ctp-width', next); }catch(e){}
    syncWidthBtn();
  });

  /* ---------- Community poll (this session only) ---------- */
  var pollCounts = { "Disclosure research":0, "Education & courses":0, "Community events":0, "Media & publications":0, "Open-source tools":0 };
  var voted = false;
  function byId(id){ return document.getElementById(id); }
  var pollForm = byId('pollForm');
  if(pollForm){
    pollForm.addEventListener('submit', function(e){
      e.preventDefault();
      var msg = byId('pollMsg');
      var sel = document.querySelector('input[name="focus"]:checked');
      if (!sel){ msg.textContent = 'Pick one first.'; return; }
      if (voted){ msg.textContent = 'You already voted in this session.'; return; }
      voted = true;
      pollCounts[sel.value] += 1;
      var total = 0, k;
      for (k in pollCounts) total += pollCounts[k];
      var res = byId('pollResults');
      res.innerHTML = ''; res.hidden = false;
      for (k in pollCounts){
        var pct = total ? Math.round(pollCounts[k] / total * 100) : 0;
        var row = document.createElement('div'); row.className = 'poll-row';
        var head = document.createElement('div'); head.className = 'pr-head';
        var name = document.createElement('span'); name.textContent = k + (sel.value === k ? ' — your vote' : '');
        var pc = document.createElement('span'); pc.textContent = pct + '%';
        head.appendChild(name); head.appendChild(pc);
        var bar = document.createElement('div'); bar.className = 'poll-bar';
        var fill = document.createElement('i'); fill.style.width = pct + '%';
        bar.appendChild(fill);
        row.appendChild(head); row.appendChild(bar);
        res.appendChild(row);
      }
      msg.textContent = 'Vote counted — thanks.';
      var inputs = document.querySelectorAll('input[name="focus"]');
      for (var i=0;i<inputs.length;i++) inputs[i].disabled = true;
    });
  }

})();
