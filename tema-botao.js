/* Botões das páginas estáticas (sobre, privacidade, contato, classificações, times, campeões e confrontos):
   1) sol/lua: alterna o tema e guarda a escolha (mesma chave "bra_theme" do aplicativo);
   2) compartilhar: ícone de compartilhar à esquerda do sol/lua, com WhatsApp, Telegram, X, Facebook, e-mail e copiar link.
   No celular abre direto a lista nativa do aparelho (inclui Instagram). */
(function () {
  var b = document.getElementById('thm');
  if (!b) return;
  var D = document, H = D.documentElement;

  /* ---------- tema ---------- */
  function sistemaEscuro() { return !!(window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches); }
  function escuro() {
    var t = H.getAttribute('data-theme');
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
    H.setAttribute('data-theme', n);
    try { localStorage.setItem('bra_theme', n); } catch (e) {}
    pintar();
  });
  pintar();

  /* ---------- compartilhar ---------- */
  function ev(n) { try { if (typeof goatcounter !== 'undefined' && goatcounter.count) goatcounter.count({ path: n, title: n, event: true }); } catch (e) {} }
  function el(tag, cls, txt) { var e = D.createElement(tag); if (cls) e.className = cls; if (txt) e.textContent = txt; return e; }
  var NS = 'http://www.w3.org/2000/svg';
  var ico = D.createElementNS(NS, 'svg');
  [['width', 20], ['height', 20], ['viewBox', '0 0 24 24'], ['fill', 'none'], ['stroke', 'currentColor'], ['stroke-width', 2], ['stroke-linecap', 'round'], ['stroke-linejoin', 'round'], ['aria-hidden', 'true']].forEach(function (a) { ico.setAttribute(a[0], a[1]); });
  [['circle', { cx: 18, cy: 5, r: 3 }], ['circle', { cx: 6, cy: 12, r: 3 }], ['circle', { cx: 18, cy: 19, r: 3 }],
   ['line', { x1: 8.6, y1: 13.5, x2: 15.4, y2: 17.5 }], ['line', { x1: 15.4, y1: 6.5, x2: 8.6, y2: 10.5 }]].forEach(function (s) {
    var n = D.createElementNS(NS, s[0]); for (var k in s[1]) n.setAttribute(k, s[1][k]); ico.appendChild(n);
  });
  var sb = el('button', b.className);
  sb.type = 'button'; sb.id = 'shr'; sb.title = 'Compartilhar'; sb.setAttribute('aria-label', 'Compartilhar'); sb.setAttribute('aria-haspopup', 'dialog');
  sb.appendChild(ico);
  b.parentNode.insertBefore(sb, b);

  function dados() {
    var t = (D.title || 'Brasileirão em Números').replace(/\s*[|–-]\s*Brasileirão em Números\s*$/, '');
    return { title: t, url: location.href.split('#')[0] };
  }
  var dlg = null;
  function montar() {
    var st = D.createElement('style');
    st.textContent = '#shdlg{border:1px solid #8885;border-radius:14px;padding:18px;width:min(92vw,360px);box-shadow:0 12px 40px #0006;font:15px/1.4 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}#shdlg::backdrop{background:#0008}#shdlg h2{margin:0 0 4px;font-size:18px}#shdlg p{margin:0 0 12px;font-size:13px;opacity:.75}#shdlg .g{display:grid;grid-template-columns:1fr 1fr;gap:8px}#shdlg .o{display:flex;align-items:center;gap:8px;padding:10px;border:1px solid #8886;border-radius:10px;background:transparent;color:inherit;text-decoration:none;font:inherit;font-size:14px;cursor:pointer;min-height:44px;box-sizing:border-box;width:100%}#shdlg .o:hover{background:#8882}#shdlg .o i{font-style:normal;font-weight:700;color:#fff;width:24px;height:24px;border-radius:6px;display:inline-flex;align-items:center;justify-content:center;font-size:13px;flex:none}#shdlg .f{grid-column:1/-1}#shdlg .x{margin-top:12px;font-size:12px;opacity:.7}#shdlg .c{margin-top:10px;text-align:right}#shdlg .c button{padding:8px 14px;border-radius:8px;border:1px solid #8886;background:transparent;color:inherit;font:inherit;cursor:pointer}';
    D.head.appendChild(st);
    dlg = el('dialog'); dlg.id = 'shdlg'; dlg.setAttribute('aria-labelledby', 'shdt');
    var h = el('h2', '', 'Compartilhar'); h.id = 'shdt';
    var g = el('div', 'g');
    [['w', 'WhatsApp', '#25d366', 'W'], ['t', 'Telegram', '#229ed9', 'T'], ['x', 'X (Twitter)', '#111', 'X'], ['f', 'Facebook', '#1877f2', 'f'], ['e', 'E-mail', '#667', '@']].forEach(function (o) {
      var a = el('a', 'o' + (o[0] === 'e' ? ' f' : '')); a.id = 'shd_' + o[0]; a.target = '_blank'; a.rel = 'noopener noreferrer';
      var i = el('i', '', o[3]); i.style.background = o[2]; a.appendChild(i); a.appendChild(D.createTextNode(o[1])); g.appendChild(a);
      a.addEventListener('click', function () { ev('recurso/compartilhar-' + {w: 'whatsapp', t: 'telegram', x: 'x', f: 'facebook', e: 'email'}[o[0]]); });
    });
    var cp = el('button', 'o f'); cp.type = 'button'; cp.id = 'shd_c';
    var ci = el('i', '', '🔗'); ci.style.background = '#0e6f7e'; cp.appendChild(ci); var ct = el('span', '', 'Copiar link'); cp.appendChild(ct); g.appendChild(cp);
    var mo = el('button', 'o f'); mo.type = 'button'; mo.id = 'shd_m'; var mi = el('i', '', '⋯'); mi.style.background = '#667'; mo.appendChild(mi); mo.appendChild(D.createTextNode('Mais opções (outros aplicativos)'));
    if (navigator.share) g.appendChild(mo);
    var x = el('div', 'x', navigator.share ? '' : 'Para o Instagram: copie o link e cole no story, na bio ou numa mensagem direta (o Instagram não aceita compartilhar direto de um site no computador).');
    var c = el('div', 'c'); var fc = el('button', '', 'Fechar'); fc.type = 'button'; c.appendChild(fc);
    dlg.appendChild(h); dlg.appendChild(g); if (!navigator.share) dlg.appendChild(x); dlg.appendChild(c); D.body.appendChild(dlg);
    fc.addEventListener('click', function () { dlg.close(); });
    dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
    cp.addEventListener('click', function () {
      var u = dados().url; ev('recurso/compartilhar-copiar');
      function ok() { ct.textContent = 'Link copiado!'; setTimeout(function () { ct.textContent = 'Copiar link'; if (dlg.open) dlg.close(); }, 900); }
      function velho() { var t = el('textarea'); t.value = u; t.style.position = 'fixed'; t.style.opacity = '0'; D.body.appendChild(t); t.select(); try { D.execCommand('copy'); ok(); } catch (e) { prompt('Copie o link:', u); } t.remove(); }
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(u).then(ok, velho); else velho();
    });
    mo.addEventListener('click', function () { var d = dados(); ev('recurso/compartilhar-nativo'); navigator.share({ title: d.title, text: d.title, url: d.url }).catch(function () {}); });
  }
  function abrir() {
    if (!dlg) montar();
    var d = dados(), u = encodeURIComponent(d.url), t = encodeURIComponent(d.title + ' – Brasileirão em Números'), cs = getComputedStyle(D.body);
    dlg.style.background = cs.backgroundColor; dlg.style.color = cs.color;
    D.getElementById('shd_w').href = 'https://wa.me/?text=' + t + '%20' + u;
    D.getElementById('shd_t').href = 'https://t.me/share/url?url=' + u + '&text=' + t;
    D.getElementById('shd_x').href = 'https://twitter.com/intent/tweet?text=' + t + '&url=' + u;
    D.getElementById('shd_f').href = 'https://www.facebook.com/sharer/sharer.php?u=' + u;
    D.getElementById('shd_e').href = 'mailto:?subject=' + t + '&body=' + u;
    if (dlg.showModal) dlg.showModal(); else dlg.setAttribute('open', '');
  }
  sb.addEventListener('click', function () {
    ev('recurso/compartilhar');
    var d = dados();
    if (navigator.share && window.matchMedia && matchMedia('(pointer: coarse)').matches) {
      navigator.share({ title: d.title, text: d.title, url: d.url }).catch(function (e) { if (!e || e.name !== 'AbortError') abrir(); });
    } else abrir();
  });
})();
