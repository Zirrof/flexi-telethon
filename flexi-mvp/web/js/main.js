// App controller: state, rendering, actions. No framework, no build step.
import { api } from './api.js';
import { icon, mark } from './icons.js';
import { UNL, date, days, esc, int, sar } from './format.js';
import * as M from './views/member.js';
import { operator, bizResults } from './views/operator.js';

const app = document.getElementById('app');
const EMPTY_TOPUP = () => ({ data_gb: 0, local_min: 0, intl_min: 0 });

const state = {
  mode: 'member',
  members: [],
  catalog: null,
  memberId: 'reem',
  account: null,
  tab: 'home',
  draft: null,
  draftQ: null,
  draftErr: null,
  topup: EMPTY_TOPUP(),
  topupQ: null,
  topupErr: null,
  sheet: null,
  openWhy: null,
  busy: false,
  toast: null,
  overview: null,
  rateDraft: {},
  rateErr: null,
  biz: { subs: 100000, topups: 0.5 },
};

let ctx;
function buildCtx() {
  const c = state.catalog;
  ctx = { operator: c.operator, raw: c.raw, platform_share: c.platform_share };
}

// ----------------------------------------------------------------- rendering
function topbar() {
  const now = state.catalog?.now || state.account?.now;
  return `
  <header class="topbar">
    <div class="brand">${mark()}<span>Flexi</span><small>داخل تطبيق ${esc(ctx.operator.name_ar)}</small></div>
    ${state.mode === 'member' ? `<div class="personas" role="group" aria-label="شخصيات العرض">${state.members.map((m) => `
      <button class="persona" data-action="persona" data-id="${m.id}" aria-pressed="${m.id === state.memberId}">
        <span class="avatar" style="background:${m.color || '#E9E3D6'}">${esc(m.name[0])}</span>
        <span class="meta"><b>${esc(m.name)}</b><span>${esc(m.tagline)}</span></span>
      </button>`).join('')}</div>` : ''}
    <div class="spacer"></div>
    <div class="clock" title="تاريخ العرض">
      ${icon('calendar')}<span>${now ? date(now) : ''}${state.catalog?.demo_day ? ` <small>(بعد ${days(state.catalog.demo_day)})</small>` : ''}</span>
      <button class="btn btn-ghost btn-sm" data-action="advance" data-days="14" ${state.busy ? 'disabled' : ''}>${icon('forward')} بعد أسبوعين</button>
    </div>
    <div class="segmented" role="group" aria-label="العرض">
      <button data-action="mode" data-mode="member" aria-pressed="${state.mode === 'member'}">العميل</button>
      <button data-action="mode" data-mode="operator" aria-pressed="${state.mode === 'operator'}">الشركة</button>
    </div>
    <button class="icon-btn" data-action="reset" title="إعادة العرض من البداية" aria-label="إعادة العرض">${icon('reset')}</button>
  </header>`;
}

function operatorModal() {
  if (state.mode !== 'operator' || state.sheet?.type !== 'invoice' || !state.sheet.invoice) return '';
  return `<div class="modal" data-action="close-sheet" data-self="1"><div class="modal-card" role="dialog" aria-modal="true">
    ${M.invoicePaper(state.sheet.invoice)}
    <button class="btn btn-primary btn-block" data-action="close-sheet">إغلاق</button></div></div>`;
}

let renderedKey = null;
function render() {
  const scroll = document.getElementById('scroll');
  const key = `${state.memberId}:${state.tab}`;
  const keep = scroll && renderedKey === key ? scroll.scrollTop : 0;
  const keepPage = window.scrollY;
  app.innerHTML = topbar() + (state.mode === 'member'
    ? `<div class="stage">${M.phone(state, ctx)}</div>`
    : operator(state, ctx) + `<div id="modal-layer">${operatorModal()}</div>`);
  const next = document.getElementById('scroll');
  if (next) next.scrollTop = keep;
  if (state.mode === 'operator') window.scrollTo(0, keepPage);
  renderedKey = key;
  history.replaceState(null, '', state.mode === 'operator' ? '#operator' : `#member/${state.memberId}`);
}

