"use strict";
const toggle = document.querySelector('.management-toggle');
const links = document.querySelector('.management-links');
const mobile = document.querySelector('.mobile-nav-toggle');
const nav = document.querySelector('#portal-navigation');
function closeManagement(restoreFocus=false) {
  if (!toggle || !links) return;
  links.hidden = true; toggle.setAttribute('aria-expanded','false');
  if (restoreFocus) toggle.focus();
}
if (toggle && links) {
  toggle.addEventListener('click', () => {
    const open = links.hidden;
    links.hidden = !open; toggle.setAttribute('aria-expanded',String(open));
  });
  links.addEventListener('click', e => { if (e.target.closest('a')) closeManagement(); });
  document.addEventListener('click', e => { if (!e.target.closest('.management-nav')) closeManagement(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !links.hidden) closeManagement(true); });
}
if (mobile && nav) mobile.addEventListener('click', () => {
  const open = nav.classList.toggle('mobile-open');
  mobile.setAttribute('aria-expanded',String(open));
  if (!open) closeManagement();
});
