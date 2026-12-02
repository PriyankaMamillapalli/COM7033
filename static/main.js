'use strict';
document.querySelectorAll('form').forEach(form=>form.addEventListener('submit',()=>{form.setAttribute('aria-busy','true');}));

document.querySelectorAll('.notice-dismiss').forEach(button=>button.addEventListener('click',()=>button.closest('.notice').remove()));