function renderScreen() {
  const scroll = document.getElementById('scroll');
  if (!scroll) { render(); return; }
  const keep = scroll.scrollTop;
  scroll.innerHTML = M.screen(state, ctx);
  scroll.scrollTop = keep;
  document.querySelectorAll('.tabbar .tab').forEach((t) => {
    if (t.dataset.tab === state.tab) t.setAttribute('aria-current', 'page');
    else t.removeAttribute('aria-current');
  });
}

function renderSheet() {
  if (state.mode === 'operator') {
    const layer = document.getElementById('modal-layer');
    if (layer) layer.innerHTML = operatorModal();
    return;
  }
  const layer = document.getElementById('sheet-layer');
  if (layer) layer.innerHTML = M.sheet(state, ctx);
}

const set = (id, html) => { const el = document.getElementById(id); if (el) el.innerHTML = html; };

/** In-place update of the builder after a new quote (keeps the slider under the finger). */
function renderDraftQuote() {
  const lines = state.draftQ?.quote.lines || [];
  const price = (id) => { const l = lines.find((x) => x.id === id); return l ? sar(l.amount) : sar(0); };
  set('bp-data_gb', price('data_gb'));
  set('bp-local_min', price('local_min'));
  set('bp-intl_min', price('intl_min'));
  set('plan-summary', M.planSummary(state));
  set('plan-cta', M.planCta(state));
}

function renderTopupQuote() {
  set('topup-summary', M.topupSummary(state));
  set('topup-cta', M.topupCta(state));
}

function valueHtml(res, v) {
  if (res === 'data_gb') return `${int(v)} <small>جيجا</small>`;
  return v ? `${int(v)} <small>دقيقة</small>` : 'بدون';
}

let toastTimer;
function showToast(text, ic = 'check') {
  state.toast = { text, icon: ic };
  set('toast-layer', M.toast(state));
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    state.toast = null;
    set('toast-layer', '');
  }, 3200);
}

// ----------------------------------------------------------------- data
async function loadAccount(id) {
  const account = await api.account(id);
  if (id !== state.memberId) return;
  state.account = account;
}

async function loadCatalog() {
  state.catalog = await api.catalog();
  buildCtx();
}

async function loadOperator() {
  state.overview = await api.overview();
}

// ----------------------------------------------------------------- plan draft
function startDraft() {
  const a = state.account;
  const base = a.status === 'active' ? (a.subscription.next_spec || a.subscription.spec) : a.sizing.spec;
  state.draft = { data_gb: base.data_gb, local_min: base.local_min, intl_min: base.intl_min };
  state.draftQ = null;
  state.draftErr = null;
  requestDraftQuote(0);
}

let draftTimer;
let draftSeq = 0;
function requestDraftQuote(delay = 90) {
  clearTimeout(draftTimer);
  draftTimer = setTimeout(async () => {
    const seq = ++draftSeq;
    try {
      const q = await api.quote(state.draft);
      if (seq !== draftSeq) return;
      state.draftQ = q;
      state.draftErr = null;
    } catch (e) {
      if (seq !== draftSeq) return;
      state.draftQ = null;
      state.draftErr = e.message;
    }
    renderDraftQuote();
  }, delay);
}

// ----------------------------------------------------------------- top-up draft
function startTopup(spec) {
  const sub = state.account.subscription;
  const t = EMPTY_TOPUP();
  if (spec) Object.assign(t, spec);
  else if (state.account.suggestions?.topup) Object.assign(t, state.account.suggestions.topup.spec);
  else if (!sub.unl_topup.active) t.data_gb = 1;
  state.topup = t;
  state.topupQ = null;
  state.topupErr = null;
  requestTopupQuote(0);
}

let topupTimer;
let topupSeq = 0;
function requestTopupQuote(delay = 80) {
  clearTimeout(topupTimer);
  const seq = ++topupSeq;
  if (!Object.values(state.topup).some((v) => v === UNL || v > 0)) {
    state.topupQ = null;
    state.topupErr = 'اختر كمية تشحنها';
    renderTopupQuote();
    return;
  }
  topupTimer = setTimeout(async () => {
    try {
      const q = await api.topupQuote(state.memberId, state.topup);
      if (seq !== topupSeq) return;
      state.topupQ = q;
      state.topupErr = null;
    } catch (e) {
      if (seq !== topupSeq) return;
      state.topupQ = null;
      state.topupErr = e.message;
    }
    renderTopupQuote();
  }, delay);
}

