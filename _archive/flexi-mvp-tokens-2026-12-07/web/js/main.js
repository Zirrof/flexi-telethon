// App controller: state, rendering, actions. No framework, no build step.
import { api } from './api.js';
import { coin, icon } from './icons.js';
import { esc, int } from './format.js';
import * as M from './views/member.js';
import { backstage } from './views/backstage.js';
import { provider } from './views/provider.js';

const { TOKENS } = M;
const app = document.getElementById('app');

const state = {
  mode: 'member',
  members: [],
  catalog: null,
  matrix: null,
  memberId: 'noura',
  wallet: null,
  insights: null,
  ledger: [],
  tab: 'home',
  swap: { from: 'local_min', amount: 100, to: 'social', toUnits: null },
  quote: null,
  quoteError: null,
  sheet: null,
  lastTx: null,
  toast: null,
  openWhy: null,
  busy: false,
  calc: { from: 'intl_min', amount: 60 },
  overview: null,
  rateDraft: null,
  prevRates: null,
  rateError: null,
  matrixMode: 'mid',
  giftSent: {},
};

// ----------------------------------------------------------------- context
let ctx;
function buildCtx() {
  const map = Object.fromEntries(state.catalog.features.map((f) => [f.id, f]));
  // The customer's spare credit is spoken as extra local minutes (1 token = 1 local minute).
  map[TOKENS] = {
    id: TOKENS, name: 'دقائق إضافية', short: 'إضافية', icon: 'gift', kind: 'extra',
    unit: 'min', unit_ar: 'دقيقة', unit_ar_pl: 'دقائق', qty_suffix: 'محلية إضافية',
    list_price: state.catalog.face_value_sar, rate: { sell: 1, buy: 1, tier: 'green', fee_pct: 0 },
  };
  ctx = { f: (id) => map[id], order: state.catalog.features.map((f) => f.id) };
}

// ----------------------------------------------------------------- rendering
const AVATAR = { noura: '#FBE7B5', khaled: '#DDEFE3', fahad: '#F6DCD6' };

function topbar() {
  const featured = state.members.filter((m) => m.featured);
  return `
  <header class="topbar">
    <div class="brand">${coin()}<span>Flexi</span><small>بدّل · محفظة المزايا الذكية</small></div>
    ${state.mode === 'member' ? `<div class="personas" role="group" aria-label="شخصيات العرض">${featured.map((m) => `
      <button class="persona" data-action="persona" data-id="${m.id}" aria-pressed="${m.id === state.memberId}">
        <span class="avatar" style="background:${AVATAR[m.id] || '#E9E3D6'}">${esc(m.name[0])}</span>
        <span class="meta"><b>${esc(m.name)}</b><span>${esc(m.tagline)}</span></span>
      </button>`).join('')}</div>` : ''}
    <div class="spacer"></div>
    <div class="segmented" role="group" aria-label="العرض">
      <button data-action="mode" data-mode="member" aria-pressed="${state.mode === 'member'}">العميل</button>
      <button data-action="mode" data-mode="provider" aria-pressed="${state.mode === 'provider'}">المزوّد</button>
    </div>
    <button class="icon-btn" data-action="reset" title="إعادة العرض من البداية" aria-label="إعادة العرض">${icon('reset')}</button>
  </header>`;
}

let renderedTab = null;
function render() {
  const scroll = document.getElementById('scroll');
  const keep = scroll && renderedTab === state.tab ? scroll.scrollTop : 0;
  app.innerHTML = topbar() + (state.mode === 'member'
    ? `<div class="stage">${M.phone(state, ctx)}${backstage(state, ctx)}</div>`
    : provider(state, ctx));
  const next = document.getElementById('scroll');
  if (next) next.scrollTop = keep;
  renderedTab = state.tab;
  revealPicks();
  history.replaceState(null, '', state.mode === 'provider' ? '#provider' : `#member/${state.memberId}`);
}

// Keep the selected chip visible inside horizontally scrolling pickers.
function revealPicks() {
  document.querySelectorAll('.picker').forEach((p) => {
    const sel = p.querySelector('[aria-pressed="true"]');
    if (!sel) return;
    const pr = p.getBoundingClientRect();
    const sr = sel.getBoundingClientRect();
    if (sr.left < pr.left || sr.right > pr.right) p.scrollLeft += sr.left - pr.left - (pr.width - sr.width) / 2;
  });
}

