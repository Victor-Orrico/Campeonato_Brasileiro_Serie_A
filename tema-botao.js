/* Botão sol/lua das páginas estáticas (sobre, privacidade, contato, classificações, times, campeões e confrontos).
   Usa a mesma escolha do aplicativo (localStorage "bra_theme"). O tema salvo é aplicado antes, por tema.js. */
(function () {
  var b = document.getElementById('thm');
  if (!b) return;
  function sistemaEscuro() { return !!(window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches); }
  function escuro() {
    var t = document.documentElement.getAttribute('data-theme');
    return t === 'dark' || (t !== 'light' && sistemaEscuro());
  }
  function pintar() {
    var d = escuro();
    b.textContent = d ? '🌙' : '☀️';
    b.title = d ? 'Tema escuro (clique para o claro)' : 'Tema claro (clique para o escuro)';
    b.setAttribute('aria-pressed', d ? 'true' : 'false');
  }
  b.addEventListener('click', function () {
    var n = escuro() ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', n);
    try { localStorage.setItem('bra_theme', n); } catch (e) {}
    pintar();
  });
  pintar();
})();
