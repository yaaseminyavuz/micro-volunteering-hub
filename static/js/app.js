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
  // Parola kutularına "Göster / Gizle" düğmesi
  document.querySelectorAll('input[type="password"]').forEach(function (input) {
    var wrap = document.createElement('div');
    wrap.className = 'password-wrap';
    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(input);

    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'password-toggle';
    btn.textContent = 'Göster';
    btn.setAttribute('aria-label', 'Parolayı göster');
    btn.setAttribute('aria-pressed', 'false');
    wrap.appendChild(btn);

    btn.addEventListener('click', function () {
      var show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      btn.textContent = show ? 'Gizle' : 'Göster';
      btn.setAttribute('aria-label', show ? 'Parolayı gizle' : 'Parolayı göster');
      btn.setAttribute('aria-pressed', show ? 'true' : 'false');
    });
    // Form gönderilirken tekrar gizle (tarayıcı parolayı düz metin olarak hatırlamasın).
    if (input.form) {
      input.form.addEventListener('submit', function () { input.type = 'password'; });
    }
  });
})();