function renderBackstage() {
  const el = document.querySelector('.backstage');
  if (el) el.outerHTML = backstage(state, ctx);
}

function renderQuote() {
  const q = document.getElementById('swap-quote');
  if (q) q.innerHTML = M.swapQuote(state, ctx);
  const to = document.getElementById('to-amount');
  if (to) to.innerHTML = M.toAmount(state, ctx);
  renderBackstage();
}

function renderSheet() {
  const layer = document.getElementById('sheet-layer');
  if (layer) layer.innerHTML = M.sheet(state, ctx);
  renderBackstage();
}

let toastTimer;
function showToast(text, gift = true) {
  state.toast = { text, gift };
  const layer = document.getElementById('toast-layer');
  if (layer) layer.innerHTML = M.toast(state);
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    state.toast = null;
    const l = document.getElementById('toast-layer');
    if (l) l.innerHTML = '';
  }, 2800);
}

// ----------------------------------------------------------------- data
async function loadMember(id) {
  const [wallet, insights, ledger] = await Promise.all([api.wallet(id), api.insights(id), api.ledger(id)]);
  if (id !== state.memberId) return;
  Object.assign(state, { wallet, insights, ledger });
}

async function loadProvider() {
  const [overview, catalog, matrix] = await Promise.all([api.overview(), api.catalog(), api.matrix()]);
  Object.assign(state, { overview, catalog, matrix });
  buildCtx();
}

// ----------------------------------------------------------------- swap logic
function row(fid) { return state.wallet?.features.find((r) => r.feature === fid); }

function canGive(fid) {
  if (fid === TOKENS) return state.wallet.tokens.balance > 0;
  return (row(fid)?.max_convertible || 0) >= 1;
}

function defaultAmount(fid) {
  const max = row(fid)?.max_convertible || 0;
  return Math.max(1, Math.min(max, Math.round(max / 2)));
}

/** A sensible destination for `from`: a free swap (cheap for us, so "مجاني" for them) when there is one. */
function defaultTo(from) {
  const others = ctx.order.filter((id) => id !== from);
  return others.find((id) => ctx.f(id).rate.tier === 'green' && id !== 'local_min') || others[0];
}

/** Smallest give-amount of `from` that buys `units` of `to` (capped by what can be given). */
function amountFor(from, to, units) {
  const max = row(from)?.max_convertible || 0;
  const need = Math.ceil((units * ctx.f(to).rate.buy) / ctx.f(from).rate.sell);
  return Math.max(1, Math.min(max, need));
}

function initSwap() {
  const top = state.insights?.suggestions.find((x) => x.action?.type === 'exchange' && !x.provider_only);
  if (top) {
    state.swap = { from: top.action.from, amount: top.action.amount, to: top.action.to, toUnits: top.action.to_units };
    return;
  }
  const first = state.wallet.features.find((r) => r.max_convertible >= 1);
  state.swap = first
    ? { from: first.feature, amount: defaultAmount(first.feature), to: defaultTo(first.feature), toUnits: null }
    : { from: TOKENS, amount: null, to: 'voucher', toUnits: 1 };
}

let quoteTimer;
let quoteSeq = 0;
function requestQuote(delay = 120) {
  clearTimeout(quoteTimer);
  quoteTimer = setTimeout(async () => {
    const seq = ++quoteSeq;
    try {
      const q = await api.quote(state.memberId, swapBody());
      if (seq !== quoteSeq) return;
      state.quote = q;
      state.quoteError = null;
    } catch (e) {
      if (seq !== quoteSeq) return;
      state.quote = null;
      state.quoteError = e;
    }
    renderQuote();
  }, delay);
}

function swapBody() {
  const s = state.swap;
  return { from: s.from, amount: s.from === TOKENS ? null : s.amount, to: s.to, to_units: s.toUnits };
}

function openSwap() {
  state.tab = 'swap';
  state.quote = null;
  state.quoteError = null;
  render();
  requestQuote(0);
}

