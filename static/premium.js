'use strict';
(() => {
 const overlay=document.getElementById('portal-loading'); if(!overlay)return;
 const title=document.getElementById('loading-title'), message=document.getElementById('loading-message');
 const compose=document.getElementById('compose-request'); let pending=false;
 function show(submit){overlay.hidden=false;overlay.classList.toggle('delivery',submit);title.textContent=submit?'Submitting your support request…':'Student Support';message.textContent=submit?'Preparing your request for secure submission.':'Preparing your workspace…';}
 function reset(){pending=false;overlay.hidden=true;document.querySelectorAll('.premium-busy').forEach(x=>{x.classList.remove('premium-busy');x.removeAttribute('aria-busy');});}
 window.addEventListener('pageshow',reset);
 if(compose)compose.addEventListener('submit',e=>{if(compose.dataset.ready==='yes'){pending=true;return;}if(pending){e.preventDefault();return;}if(e.defaultPrevented)return;e.preventDefault();pending=true;show(true);const submitter=e.submitter;setTimeout(()=>{if(!compose.reportValidity()){reset();return;}message.textContent='Waiting for confirmation from the portal…';pending=false;compose.dataset.ready='yes';try{compose.requestSubmit(submitter||undefined);}finally{delete compose.dataset.ready;}},2700);}, {capture:false});
 // A second submit event must proceed normally after the visual delay.

 document.addEventListener('submit',e=>{if(e.defaultPrevented||e.target===compose)return;const b=e.submitter;if(b){b.classList.add('premium-busy');b.setAttribute('aria-busy','true');} });
 document.addEventListener('click',e=>{const a=e.target.closest('a[href]');if(!a||e.defaultPrevented||e.button!==0||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey||a.target||a.hasAttribute('download'))return;const u=new URL(a.href,location.href);if(u.origin!==location.origin||u.hash||u.pathname.startsWith('/attachment/')||u.href===location.href)return; if(u.pathname==='/account' && a.closest('header')){e.preventDefault();show(false);setTimeout(()=>location.assign(u.href),3000);return;} if(a.closest('header')||a.classList.contains('view-all'))show(false);});
})();
