document.addEventListener('DOMContentLoaded', () => {
 const link=document.getElementById('support-services-nav');
 const section=document.getElementById('support-services');
 if (!link || !section) return;
 const dashboard=document.querySelector('#portal-navigation > a:first-child');
 function sync(){
  const selected=location.hash==='#support-services';
  link.classList.toggle('active',selected);
  if(dashboard) dashboard.classList.toggle('active',!selected);
  if(selected){link.setAttribute('aria-current','location');section.focus({preventScroll:true});}
  else link.removeAttribute('aria-current');
 }
 window.addEventListener('hashchange',sync); sync();
});