async function runExchange(body, label) {
  if (state.busy) return;
  state.busy = true;
  renderSheet();
  try {
    const out = await api.exchange(state.memberId, body);
    state.wallet = out.wallet;
    state.lastTx = out.transaction;
    const [insights, ledger] = await Promise.all([api.insights(state.memberId), api.ledger(state.memberId)]);
    Object.assign(state, { insights, ledger });
    state.sheet = { type: 'done', tx: out.transaction };
    state.quote = null;
    if (state.tab === 'swap') initSwap();
    render();
    if (state.tab === 'swap') requestQuote(0);
  } catch (e) {
    showToast(e.message || label, false);
  } finally {
    state.busy = false;
    renderSheet();
  }
}

// ----------------------------------------------------------------- actions
const actions = {
  async persona({ id }) {
    if (id === state.memberId) return;
    state.memberId = id;
    Object.assign(state, { tab: 'home', sheet: null, quote: null, quoteError: null, lastTx: null, openWhy: null });
    await loadMember(id);
    render();
  },
  async mode({ mode }) {
    state.mode = mode;
    window.scrollTo(0, 0);
    state.sheet = null;
    if (mode === 'provider') await loadProvider();
    else await loadMember(state.memberId);
    render();
  },
  async reset() {
    await api.reset();
    Object.assign(state, { tab: 'home', sheet: null, quote: null, quoteError: null, lastTx: null, giftSent: {}, rateDraft: null, prevRates: null, rateError: null });
    await Promise.all([loadProvider(), loadMember(state.memberId)]);
    render();
    showToast('رجع العرض لبدايته', false);
  },
  tab({ tab }) {
    if (tab === state.tab) return;
    state.tab = tab;
    if (tab === 'swap') { initSwap(); openSwap(); return; }
    render();
  },
  why({ id }) {
    state.openWhy = state.openWhy === id ? null : id;
    render();
  },
  'open-suggestion'({ id }) {
    const sg = state.insights.suggestions.find((x) => x.id === id);
    if (!sg) return;
    state.sheet = { type: 'confirm', suggestion: sg };
    renderSheet();
  },
  'accept-suggestion'() {
    const a = state.sheet.suggestion.action;
    runExchange({ from: a.from, amount: a.amount, to: a.to, to_units: a.to_units }, 'تعذر التبديل');
  },
  'edit-suggestion'() {
    const a = state.sheet.suggestion.action;
    state.sheet = null;
    state.swap = { from: a.from, amount: a.amount, to: a.to, toUnits: a.to_units };
    openSwap();
  },
  'swap-from'({ feature }) {
    if (!canGive(feature)) { showToast('ما عندك رصيد قابل للتبديل من هذه الميزة', false); return; }
    state.swap = feature === TOKENS
      ? { from: TOKENS, amount: null, to: defaultTo(TOKENS), toUnits: 1 }
      : { from: feature, amount: defaultAmount(feature), to: defaultTo(feature), toUnits: null };
    openSwap();
  },
  'swap-to'({ feature }) {
    // Add a feature the plan doesn't include: give from whatever has the most to spare.
    const from = canGive('local_min') ? 'local_min' : state.wallet.features.find((r) => r.max_convertible >= 1)?.feature;
    if (!from) { showToast('ما عندك رصيد قابل للتبديل', false); return; }
    state.swap = { from, amount: amountFor(from, feature, 1), to: feature, toUnits: 1 };
    openSwap();
  },
  'pick-from'({ feature }) {
    const s = state.swap;
    s.from = feature;
    s.amount = feature === TOKENS ? null : defaultAmount(feature);
    if (s.to === feature) s.to = defaultTo(feature);
    s.toUnits = feature === TOKENS ? 1 : null;
    openSwap();
  },
  'pick-to'({ feature }) {
    const s = state.swap;
    s.to = feature;
    s.toUnits = s.from === TOKENS ? 1 : null;
    openSwap();
  },
  flip() {
    const s = state.swap;
    if (s.from === TOKENS) return;
    if (!canGive(s.to)) { showToast(`ما عندك رصيد من ${ctx.f(s.to).name} تبدّله`, false); return; }
    const next = { from: s.to, to: s.from };
    s.from = next.from;
    s.to = next.to;
    s.amount = s.from === TOKENS ? null : defaultAmount(s.from);
    s.toUnits = s.from === TOKENS ? 1 : null;
    openSwap();
  },
  'to-step'({ step }) {
    const base = state.quote?.to.units ?? state.swap.toUnits ?? 1;
    state.swap.toUnits = Math.max(1, base + Number(step));
    requestQuote(60);
  },
  'to-auto'() {
    state.swap.toUnits = null;
    requestQuote(0);
  },
  'confirm-swap'() {
    runExchange(swapBody(), 'تعذر التبديل');
  },
  'close-sheet'() {
    state.sheet = null;
    renderSheet();
  },
  'calc-from'({ feature }) {
    state.calc.from = feature;
    render();
  },
  'matrix-mode'({ mode }) {
    state.matrixMode = mode;
    render();
  },
  async 'send-gift'({ member, tokens }) {
    const id = member || state.memberId;
    if (state.busy) return;
    state.busy = true;
    try {
      const out = await api.gift(id, Number(tokens));
      state.giftSent[id] = true;
      if (id === state.memberId) {
        state.wallet = out.wallet;
        state.insights = await api.insights(id);
        state.ledger = await api.ledger(id);
      }
      if (state.mode === 'provider') await loadProvider();
      render();
      if (state.mode === 'member') showToast(`وصلتك هدية: ${M.extraMin(ctx, Number(tokens))} من Flexi`);
    } catch (e) {
      showToast(e.message, false);
    } finally {
      state.busy = false;
    }
  },
  async 'save-rates'() {
    const draft = state.rateDraft || {};
    const features = {};
    Object.entries(draft).forEach(([k, v]) => { if (k !== 'guard') features[k] = v; });
    const before = Object.fromEntries(state.catalog.features.map((f) => [f.id, f.rate.sell]));
    state.busy = true;
    try {
      await api.updateRateCard({ features, ...(draft.guard != null ? { max_cost_per_token: draft.guard } : {}) });
      await loadProvider();
      state.prevRates = before;
      state.rateDraft = null;
      state.rateError = null;
    } catch (e) {
      state.rateError = e.message;
    } finally {
      state.busy = false;
      render();
    }
  },
};