function goTab(tab) {
  state.tab = tab;
  state.openWhy = null;
  if (tab === 'plan') startDraft();
  if (tab === 'topup' && state.account.status === 'active') startTopup();
  render();
}

// ----------------------------------------------------------------- actions
async function guarded(fn) {
  if (state.busy) return;
  state.busy = true;
  try {
    await fn();
  } catch (e) {
    showToast(e.message || 'صار خطأ', 'info');
  } finally {
    state.busy = false;
  }
}

const actions = {
  async persona({ id }) {
    if (id === state.memberId) return;
    state.memberId = id;
    Object.assign(state, { tab: 'home', sheet: null, openWhy: null, draft: null, draftQ: null, topupQ: null });
    await loadAccount(id);
    render();
  },
  async mode({ mode }) {
    if (mode === state.mode) return;
    state.mode = mode;
    state.sheet = null;
    window.scrollTo(0, 0);
    if (mode === 'operator') await loadOperator();
    else await loadAccount(state.memberId);
    render();
  },
  async reset() {
    await guarded(async () => {
      await api.reset();
      Object.assign(state, {
        tab: 'home', sheet: null, openWhy: null, draft: null, draftQ: null, draftErr: null,
        topup: EMPTY_TOPUP(), topupQ: null, topupErr: null, rateDraft: {}, rateErr: null,
      });
      await Promise.all([loadCatalog(), loadAccount(state.memberId), state.mode === 'operator' ? loadOperator() : null]);
    });
    render();
    showToast('رجع العرض لبدايته', 'reset');
  },
  async advance({ days }) {
    let out;
    await guarded(async () => {
      out = await api.advance(Number(days));
      await Promise.all([loadCatalog(), loadAccount(state.memberId), state.mode === 'operator' ? loadOperator() : null]);
    });
    if (!out) return;
    state.sheet = null;
    if (state.tab === 'plan') startDraft();
    if (state.tab === 'topup' && state.account.status === 'active') startTopup();
    render();
    const mine = out.renewals.filter((r) => r.member === state.memberId);
    const names = Object.fromEntries(state.members.map((m) => [m.id, m.name]));
    const msg = mine.length
      ? `مرّ أسبوعين، وتجددت باقتك بفاتورة جديدة ${sar(mine[mine.length - 1].total)}`
      : out.renewals.length
        ? `مرّ أسبوعين · تجددت باقة ${[...new Set(out.renewals.map((r) => names[r.member]))].join(' و')}`
        : 'مرّ أسبوعين من الاستخدام';
    showToast(msg, 'forward');
  },
  tab({ tab }) {
    if (tab === state.tab) return;
    goTab(tab);
  },
  'start-build'() { goTab('plan'); },
  why({ id }) {
    state.openWhy = state.openWhy === id ? null : id;
    renderScreen();
  },
  'use-topup'() {
    const sg = state.account.suggestions?.topup;
    state.tab = 'topup';
    state.openWhy = null;
    startTopup(sg?.spec);
    render();
  },
  async 'apply-resize'() {
    const sg = state.account.suggestions?.resize;
    if (!sg) return;
    let ok = false;
    await guarded(async () => {
      const out = await api.nextPlan(state.memberId, sg.spec);
      state.account = out.account;
      ok = true;
    });
    if (!ok) return;
    render();
    showToast(`تمام. من ${date(state.account.subscription.cycle.renews_on)} باقتك ${sar(state.account.subscription.next_quote?.total ?? sg.price_next)}`, 'calendar');
  },
  'open-pay'({ what }) {
    state.sheet = { type: 'pay', what };
    renderSheet();
  },
  async pay() {
    const what = state.sheet?.what;
    let out;
    renderSheetBusy(true);
    await guarded(async () => {
      out = what === 'plan'
        ? await api.subscribe(state.memberId, state.draft)
        : await api.topup(state.memberId, state.topup);
    });
    renderSheetBusy(false);
    if (!out) return;
    state.account = out.account;
    state.sheet = { type: 'invoice', invoice: out.invoice, fresh: true };
    if (what === 'plan') {
      state.tab = 'home';
      state.draft = null;
      state.draftQ = null;
    } else {
      state.tab = 'home';
      state.topup = EMPTY_TOPUP();
      state.topupQ = null;
    }
    await loadCatalog();
    render();
  },
  async 'save-next'() {
    let ok = false;
    await guarded(async () => {
      const out = await api.nextPlan(state.memberId, state.draft);
      state.account = out.account;
      ok = true;
    });
    if (!ok) return;
    const sub = state.account.subscription;
    set('plan-cta', M.planCta(state));
    showToast(sub.next_spec
      ? `محفوظة. تبدأ ${date(sub.cycle.renews_on)} بـ ${sar(sub.next_quote.total)}`
      : 'رجعت لباقتك الحالية', 'calendar');
  },
  'topup-unl'() {
    state.topup.data_gb = state.topup.data_gb === UNL ? 0 : UNL;
    renderScreen();
    requestTopupQuote(0);
  },
  'topup-step'({ res, step }) {
    const max = ctx.raw.topup_max[res === 'data_gb' ? 'data' : res];
    state.topup[res] = Math.max(0, Math.min(max, (state.topup[res] || 0) + Number(step)));
    renderScreen();
    requestTopupQuote();
  },
  async 'open-invoice'({ number }) {
    state.sheet = { type: 'invoice', invoice: null };
    renderSheet();
    try {
      state.sheet = { type: 'invoice', invoice: await api.invoice(number), fresh: false };
    } catch (e) {
      state.sheet = null;
      showToast(e.message, 'info');
    }
    renderSheet();
  },
  'close-sheet'() {
    state.sheet = null;
    renderSheet();
  },
  async 'save-rates'() {
    if (state.busy) return;
    let ok = false;
    state.busy = true;
    try {
      state.overview = await api.updateRateCard(state.rateDraft);
      await loadCatalog();
      ok = true;
      state.rateDraft = {};
      state.rateErr = null;
    } catch (e) {
      state.rateErr = `ما انحفظت الأسعار: ${e.message}`;
    } finally {
      state.busy = false;
    }
    render();
    if (ok) showToastPage('انحفظ جدول الأسعار');
  },
  'discard-rates'() {
    state.rateDraft = {};
    state.rateErr = null;
    render();
  },
};

