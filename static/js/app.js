(function () {
  // Mobil menü
  var toggle = document.querySelector('.nav-toggle');
  var nav = document.getElementById('site-nav');
  if (toggle && nav) {
    toggle.addEventListener('click', function () {
      var open = nav.classList.toggle('open');
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  }
  // Mesajları kapat
  document.querySelectorAll('.msg-close').forEach(function (btn) {
    btn.addEventListener('click', function () {
      btn.parentElement.remove();
    });
  });
  // Başarı mesajlarını birkaç saniye sonra gizle
  setTimeout(function () {
    document.querySelectorAll('.msg-success').forEach(function (el) {
      el.style.display = 'none';
    });
  }, 7000);
})();
