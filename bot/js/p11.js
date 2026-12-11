// Predicted11: omplir l'onze d'un equip, posar emoticones i Quiniela (provat al navegador del David).
window.__p11 = (function () {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const norm = s => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/ø/g, 'o').replace(/æ/g, 'ae').replace(/ß/g, 'ss').replace(/ł/g, 'l').replace(/đ/g, 'dj').replace(/ı/g, 'i').replace(/\bfdez\b/g, 'fernandez').replace(/\bglez\b/g, 'gonzalez').replace(/\brguez\b/g, 'rodriguez').replace(/\bhdez\b/g, 'hernandez').replace(/\bmtnez\b/g, 'martinez').replace(/\bmtez\b/g, 'martinez').replace(/\bglez\b/g, 'gonzalez').replace(/\bquique\b/g, 'kike').replace(/[^a-z0-9 .'-]/g, ' ');
  const toks = s => norm(s).replace(/[.'-]/g, ' ').split(/\s+/).filter(Boolean);
  function score(si, it) {
    const n = norm(it.nombre), c = norm(it.corto || ''); const sn = norm(si).replace(/\./g, '').trim();
    if (sn === n.replace(/\./g, '') || sn === c.replace(/\./g, '')) return 100; if (sn.replace(/[ '-]/g, '') === n.replace(/[ .'-]/g, '')) return 95;
    const st = toks(si), nt = toks(it.nombre).concat(toks(it.corto || ''));
    const full = st.filter(t => t.length > 1), ini = st.filter(t => t.length === 1);
    if (!full.length) return 0;
    const allIn = full.every(t => nt.includes(t));
    const iniOk = ini.every(i => nt.some(t => t[0] === i));
    const pt = toks(it.nombre).filter(t => t.length > 1); if (pt.length && pt.every(t => st.includes(t)) && !allIn) return 75; if (allIn && iniOk) return full.length > 1 ? 90 : (ini.length ? 85 : 70);
    const part = full.every(t => nt.some(x => x.startsWith(t) || t.startsWith(x) && x.length >= 3));
    if (part && iniOk) return 60;
    const lev = (a, b) => { const d = Array.from({ length: a.length + 1 }, (_, i) => [i]); for (let j = 1; j <= b.length; j++) d[0][j] = j; for (let i = 1; i <= a.length; i++) for (let j = 1; j <= b.length; j++) d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)); return d[a.length][b.length]; };
    const fz = full.every(t => nt.some(x => lev(t, x) <= (t.length > 6 ? 2 : 1))); if (fz && iniOk) return 55;
    // Mateix cognom amb el nom de pila escrit diferent (Andy/Andrew Robertson): acceptat si no hi ha dubte dins l'equip
    const sl = st[st.length - 1], nl = toks(it.nombre).slice(-1)[0];
    if (sl && nl && sl.length >= 4 && sl === nl) return 56;
    return 0;
  }
  function items() { return [...document.querySelectorAll('#playerList .player-item')].map(e => ({ el: e, id: e.dataset.id, nombre: e.dataset.nombre, corto: e.dataset.nombrecorto, pos: e.dataset.posicion })); }
  function match(si, list, used, wantPos) {
    let sc = list.filter(x => !used.has(x.id)).map(x => ({ x, s: score(si, x) })).filter(o => o.s >= 55);
    if (!sc.length) return { none: true };
    const max = Math.max(...sc.map(o => o.s)); let best = sc.filter(o => o.s === max);
    if (best.length > 1 && wantPos) { const b2 = best.filter(o => o.x.pos === wantPos); if (b2.length) best = b2; }
    if (best.length > 1 && new Set(best.map(o => norm(o.x.nombre))).size === 1) best = [best[0]]; // mateix jugador duplicat (amb/sense accent)
    if (best.length > 1) return { amb: best.map(o => o.x.nombre) };
    return { x: best[0].x, s: max };
  }
  function formation(rows) {
    let r = rows.map(x => x.slice()); const gk = r.shift();
    if (r[0].length === 3 && r[1] && r[1].length >= 4) { const m = r[1]; const lw = m.shift(), rw = m.pop(); r[0] = [lw, ...r[0], rw]; if (!m.length) r.splice(1, 1); }
    const D = r[0].length, F = r[r.length - 1].length;
    let f, sizes;
    if (D === 4) { if (F === 1) { f = '4-2-3-1'; sizes = [1, 4, 2, 3, 1]; } else if (F === 2) { f = '4-4-2'; sizes = [1, 4, 4, 2]; } else { f = '4-3-3'; sizes = [1, 4, 3, 3]; } }
    else if (D === 5) { if (F === 1) { f = '5-4-1'; sizes = [1, 5, 4, 1]; } else { f = '5-3-2'; sizes = [1, 5, 3, 2]; } }
    else { f = '4-3-3'; sizes = [1, 4, 3, 3]; }
    return { f, sizes, flat: [...gk, ...r.flat()] };
  }
  function slotsOrdered(sizes) {
    const s = [...document.querySelectorAll('.choose-slot-btn[data-slot]')].map(b => ({ b, slot: b.dataset.slot, top: parseFloat(b.style.top), left: parseFloat(b.style.left) }));
    s.sort((a, b) => b.top - a.top); const out = []; let i = 0;
    for (const n of sizes) { const ch = s.slice(i, i + n).sort((a, b) => a.left - b.left); out.push(...ch.map(x => x.slot)); i += n; }
    return out;
  }
  const posFor = (k, sizes) => { if (k === 0) return 'Portero'; if (k <= sizes[1]) return 'Defensa'; if (k >= 11 - sizes[sizes.length - 1]) return 'Delantero'; return 'Mediocampista'; };
  async function reset() {
    const on = [...document.querySelectorAll('#campoAlineacion .player-on-field')].filter(e => e.offsetParent !== null);
    if (on.length) { const rb = document.getElementById('resetFieldBtn'); if (!rb) return; const oc = window.confirm; window.confirm = () => true; rb.click(); await sleep(1500);
      const cb = document.getElementById('confirmResetBtn'); if (cb && cb.offsetParent !== null) { cb.click(); await sleep(1500); } window.confirm = oc; }
  }
  async function fill(rows, opts = {}) {
    const log = { unmatched: [], amb: [], doubt: [] };
    await reset();
    const { f, sizes, flat } = formation(rows);
    document.getElementById('tacticaSelector').tomselect.setValue(f); await sleep(1200);
    const order = slotsOrdered(sizes); log.formation = f;
    // (7/12) Predicted11 desa la posició de la cantonada de dalt a l'esquerra del botó de la casella (no el centre), i
    // amb la finestra petita del bot els jugadors quedaven desplaçats (46-85 en lloc de 50-87): es desa la de la tàctica
    if (!window.__p11fetch) {
      window.__p11fetch = window.fetch;
      window.fetch = function (u, o) {
        try {
          const m = typeof u === 'string' && u.match(/^(.*\/respuestas\/set\/p11\/[^/]+\/[^/]+\/)(\d+)(\/\d+\/POS\/)[\d.]+-[\d.]+$/);
          const tac = (window.tacticasData || {})[document.getElementById('tacticaSelector')?.value];
          const c = m && tac && tac[Number(m[2]) - 1];
          if (c) u = m[1] + m[2] + m[3] + c.x + '-' + c.y;
        } catch (e) {}
        return window.__p11fetch.call(this, u, o);
      };
    }
    const used = new Set(); const placed = [];
    for (let k = 0; k < flat.length; k++) {
      const p = flat[k]; const btn = document.querySelector('.choose-slot-btn[data-slot="' + order[k] + '"]');
      if (!btn) { log.unmatched.push(p.name + ' (no slot)'); continue; }
      btn.click(); await sleep(700);
      // (7/12) Yáñez, Escandell i Fraga «no trobats» amb el mateix nom a Predicted11: la llista encara no havia carregat
      let list = items(), m = match(p.name, list, used, posFor(k, sizes));
      for (let t = 0; t < 4 && !(m.x && m.s >= 75) && !m.amb; t++) { await sleep(800); list = items(); m = match(p.name, list, used, posFor(k, sizes)); }
      // nom semblant però no idèntic (decisió del David, 4/11): no es posa fins que el David el confirmi (/p11 A = B)
      let doubtful = null;
      if (m.x && m.s < 75) { log.doubt.push(p.name + '=' + m.x.nombre); doubtful = m; m = { none: true }; }
      if (!m.x && !m.amb && !doubtful) { // (10/12) no trobat: candidats de la mateixa posició amb algun mot que comenci igual (Matabuena → «Mata»), per als botons
        const want = posFor(k, sizes), st = toks(p.name).filter(t => t.length >= 3);
        const near = list.filter(x => !used.has(x.id) && x.pos === want && toks(x.nombre + ' ' + (x.corto || '')).some(t => t.length >= 3 && st.some(u => u.startsWith(t.slice(0, 4)) || t.startsWith(u.slice(0, 4)))));
        if (near.length) log.cands = (log.cands || []).concat(p.name + '=' + near.slice(0, 3).map(x => x.nombre.trim()).join('/'));
      }
      if (!m.x && (p.subs || []).length) { // no és a Predicted11: posar el suplent que indica SorareInside (i s'avisa el David)
         const m2 = match(p.subs[0].name, list, used, posFor(k, sizes)); if (m2.x && m2.s >= 75) { log.subbed = (log.subbed || []).concat(p.name + '→' + m2.x.nombre); m = m2; } }
      // (6/11) mai una casella buida: si no hi ha cap suplent segur, es posa el nom dubtós (i s'avisa)
      if (!m.x && doubtful) { m = doubtful; log.forced = (log.forced || []).concat(p.name + '→' + m.x.nombre); }
      if (m.x) { used.add(m.x.id); m.x.el.click(); placed.push({ si: p.name, p11: m.x.nombre, id: m.x.id, s: m.s }); await sleep(900); }
      else { if (m.amb) log.amb.push(p.name + ' → ' + m.amb.join(' / ')); else log.unmatched.push(p.name);
        document.getElementById('closePlayerSelector')?.click();
        document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })); await sleep(500); }
    }
    log.placed = placed; return log;
  }
  async function setIcon(id, label) {
    const card = [...document.querySelectorAll('#campoAlineacion .player-on-field[data-id="' + id + '"]')].find(e => e.offsetParent !== null); if (!card) return 'nocard';
    card.querySelector('.p11-player-icon').click(); await sleep(600);
    const opt = [...document.querySelectorAll('.p11-icon-menu__option')].find(o => o.offsetParent !== null && o.textContent.trim() === label);
    if (!opt) return 'noopt'; opt.click(); await sleep(1200);
    document.querySelector('.p11-icon-menu__close')?.click(); return 'ok';
  }
  // Normes d'emoticones del David.
  function pickIcons(placed, golOv) {
    const cmp = (a, b) => (b.ps - a.ps) || ((b.pct || 0) - (a.pct || 0)) || ((a.nsubs || 0) - (b.nsubs || 0));
    const P = placed.filter(p => p.ps != null);
    const maxG = Math.max(0, ...placed.map(p => p.goals || 0));
    let gol = null, rec = null;
    if (maxG > 0) { const top = placed.filter(p => (p.goals || 0) === maxG).sort((a, b) => cmp({ ...a, ps: a.ps ?? -1 }, { ...b, ps: b.ps ?? -1 }));
      if (top.length > 1 && top[0].ps != null) { rec = top[0]; gol = top[1]; } else { gol = top[0]; } }
    if (!gol && golOv) { gol = placed.find(p => p.si === golOv || p.p11 === golOv) || null; }
    if (!gol) { const maxRow = Math.max(...placed.map(p => p.row ?? 0)); let fw = placed.filter(p => (p.row ?? 0) === maxRow); if (fw.length === 2) { const it = items(); const dl = fw.filter(p => (it.find(x => x.id === p.id) || {}).pos === 'Delantero'); if (dl.length === 1) fw = dl; } gol = fw.length === 1 ? fw[0] : (fw.length === 3 ? fw[1] : fw.slice().sort((a, b) => cmp({ ...a, ps: a.ps ?? -1 }, { ...b, ps: b.ps ?? -1 }))[0]); }
    if (!rec) { rec = P.filter(p => p !== gol).sort(cmp)[0] || null; }
    const no = P.filter(p => p !== gol && p !== rec).sort((a, b) => (a.ps - b.ps) || ((a.pct || 0) - (b.pct || 0)) || ((b.nsubs || 0) - (a.nsubs || 0)))[0] || null;
    return { gol, rec, no };
  }
  async function icons(placed, golOv) {
    const { gol, rec, no } = pickIcons(placed, golOv); const r = {}; const want = {}; if (gol) want[gol.id] = 'Goleador'; if (rec) want[rec.id] = 'Recomendable'; if (no) want[no.id] = 'No recomendable';
    for (const card of [...document.querySelectorAll('#campoAlineacion .player-on-field')].filter(x => x.offsetParent !== null)) { const ic = card.querySelector('.p11-player-icon'); if (ic && ic.dataset.icon && !want[card.dataset.id]) await setIcon(card.dataset.id, 'Sin icono'); }
    if (gol) r.Goleador = gol.p11 + ' ' + await setIcon(gol.id, 'Goleador');
    if (rec) r.Recomendable = rec.p11 + ' ' + await setIcon(rec.id, 'Recomendable');
    if (no) r['No recomendable'] = no.p11 + ' ' + await setIcon(no.id, 'No recomendable');
    return r;
  }
  function state() {
    const on = [...document.querySelectorAll('#campoAlineacion .player-on-field')].filter(e => e.offsetParent !== null);
    // (7/12) jugadors fora de les posicions de la tàctica (desats amb la posició de la cantonada del botó)
    const tac = (window.tacticasData || {})[document.getElementById('tacticaSelector')?.value] || [];
    const off = tac.length ? on.filter(e => { const x = parseFloat(e.style.left), y = parseFloat(e.style.top);
      return !tac.some(c => Math.abs(c.x - x) < 1.5 && Math.abs(c.y - y) < 1.5); }).length : 0;
    return { tactic: document.getElementById('tacticaSelector')?.value, n: on.length, off, icons: on.filter(e => e.querySelector('.p11-player-icon')?.dataset.icon).length,
      names: on.map(e => e.dataset.id) };
  }
  // Omple un equip. entry = {rows}, prev = {sig, placed} desat de l'última vegada (o null).
  async function runTeam(entry, prev, golOv) {
    const sig = entry.rows.map(r => r.map(p => p.name).join(',')).join('|');
    const st = state(); let res = prev && prev.placed ? prev : null; let msg = '';
    if (!res || prev.sig !== sig || st.tactic === 'Manual' || st.n < 11 || st.off > 0) {
      const log = await fill(entry.rows, {});
      res = { sig, formation: log.formation, placed: log.placed }; msg = 'FILLED ' + log.formation + ' ' + log.placed.length + (log.unmatched.length ? ' UN:' + log.unmatched.join(',') : '') + (log.amb.length ? ' AMB:' + log.amb.join(',') : '') + (log.subbed ? ' SUBSTITUT:' + log.subbed.join(',') : '') + (log.doubt.length ? ' DUBTE:' + log.doubt.join('|') : '') + (log.forced ? ' FORÇAT:' + log.forced.join('|') : '') + (log.cands ? ' CANDS:' + log.cands.join('|') : '');
    }
    if (!res.placed || res.placed.length < 11) { res.msg = (msg || '') + ' (icones no tocades: onze incomplet)'; return res; }
    const flat = entry.rows.flat();
    const placed = res.placed.map(p => { const d = flat.find(x => x.name === p.si) || {}; return { ...p, ps: d.ps ?? null, goals: d.goals || 0, pct: d.pct, nsubs: (d.subs || []).length, row: d.row }; });
    res.icons = await icons(placed, golOv);
    res.msg = msg; return res;
  }
  // Si en recarregar surt "Manual", tornar a posar la tàctica.
  async function fixTactic(f) { const sel = document.getElementById('tacticaSelector'); const before = sel.value; if (before === 'Manual' && f) { sel.tomselect.setValue(f); await sleep(3500); } return before + '->' + sel.value; }
  // Quiniela: picks = [[local, visitant, gols_local, gols_visitant], ...]. Clics sense esperes (molt més ràpid).
  function quiniela(picks, dry, strict) {
    const n2 = s => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]/g, '');
    const STOP = new Set(['fc', 'cf', 'ac', 'sc', 'afc', 'cd', 'ud', 'rc', 'ss', 'us', 'calcio', 'club', 'de', 'real', 'r', 'sd', 'ad', 'the']);
    const toks = s => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9 ]+/g, ' ').split(/\s+/).filter(w => w && !STOP.has(w));
    // paraules en comú (els noms escurçats compten: «Nott» = «Nottingham», mínim 4 lletres) i la «B» del filial ha de coincidir
    const tsc = (name, xt) => { const t = toks(name); const b1 = t.includes('b'), b2 = xt.includes('b'); if (b1 !== b2) return 0;
      return t.filter(w => w !== 'b' && xt.some(y => y === w || (w.length >= 4 && y.length >= 4 && (y.startsWith(w) || w.startsWith(y))))).length; };
    const boxes = [...document.querySelectorAll('.partido-quiniela')].map(b => { const L = b.querySelector('.equipo-local .equipo-nombre').textContent, V = b.querySelector('.equipo-visitante .equipo-nombre').textContent;
      return { b, l: n2(L), v: n2(V), lt: toks(L), vt: toks(V) }; });
    const log = [];
    for (const [h, a, gh, ga] of picks) { const H = n2(h), A = n2(a);
      // primer el nom sencer (com abans); si no, per paraules: «R. Sociedad B» = «Real Sociedad B», «Nott. Forest» = «Nott'm Forest»
      let bx = boxes.find(x => (x.l.includes(H) || H.includes(x.l)) && (x.v.includes(A) || A.includes(x.v)));
      if (!bx) { let best = 0; for (const x of boxes) { const sc = Math.min(tsc(h, x.lt), tsc(a, x.vt)); if (sc > best) { best = sc; bx = x; } } }
      // si un dels dos noms no s'assembla gens («Club Brugge» = «Brujas»), n'hi ha prou amb l'altre si només hi ha un partit possible
      if (dry) { if (bx) log.push('OK'); continue; } // (11/12) només comptar (triar la competició d'una taula sense capçalera)
      // (11/12) només si l'altre equip no juga cap altre partit de la quiniela (error: «Elche - Sevilla» → Elche - Deportivo,
      // «Málaga - Barcelona» → Villarreal - Barcelona) i mai a les quinieles d'una altra competició (strict)
      if (!bx && !strict) { const one = boxes.filter(x => x.l === H || x.v === A || (H.length >= 3 && x.l.includes(H)) || (A.length >= 3 && x.v.includes(A)));
        if (one.length === 1) { const x = one[0]; const other = (x.l === H || (H.length >= 3 && x.l.includes(H))) ? a : h;
          if (!boxes.some(y => y !== x && (tsc(other, y.lt) > 0 || tsc(other, y.vt) > 0))) bx = x; } }
      if (!bx) { log.push('NOMATCH ' + h + '-' + a); continue; }
      const st = [...bx.b.querySelectorAll('.stepper-container')];
      for (const [c, t] of [[st[0], gh], [st[1], ga]]) { const inp = c.querySelector('input'); const btn = s => [...c.querySelectorAll('.stepper-btn')].find(b => b.textContent.trim() === s);
        for (let i = 0; i < 12; i++) { const v = inp.value; const n = v === '-' ? -1 : +v; if (n === t) break; (n < t ? btn('+') : btn('–')).click(); } }
      log.push(h + ' ' + st[0].querySelector('input').value + '-' + st[1].querySelector('input').value + ' ' + a); }
    return log;
  }
  return { fill, icons, pickIcons, state, match, items, runTeam, fixTactic, quiniela };
})();
