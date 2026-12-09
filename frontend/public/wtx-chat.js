/*! WTX Assistente — widget de chat que conversa e comanda o site. Sem dependências.
 *
 * <script src="/wtx-chat.js" defer
 *   data-endpoint="https://<projeto>.supabase.co/functions/v1/wtx-chat"
 *   data-key="<SUPABASE_ANON_KEY>"          (opcional)
 *   data-whatsapp="5538984016441"           (opcional; senão detecta no site)
 *   data-accent="#2f6bff"                    (opcional)></script>
 */
(function () {
  'use strict';
  if (window.__wtxChat) return;
  window.__wtxChat = true;

  var script = document.currentScript || document.querySelector('script[data-endpoint]');
  var CFG = {
    endpoint: (script && script.getAttribute('data-endpoint')) || '/api/wtx-chat',
    key: (script && script.getAttribute('data-key')) || '',
    whatsapp: (script && script.getAttribute('data-whatsapp')) || '',
    accent: (script && script.getAttribute('data-accent')) || '#2f6bff',
    title: (script && script.getAttribute('data-title')) || 'Assistente WTX',
  };
  // Valores de configuração são dados não confiáveis: nunca inserir texto de título em HTML/CSS.
  CFG.accent = /^#[0-9a-fA-F]{6}$/.test(CFG.accent) ? CFG.accent : '#2f6bff';
  CFG.title = String(CFG.title).slice(0, 80);
  var STORE = 'wtx-chat-v1';
  var MAX_LOOPS = 4;

  /* ---------- utilidades ---------- */
  function norm(s) {
    return String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/\s+/g, ' ').trim();
  }
  function $(sel, root) { try { return (root || document).querySelector(sel); } catch (e) { return null; } }
  function $$(sel, root) { try { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); } catch (e) { return []; } }
  function visible(el) { return !!(el && (el.offsetWidth || el.offsetHeight || el.getClientRects().length)); }

  /* ---------- controle do site ---------- */
  var SECTION_LABELS = {
    inicio: ['inicio', 'home'], solucoes: ['solucoes'], intelligence: ['produtos', 'wtx intelligence'],
    projetos: ['projetos'], processo: ['processo', 'da ideia a solucao'], sobre: ['sobre a wtx', 'sobre'], contato: ['contato'],
  };

  function findSection(id) {
    var el = document.getElementById(id);
    if (el) return el;
    var labels = SECTION_LABELS[id] || [];
    var heads = $$('section, [id]');
    for (var i = 0; i < heads.length; i++) {
      var h = heads[i].querySelector('h1,h2');
      if (h && labels.some(function (l) { return norm(h.textContent).indexOf(l) === 0; })) return heads[i];
    }
    return null;
  }

  var hlStyle = document.createElement('style');
  hlStyle.textContent =
    '@keyframes wtxpulse{0%{box-shadow:0 0 0 0 ' + CFG.accent + 'cc}100%{box-shadow:0 0 0 18px ' + CFG.accent + '00}}' +
    '.wtx-hl{outline:2px solid ' + CFG.accent + '!important;outline-offset:6px;border-radius:12px;animation:wtxpulse 1.1s ease-out 2}';
  document.head.appendChild(hlStyle);
  function highlight(el) {
    if (!el) return;
    el.classList.add('wtx-hl');
    setTimeout(function () { el.classList.remove('wtx-hl'); }, 2600);
  }
  function scrollTo(el) {
    var reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
    el.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' });
  }

  function setNativeValue(el, value) {
    var proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : el.tagName === 'SELECT' ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
    var setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
    setter.call(el, value);
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
  }

  function fieldKey(el) {
    var label = '';
    if (el.id) { var l = $('label[for="' + el.id.replace(/"/g, '') + '"]'); if (l) label = l.textContent; }
    if (!label) { var p = el.closest('label'); if (p) label = p.textContent; }
    if (!label && el.parentElement) { var prev = el.parentElement.querySelector('label'); if (prev) label = prev.textContent; }
    return norm([el.name, el.id, el.placeholder, el.getAttribute('aria-label'), label].join(' '));
  }

  function findForm() {
    var root = document.getElementById('form') || document.getElementById('contato');
    if (!root) return null;
    if (root.tagName === 'FORM') return root;
    return $('form', root) || root;
  }

  function pickOption(select, wanted) {
    var w = norm(wanted);
    var opts = Array.prototype.slice.call(select.options);
    var hit = opts.filter(function (o) { return norm(o.text) === w; })[0] ||
      opts.filter(function (o) { return norm(o.text).indexOf(w) >= 0 || w.indexOf(norm(o.text)) >= 0; })[0] ||
      opts.filter(function (o) { return /outro/.test(norm(o.text)); })[0];
    return hit;
  }

  function fillCustomSelect(trigger, wanted) {
    // Radix/shadcn: botão role=combobox abre um listbox em portal.
    return new Promise(function (resolve) {
      trigger.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, pointerType: 'mouse', button: 0 }));
      trigger.click();
      setTimeout(function () {
        var w = norm(wanted);
        var opts = $$('[role="option"]');
        var hit = opts.filter(function (o) { return norm(o.textContent) === w; })[0] ||
          opts.filter(function (o) { return norm(o.textContent).indexOf(w) >= 0; })[0] ||
          opts.filter(function (o) { return /outro/.test(norm(o.textContent)); })[0];
        if (hit) { hit.click(); resolve(true); } else { document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })); resolve(false); }
      }, 150);
    });
  }

  var tools = {
    navigate_to_section: function (a) {
      var el = findSection(a.section);
      if (!el) return { ok: false, msg: 'Seção não encontrada nesta página.' };
      scrollTo(el); highlight(el);
      return { ok: true, msg: 'Levei o visitante até a seção ' + a.section + '.' };
    },
    filter_projects: function (a) {
      var sec = findSection('projetos');
      if (!sec) return { ok: false, msg: 'Seção de projetos não encontrada.' };
      var w = norm(a.category);
      var btn = $$('button,[role="tab"],a', sec).filter(function (b) { return norm(b.textContent) === w; })[0];
      if (!btn) return { ok: false, msg: 'Filtro não encontrado.' };
      btn.click(); scrollTo(sec); highlight(sec);
      return { ok: true, msg: 'Filtro "' + a.category + '" aplicado.' };
    },
    fill_contact_form: function (a) {
      var form = findForm();
      if (!form) return Promise.resolve({ ok: false, msg: 'Formulário de contato não encontrado.' });
      scrollTo(form); highlight(form);
      var done = [], miss = [];
      var values = { nome: a.nome, empresa: a.empresa, mensagem: a.mensagem };
      var fields = $$('input,textarea,select,[role="combobox"]', form).filter(function (f) { return f.type !== 'hidden' && f.type !== 'submit'; });
      var pending = [];
      fields.forEach(function (f) {
        var k = fieldKey(f), which = null;
        if (f.tagName === 'SELECT' || f.getAttribute('role') === 'combobox' || /necessidade|tipo|servico|assunto|interesse/.test(k)) which = 'necessidade';
        else if (f.tagName === 'TEXTAREA' || /mensagem|message|detalhe|descri/.test(k)) which = 'mensagem';
        else if (/empresa|company|organiza/.test(k)) which = 'empresa';
        else if (/nome|name/.test(k)) which = 'nome';
        if (!which) return;
        var val = which === 'necessidade' ? a.necessidade : values[which];
        if (!val) return;
        if (which === 'necessidade' && f.tagName === 'SELECT') {
          var o = pickOption(f, val);
          if (o) { setNativeValue(f, o.value); done.push(which); } else miss.push(which);
        } else if (which === 'necessidade' && f.getAttribute('role') === 'combobox') {
          pending.push(fillCustomSelect(f, val).then(function (ok) { (ok ? done : miss).push(which); }));
        } else if (f.tagName === 'INPUT' || f.tagName === 'TEXTAREA') {
          setNativeValue(f, String(val)); done.push(which);
        }
      });
      return Promise.all(pending).then(function () {
        return { ok: done.length > 0, msg: 'Campos preenchidos: ' + (done.join(', ') || 'nenhum') + (miss.length ? '. Não consegui: ' + miss.join(', ') : '') + '. O formulário NÃO foi enviado; o visitante precisa revisar e enviar.' };
      });
    },
    prepare_whatsapp: function (a, ui) {
      var num = (CFG.whatsapp || detectWhatsapp()).replace(/\D/g, '');
      if (!num) return { ok: false, msg: 'Número de WhatsApp não encontrado.' };
      ui.addAction('Abrir WhatsApp', 'https://wa.me/' + num + '?text=' + encodeURIComponent(String(a.message || '').slice(0, 600)), true);
      return { ok: true, msg: 'Botão do WhatsApp exibido no chat; o visitante decide se clica.' };
    },
    open_platform: function (a, ui) {
      var link = $$('a').filter(function (l) { return /acessar plataforma/.test(norm(l.textContent)); })[0];
      if (!link) return { ok: false, msg: 'Botão de acesso à plataforma não encontrado.' };
      highlight(link);
      ui.addAction('Acessar plataforma', link.href, true);
      return { ok: true, msg: 'Botão de acesso exibido no chat.' };
    },
  };

  function detectWhatsapp() {
    var a = $$('a[href*="wa.me"],a[href*="whatsapp.com"]')[0];
    if (!a) return '';
    var m = a.href.match(/wa\.me\/(\d+)/) || a.href.match(/phone=(\d+)/);
    return m ? m[1] : '';
  }

  function currentSection() {
    var ids = Object.keys(SECTION_LABELS), best = null, bestD = Infinity;
    ids.forEach(function (id) {
      var el = document.getElementById(id);
      if (!el) return;
      var r = el.getBoundingClientRect();
      var d = Math.abs(r.top - innerHeight * 0.3);
      if (r.bottom > 80 && d < bestD) { bestD = d; best = id; }
    });
    return best;
  }

  /* ---------- estado ---------- */
  var history = [];      // mensagens no formato da API
  var busy = false;
  try { var saved = JSON.parse(sessionStorage.getItem(STORE) || '[]'); if (Array.isArray(saved)) history = saved; } catch (e) {}
  function persist() { try { sessionStorage.setItem(STORE, JSON.stringify(history.slice(-24))); } catch (e) {} }

  /* ---------- UI (Shadow DOM) ---------- */
  var host = document.createElement('div');
  host.id = 'wtx-chat-host';
  host.style.cssText = 'position:fixed;z-index:2147483000;right:0;bottom:0;';
  var root = host.attachShadow({ mode: 'open' });
  root.innerHTML =
    '<style>' +
    ':host{all:initial}*{box-sizing:border-box;font-family:Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}' +
    ':root{--a:' + CFG.accent + '}' +
    '.fab{position:fixed;right:20px;bottom:20px;width:58px;height:58px;border-radius:50%;border:0;cursor:pointer;background:' + CFG.accent + ';color:#fff;box-shadow:0 8px 28px rgba(0,0,0,.45);display:grid;place-items:center;transition:transform .15s}' +
    '.fab:hover{transform:scale(1.06)}.fab:focus-visible,button:focus-visible,input:focus-visible{outline:2px solid #fff;outline-offset:2px}' +
    '.fab svg{width:26px;height:26px}' +
    '.panel{position:fixed;right:20px;bottom:90px;width:380px;max-width:calc(100vw - 24px);height:min(600px,calc(100vh - 110px));display:none;flex-direction:column;background:#0e1013;color:#e9ecf1;border:1px solid #23272f;border-radius:18px;box-shadow:0 20px 60px rgba(0,0,0,.6);overflow:hidden}' +
    '.panel.open{display:flex}' +
    '.head{display:flex;align-items:center;gap:10px;padding:14px 16px;background:#14171c;border-bottom:1px solid #23272f}' +
    '.dot{width:9px;height:9px;border-radius:50%;background:#3ddc84}' +
    '.head b{font-size:15px;flex:1}.head small{display:block;color:#8b93a1;font-weight:400;font-size:12px}' +
    '.x{background:none;border:0;color:#8b93a1;cursor:pointer;font-size:20px;padding:4px 8px;border-radius:8px}.x:hover{color:#fff;background:#23272f}' +
    '.log{flex:1;overflow-y:auto;padding:16px;display:flex;flex-direction:column;gap:10px;scroll-behavior:smooth}' +
    '.m{max-width:86%;padding:10px 13px;border-radius:14px;font-size:14px;line-height:1.5;white-space:pre-wrap;word-wrap:break-word}' +
    '.m.bot{background:#1a1e25;border-bottom-left-radius:4px;align-self:flex-start}' +
    '.m.me{background:' + CFG.accent + ';color:#fff;border-bottom-right-radius:4px;align-self:flex-end}' +
    '.m.note{align-self:center;background:none;color:#8b93a1;font-size:12px;padding:0}' +
    '.chips{display:flex;flex-wrap:wrap;gap:8px}.chip,.act{border:1px solid #2c323c;background:#14171c;color:#dfe4ec;border-radius:999px;padding:7px 12px;font-size:13px;cursor:pointer;text-decoration:none;display:inline-block}' +
    '.chip:hover,.act:hover{border-color:' + CFG.accent + ';color:#fff}.act.primary{background:' + CFG.accent + ';border-color:' + CFG.accent + ';color:#fff;font-weight:600}' +
    '.typing{display:flex;gap:4px;padding:12px 14px}.typing i{width:6px;height:6px;border-radius:50%;background:#8b93a1;animation:b 1s infinite}.typing i:nth-child(2){animation-delay:.15s}.typing i:nth-child(3){animation-delay:.3s}' +
    '@keyframes b{0%,60%,100%{opacity:.3;transform:none}30%{opacity:1;transform:translateY(-3px)}}' +
    'form{display:flex;gap:8px;padding:12px;border-top:1px solid #23272f;background:#14171c}' +
    'input{flex:1;background:#0e1013;border:1px solid #2c323c;color:#fff;border-radius:12px;padding:11px 13px;font-size:14px;min-width:0}input::placeholder{color:#6d7583}' +
    '.send{background:' + CFG.accent + ';border:0;color:#fff;border-radius:12px;padding:0 16px;cursor:pointer;font-weight:600}.send:disabled{opacity:.5;cursor:default}' +
    '.foot{text-align:center;font-size:11px;color:#6d7583;padding:0 12px 10px;background:#14171c}' +
    '@media(max-width:480px){.panel{right:8px;left:8px;bottom:84px;width:auto;max-width:none;height:calc(100vh - 100px)}.fab{right:14px;bottom:14px}}' +
    '@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important;scroll-behavior:auto!important}}' +
    '</style>' +
    '<button class="fab" aria-label="Abrir chat com o Assistente WTX"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/></svg></button>' +
    '<section class="panel" role="dialog" aria-label="Assistente WTX">' +
    '<div class="head"><span class="dot"></span><b class="head-title"><span class="head-title-text"></span><small>Tire dúvidas e eu levo você até o que precisa</small></b><button class="x" aria-label="Fechar">×</button></div>' +
    '<div class="log" aria-live="polite"></div>' +
    '<form autocomplete="off"><input type="text" maxlength="500" placeholder="Escreva sua dúvida…" aria-label="Mensagem"><button class="send" type="submit">Enviar</button></form>' +
    '<div class="foot">Respostas geradas por IA podem conter imprecisões. Um especialista confirma detalhes.</div>' +
    '</section>';
  document.body.appendChild(host);

  var fab = $('.fab', root), panel = $('.panel', root), log = $('.log', root), form = $('form', root), input = $('input', root), sendBtn = $('.send', root);
  $('.head-title-text', root).textContent = CFG.title;
  panel.setAttribute('aria-label', CFG.title);

  function scrollLog() { log.scrollTop = log.scrollHeight; }
  function bubble(text, who) {
    var d = document.createElement('div');
    d.className = 'm ' + who;
    // markdown mínimo e seguro: **negrito** via nós de texto
    String(text).split(/(\*\*[^*]+\*\*)/g).forEach(function (part) {
      if (/^\*\*[^*]+\*\*$/.test(part)) { var b = document.createElement('strong'); b.textContent = part.slice(2, -2); d.appendChild(b); }
      else d.appendChild(document.createTextNode(part));
    });
    log.appendChild(d); scrollLog(); return d;
  }
  var ui = {
    addAction: function (label, href, primary) {
      var a = document.createElement('a');
      a.className = 'act' + (primary ? ' primary' : '');
      a.href = href; a.target = '_blank'; a.rel = 'noopener noreferrer'; a.textContent = label;
      var wrap = document.createElement('div'); wrap.appendChild(a); log.appendChild(wrap); scrollLog();
    },
  };
  function chips(list) {
    var w = document.createElement('div'); w.className = 'chips';
    list.forEach(function (t) {
      var c = document.createElement('button'); c.className = 'chip'; c.type = 'button'; c.textContent = t;
      c.onclick = function () { w.remove(); ask(t); };
      w.appendChild(c);
    });
    log.appendChild(w); scrollLog();
  }
  function typing(on) {
    var t = $('.typing', root);
    if (on && !t) { t = document.createElement('div'); t.className = 'm bot typing'; t.innerHTML = '<i></i><i></i><i></i>'; log.appendChild(t); scrollLog(); }
    if (!on && t) t.remove();
  }

  function renderHistory() {
    history.forEach(function (m) {
      if (typeof m.content === 'string') { if (m.role === 'user') bubble(m.content, 'me'); return; }
      m.content.forEach(function (b) { if (b.type === 'text' && m.role === 'assistant') bubble(b.text, 'bot'); });
    });
  }

  var greeted = false;
  function open() {
    panel.classList.add('open'); fab.style.display = 'none';
    if (!greeted) {
      greeted = true;
      if (history.length) renderHistory();
      else {
        bubble('Olá! Sou o assistente da WTX. Posso explicar nossas soluções, mostrar projetos, apresentar o WTX Intelligence ou já deixar seu contato pronto para um especialista. Como posso ajudar?', 'bot');
        chips(['O que é o WTX Intelligence?', 'Quero um sistema sob medida', 'Ver projetos', 'Falar com um especialista']);
      }
    }
    setTimeout(function () { input.focus(); }, 50);
  }
  function close() { panel.classList.remove('open'); fab.style.display = 'grid'; fab.focus(); }
  fab.onclick = open;
  $('.x', root).onclick = close;
  root.addEventListener('keydown', function (e) { if (e.key === 'Escape') close(); });
  form.onsubmit = function (e) { e.preventDefault(); var t = input.value.trim(); if (t) { input.value = ''; ask(t); } };

  /* ---------- conversa ---------- */
  function callApi() {
    var headers = { 'content-type': 'application/json' };
    if (CFG.key) { headers.apikey = CFG.key; headers.authorization = 'Bearer ' + CFG.key; }
    return fetch(CFG.endpoint, { method: 'POST', headers: headers, body: JSON.stringify({ messages: history, page: { section: currentSection() } }) })
      .then(function (r) { if (!r.ok) throw new Error('http_' + r.status); return r.json(); });
  }

  function runTools(blocks) {
    return Promise.all(blocks.map(function (b) {
      var fn = tools[b.name];
      return Promise.resolve().then(function () { return fn ? fn(b.input || {}, ui) : { ok: false, msg: 'Ferramenta desconhecida.' }; })
        .catch(function (err) { return { ok: false, msg: 'Erro: ' + (err && err.message) }; })
        .then(function (res) { return { type: 'tool_result', tool_use_id: b.id, content: res.msg, is_error: !res.ok }; });
    }));
  }

  function fail(err) {
    typing(false);
    var limited = err && /http_429/.test(err.message);
    bubble(limited ? 'Estou recebendo muitas mensagens agora. Tente de novo em instantes ou fale direto com a equipe.' : 'Não consegui responder agora. Você pode falar direto com a equipe da WTX pelo WhatsApp.', 'bot');
    var num = (CFG.whatsapp || detectWhatsapp()).replace(/\D/g, '');
    if (num) ui.addAction('Falar no WhatsApp', 'https://wa.me/' + num, true);
  }

  async function ask(text) {
    if (busy) return;
    busy = true; sendBtn.disabled = true;
    bubble(text, 'me');
    var base = history.length;
    history.push({ role: 'user', content: text });
    typing(true);
    try {
      for (var i = 0; i < MAX_LOOPS; i++) {
        var data = await callApi();
        // Etapas intermediárias executadas no servidor (ex.: salvar lead, buscar conhecimento).
        (data.prefix || []).forEach(function (m) {
          history.push(m);
          if (m.role === 'assistant' && Array.isArray(m.content)) m.content.forEach(function (b) { if (b.type === 'text' && b.text.trim()) bubble(b.text, 'bot'); });
        });
        var content = (data.content || []).filter(function (b) { return b.type === 'text' || b.type === 'tool_use'; });
        if (!content.length) throw new Error('empty');
        history.push({ role: 'assistant', content: content });
        typing(false);
        content.forEach(function (b) { if (b.type === 'text' && b.text.trim()) bubble(b.text, 'bot'); });
        var uses = content.filter(function (b) { return b.type === 'tool_use' && tools[b.name]; });
        var serverResults = data.server_results || [];
        if (!uses.length && !serverResults.length) break;
        typing(true);
        var results = (await runTools(uses)).concat(serverResults);
        history.push({ role: 'user', content: results });
        if (!uses.length) { typing(false); break; }
        if (i === MAX_LOOPS - 1) { typing(false); }
      }
      typing(false);
    } catch (err) {
      history.length = base; // descarta a rodada incompleta para não corromper o histórico
      fail(err);
    } finally {
      busy = false; sendBtn.disabled = false; persist(); input.focus();
    }
  }

  // API pública mínima para abrir o chat de botões do site: window.WTXChat.open()
  window.WTXChat = { open: open, close: close, ask: function (t) { open(); ask(t); } };
})();