// ----------------------------------------------------------------- events
document.addEventListener('click', (ev) => {
  const el = ev.target.closest('[data-action]');
  if (!el || el.disabled) return;
  const fn = actions[el.dataset.action];
  if (!fn) return;
  if (el.dataset.self && ev.target !== el) return; // overlay: only direct clicks close
  fn({ ...el.dataset });
});

document.addEventListener('input', (ev) => {
  const el = ev.target;
  switch (el.dataset.input) {
    case 'amount': {
      const n = Number(el.value);
      state.swap.amount = n;
      const f = ctx.f(state.swap.from);
      const big = document.getElementById('amount-big');
      const eq = document.getElementById('amount-eq');
      if (big) big.textContent = int(n);
      if (eq) eq.textContent = M.eqLocal(ctx, f, n);
      requestQuote(90);
      break;
    }
    case 'calc': {
      state.calc.amount = Math.max(0, Number(el.value) || 0);
      const res = document.getElementById('calc-results');
      if (res) res.innerHTML = M.calcResults(state, ctx);
      break;
    }
    case 'guard':
      state.rateDraft = { ...(state.rateDraft || {}), guard: Number(el.value) };
      el.classList.add('changed');
      break;
    case 'rate': {
      const d = state.rateDraft || {};
      const fid = el.dataset.feature;
      d[fid] = { ...(d[fid] || {}), [el.dataset.field]: Number(el.value) };
      state.rateDraft = d;
      el.classList.add('changed');
      break;
    }
    default:
  }
});

document.addEventListener('keydown', (ev) => {
  if (ev.key === 'Escape' && state.sheet) {
    state.sheet = null;
    renderSheet();
  }
});

// ----------------------------------------------------------------- boot
async function boot() {
  try {
    const [members, catalog, matrix] = await Promise.all([api.members(), api.catalog(), api.matrix()]);
    Object.assign(state, { members, catalog, matrix });
    buildCtx();
    const [mode, id] = location.hash.replace('#', '').split('/');
    if (id && members.some((m) => m.id === id)) state.memberId = id;
    if (mode === 'provider') {
      state.mode = 'provider';
      await loadProvider();
    }
    await loadMember(state.memberId);
    render();
  } catch (e) {
    app.innerHTML = `<div class="boot"><b>تعذر تشغيل Flexi</b><span>${esc(e.message)}</span><span class="subtle">تأكد أن الخادم شغال: python3 server/main.py</span></div>`;
  }
}

boot();