function renderSheetBusy(on) {
  const btn = document.querySelector('.sheet [data-action="pay"]');
  if (btn) { btn.disabled = on; if (on) btn.textContent = 'جاري الدفع…'; }
}

// Toast outside the phone (operator console).
function showToastPage(text) {
  const el = document.createElement('div');
  el.className = 'toast page-toast';
  el.setAttribute('role', 'status');
  el.innerHTML = `${icon('check')}<span>${esc(text)}</span>`;
  document.body.appendChild(el);
  setTimeout(() => el.remove(), 3200);
}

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
    case 'draft': {
      const res = el.dataset.res;
      const v = Number(el.value);
      state.draft[res] = v;
      set(`bv-${res}`, valueHtml(res, v));
      requestDraftQuote();
      break;
    }
    case 'rate': {
      const k = el.dataset.key;
      const f = state.overview.rate_fields.find((x) => x.key === k);
      const v = el.value === '' ? null : Number(el.value);
      if (v == null || v === f.value) delete state.rateDraft[k];
      else state.rateDraft[k] = v;
      el.classList.toggle('changed', k in state.rateDraft);
      const btn = document.querySelector('[data-action="save-rates"]');
      if (btn) btn.disabled = !Object.keys(state.rateDraft).length || state.busy;
      break;
    }
    case 'biz': {
      state.biz[el.dataset.key] = el.value;
      set('biz-results', bizResults(state, state.overview));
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
    const [members] = await Promise.all([api.members(), loadCatalog()]);
    state.members = members;
    const [mode, id] = location.hash.replace('#', '').split('/');
    if (id && members.some((m) => m.id === id)) state.memberId = id;
    else if (!members.some((m) => m.id === state.memberId)) state.memberId = members[0].id;
    await loadAccount(state.memberId);
    if (mode === 'operator') {
      state.mode = 'operator';
      await loadOperator();
    }
    render();
  } catch (e) {
    app.innerHTML = `<div class="boot"><b>تعذر تشغيل Flexi</b><span>${esc(e.message)}</span><span class="subtle">تأكد أن الخادم شغال: python3 server/main.py</span></div>`;
  }
}

boot();
