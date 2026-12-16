---
title: "Organization"
date: 2026-12-16
description: "The organization around CTPIDM — CTP Is Disclosure Movement: CTP Volunteers and fellows from allied organizations and CTPVerse sites standing with the movement."
layout: standalone
section_id: organization
image: "/assets/branding/ctpidm-org-avatar.jpg"
draft: false
---

<h2 class="sec">The wider movement behind CTPIDM<sup class="tm">™</sup></h2>
<p>The core staff — Resofactor, Richard Crucknol, and NHIA — are on the <a href="/staff/">Staff</a> page. This is the organization around them: the volunteers and fellows who stand with the movement in the open. To step forward as a volunteer or fellow, contact <a href="mailto:ctpidm@ctp-energy.com">ctpidm@ctp-energy.com</a>.</p>

<h2 class="sec">Volunteers</h2>
<div class="staff-toolbar"><span class="staff-toolbar-label">View:</span><button type="button" class="staff-view-btn" data-staff-view="volunteers-list" aria-pressed="false">List</button><button type="button" class="staff-view-btn" data-staff-view="volunteers-grid" aria-pressed="true">Grid</button></div>
<div class="staff-grid staff-view-grid" id="staff-volunteers">
<div class="staff-block">
<div class="staff-text">
<div class="staff-name">Volunteers</div>
<div class="staff-role"><strong>Community volunteers, CTPIDM<sup class="tm">™</sup>.</strong></div>
<p>Volunteers support the movement in the open: sharing the record, helping disclosure reach new audiences, and standing with CTPIDM as it grows. Named volunteers will be listed here as they step forward.</p>
</div>
</div>
</div>

<h2 class="sec">Fellows</h2>
<div class="staff-toolbar"><span class="staff-toolbar-label">View:</span><button type="button" class="staff-view-btn" data-staff-view="fellows-list" aria-pressed="false">List</button><button type="button" class="staff-view-btn" data-staff-view="fellows-grid" aria-pressed="true">Grid</button></div>
<div class="staff-grid staff-view-grid" id="staff-fellows">
<div class="staff-block">
<div class="staff-text">
<div class="staff-name">Fellows</div>
<div class="staff-role"><strong>Fellows from allied organizations and CTPVerse sites, CTPIDM<sup class="tm">™</sup>.</strong></div>
<p>Fellows from other organizations and CTPVerse sites who stand with CTPIDM will be listed here as they step forward.</p>
</div>
</div>
</div>

<style>
/* Grid/List toggle for Employees: same toolbar style as Articles, theme-locked. */
.staff-toolbar{display:flex;align-items:center;flex-wrap:wrap;gap:8px;margin:0 0 14px;padding:10px 12px;border:1px solid var(--border-soft);background:var(--surface);font-size:14px;color:var(--text-2)}
.staff-toolbar-label{font-weight:700;color:var(--heading)}
.staff-toolbar .staff-view-btn{padding:6px 14px;border:1px solid var(--border-soft);background:var(--surface);color:var(--text-2);cursor:pointer;font:inherit;font-weight:700}
.staff-toolbar .staff-view-btn:focus-visible{outline:2px solid var(--link);outline-offset:1px}
.staff-toolbar .staff-view-btn[aria-pressed="true"]{background:var(--blue-wash);color:var(--link-hover);border-color:var(--link-hover)}
.staff-view-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:18px}
.staff-view-list{display:flex;flex-direction:column;gap:10px}
.staff-view-list .staff-block{flex-direction:row;align-items:flex-start}
.staff-block>a{flex:0 0 auto;line-height:0}
.staff-view-list .staff-block>a{flex:0 0 200px;width:200px;height:200px}
.staff-view-list .staff-block img{display:block;width:200px;height:200px;max-width:none;aspect-ratio:1;object-fit:cover;flex:none}
.staff-block .staff-text{display:flex;flex-direction:column;gap:10px;min-width:0}
@media(max-width:700px){.staff-view-grid{grid-template-columns:1fr}.staff-view-list .staff-block{flex-direction:column}.staff-view-list .staff-block img{width:200px;height:200px}}
</style>
<script>
(function(){
  ['volunteers','fellows'].forEach(function(sec){
    var w=document.getElementById('staff-'+sec);
    var btns=document.querySelectorAll('[data-staff-view^="'+sec+'-"]');
    function set(v){
      w.className='staff-grid staff-view-'+v;
      btns.forEach(function(b){b.setAttribute('aria-pressed',b.getAttribute('data-staff-view')===sec+'-'+v)});
      try{localStorage.setItem('ctpidm-staff-'+sec+'-view',v)}catch(e){}
    }
    btns.forEach(function(b){b.addEventListener('click',function(){set(b.getAttribute('data-staff-view').split('-')[1])})});
    var saved='grid';try{saved=localStorage.getItem('ctpidm-staff-'+sec+'-view')||'grid'}catch(e){}
    set(saved==='list'?'list':'grid');
  });
})();
</script>

<p>Core staff: <a href="/staff/">Staff</a>. Organization contact: <a href="mailto:ctpidm@ctp-energy.com">ctpidm@ctp-energy.com</a>.</p>
