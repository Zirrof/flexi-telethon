// Customer app (inside the phone): the operator's app with Flexi built in.
// Home (usage), plan builder, top-up, invoices; payment and invoice sheets.
import { icon, mark } from '../icons.js';
import { UNL, date, dateTime, days, esc, greeting, int, money, one, qty, sar } from '../format.js';

export const TABS = [
  { id: 'home', label: 'الرئيسية', icon: 'home' },
  { id: 'plan', label: 'باقتي', icon: 'sliders' },
  { id: 'topup', label: 'اشحن', icon: 'bolt' },
  { id: 'invoices', label: 'الفواتير', icon: 'receipt' },
];

export const RES = ['data_gb', 'local_min', 'intl_min'];
const CARD_KEY = { data_gb: 'data', local_min: 'local_min', intl_min: 'intl_min' };

// ---------------------------------------------------------------- shell
export function phone(s, c) {
  return `
  <div class="phone" role="region" aria-label="تطبيق العميل">
    <div class="screen">
      <div class="statusbar" aria-hidden="true">
        <span class="num">9:41</span><span class="island"></span>
        <span class="sys"><b><span style="height:4px"></span><span style="height:6px"></span><span style="height:8px"></span><span style="height:10px"></span></b><i></i></span>
      </div>
      <div class="appbar"><span class="op">${esc(c.operator.name_ar)}</span><span class="powered">${mark()} مدعوم من Flexi</span></div>
      <div class="scroll" id="scroll">${screen(s, c)}</div>
      ${tabbar(s)}
      <div id="sheet-layer">${sheet(s, c)}</div>
      <div id="toast-layer">${toast(s)}</div>
    </div>
  </div>`;
}

export function screen(s, c) {
  if (!s.account) return '<div class="empty">جاري التحميل…</div>';
  return { home, plan, topup, invoices }[s.tab](s, c);
}

function tabbar(s) {
  return `<nav class="tabbar" aria-label="التنقل">${TABS.map((t) => {
    const current = s.tab === t.id ? 'aria-current="page"' : '';
    if (t.id === 'topup') {
      return `<button class="tab bubble-tab" data-action="tab" data-tab="topup" ${current}><span class="bubble">${icon('bolt')}</span>${t.label}</button>`;
    }
    return `<button class="tab" data-action="tab" data-tab="${t.id}" ${current}>${icon(t.icon)}${t.label}</button>`;
  }).join('')}</nav>`;
}

export function toast(s) {
  if (!s.toast) return '';
  return `<div class="toast" role="status">${icon(s.toast.icon || 'check')}<span>${esc(s.toast.text)}</span></div>`;
}

// ---------------------------------------------------------------- shared bits
function specChips(spec) {
  const chips = [
    `${icon('data')}${esc(qty('data_gb', spec.data_gb))}`,
    spec.local_min ? `${icon('phone')}${esc(qty('local_min', spec.local_min))}` : '',
    spec.intl_min ? `${icon('globe')}${esc(qty('intl_min', spec.intl_min))} دولية` : '',
  ].filter(Boolean);
  return `<div class="chips">${chips.map((x) => `<span class="chip">${x}</span>`).join('')}</div>`;
}

function linesCard(q, { title = 'ملخص السعر' } = {}) {
  if (!q) return '';
  return `
  <section class="card summary" aria-label="${title}">
    ${q.lines.map((l) => `<div class="line ${l.id.endsWith('fee') ? 'fee' : ''}"><span><b>${esc(l.label)}</b><small>${esc(l.detail)}</small></span><span class="val num">${money(l.amount)}</span></div>`).join('')}
    <div class="line total"><span>الإجمالي</span><span class="val num">${sar(q.total)}</span></div>
  </section>`;
}

// ---------------------------------------------------------------- home
function home(s, c) {
  const a = s.account;
  return `
  <header class="hello">
    <div><p>${greeting(a.now)}</p><h1>${esc(a.member.name)}</h1></div>
    <span class="avatar lg" style="background:${a.member.color}">${esc(a.member.name[0])}</span>
  </header>
  ${a.status === 'new' ? homeNew(s, c) : homeActive(s, c)}`;
}

function homeNew(s, c) {
  const z = s.account.sizing;
  return `
  <section class="hero">
    <div class="kicker">${mark()} جديد: Flexi</div>
    <h2>ابنِ باقتك بنفسك</h2>
    <p>اختر البيانات والدقائق اللي تحتاجها، وادفع على قدّها. بدون عقد، وتعدّلها كل دورة.</p>
  </section>

  <article class="suggestion">
    <div class="kicker">${icon('spark')} جهزنا لك باقة من استهلاكك</div>
    <h4>${sar(z.quote.total)} <small>كل 4 أسابيع</small></h4>
    ${specChips(z.spec)}
    ${s.openWhy === 'sizing' ? `<ul>${z.reasons.map((r) => `<li>${esc(r)}</li>`).join('')}</ul>` : ''}
    <div class="row">
      <button class="btn btn-gold btn-sm" data-action="start-build">ابدأ منها</button>
      <button class="why" data-action="why" data-id="sizing" aria-expanded="${s.openWhy === 'sizing'}">${s.openWhy === 'sizing' ? 'إخفاء' : 'كيف حسبناها؟'}</button>
    </div>
  </article>

  <div class="section-title"><h3>كيف يشتغل</h3></div>
  <section class="card steps">
    <div class="step"><span>1</span><div><b>ابنِ باقتك</b><small>بيانات، دقائق محلية ودولية</small></div></div>
    <div class="step"><span>2</span><div><b>ادفع وتوصلك فاتورة</b><small>كل بند بسعره</small></div></div>
    <div class="step"><span>3</span><div><b>اشحن وقت ما تحتاج</b><small>بسعر الوحدة في باقتك + ${sar(c.raw.topup_fee / 100)} رسوم</small></div></div>
  </section>`;
}

const RING = 2 * Math.PI * 38;

function homeActive(s) {
  const a = s.account;
  const sub = a.subscription;
  const cyc = sub.cycle;
  const sg = a.suggestions || {};
  const rings = sub.resources.filter((r) => r.unlimited || r.available > 0);
  return `
  <section class="plan" aria-label="باقتك">
    <div class="plan-top">
      <div><small>باقتك المرنة</small><h2 class="num">${sar(sub.quote.total)}</h2></div>
      <div class="plan-fee"><span>كل 4 أسابيع</span></div>
    </div>
    ${specChips(sub.spec)}
    ${sub.unl_topup.active ? `<div class="next-note">${icon('bolt')}<span>بياناتك غير محدودة حتى ${date(cyc.renews_on)}</span></div>` : ''}
    <div class="cycle">
      <div class="bar"><i style="width:${(cyc.elapsed / cyc.days_total) * 100}%"></i></div>
      <div class="cycle-meta"><span>اليوم <b class="num">${cyc.day}</b> من <b class="num">${cyc.days_total}</b></span><span>يتجدد ${date(cyc.renews_on)} (بعد ${days(cyc.days_left)})</span></div>
    </div>
    ${sub.next_spec ? `<div class="next-note">${icon('calendar')}<span>من الدورة الجاية: ${esc(qty('data_gb', sub.next_spec.data_gb))} بـ <b class="num">${sar(sub.next_quote.total)}</b></span></div>` : ''}
    <div class="duo">
      <button class="btn btn-primary" data-action="tab" data-tab="topup">${icon('bolt')} اشحن</button>
      <button class="btn btn-ghost" data-action="tab" data-tab="plan">${icon('sliders')} عدّل باقتك</button>
    </div>
  </section>

  ${sg.topup ? suggestionCard({ id: 'topup', kicker: 'تنبيه ذكي', headline: sg.topup.headline, body: sg.topup.body, reasons: [sg.topup.reason], cta: 'اشحن الآن', action: 'use-topup' }, s) : ''}

  <div class="section-title"><h3>استهلاكك هذي الدورة</h3><span>${sub.spend.topups ? `شحنت بـ ${sar(sub.spend.topups)}` : 'متبقي من باقتك'}</span></div>
  <div class="gauges ${rings.length === 3 ? 'three' : ''}">${rings.map((r) => gauge(r, cyc)).join('')}</div>

  ${sg.resize ? suggestionCard({ id: 'resize', kicker: 'للدورة الجاية', headline: sg.resize.headline, body: sg.resize.body, reasons: sg.resize.reasons, cta: 'حدّث باقة الدورة الجاية', action: 'apply-resize', light: true }, s) : ''}

  <div class="section-title"><h3>مصروفك هذي الدورة</h3><button class="link" data-action="tab" data-tab="invoices">الفواتير</button></div>
  <section class="card summary">
    <div class="line"><span>الباقة</span><span class="val num">${money(sub.spend.plan)}</span></div>
    <div class="line"><span>الشحن</span><span class="val num">${money(sub.spend.topups)}</span></div>
    <div class="line total"><span>المجموع</span><span class="val num">${sar(sub.spend.total)}</span></div>
  </section>`;
}

function suggestionCard(x, s) {
  const open = s.openWhy === x.id;
  return `
  <article class="suggestion ${x.light ? 'light' : ''}">
    <div class="kicker">${icon('spark')} ${esc(x.kicker)}</div>
    <h4>${esc(x.headline)}</h4>
    <div class="eq">${esc(x.body)}</div>
    ${open ? `<ul>${x.reasons.map((r) => `<li>${esc(r)}</li>`).join('')}</ul>` : ''}
    <div class="row">
      <button class="btn ${x.light ? 'btn-primary' : 'btn-gold'} btn-sm" data-action="${x.action}" ${s.busy ? 'disabled' : ''}>${esc(x.cta)}</button>
      <button class="why" data-action="why" data-id="${x.id}" aria-expanded="${open}">${open ? 'إخفاء السبب' : 'ليش؟'}</button>
    </div>
  </article>`;
}

function gauge(r, cyc) {
  if (r.unlimited) {
    return `
    <div class="gauge">
      <span class="g-head"><span class="feature-icon">${icon(r.icon)}</span><span class="g-name">${esc(r.name)}</span></span>
      <span class="ring" style="--len:${RING.toFixed(1)};--off:0"><svg viewBox="0 0 92 92" aria-hidden="true"><circle class="track" cx="46" cy="46" r="38"/><circle class="arc" cx="46" cy="46" r="38"/></svg>
        <span class="g-num"><b>∞</b><small>غير محدودة</small></span></span>
      <span class="g-of">حتى التجديد</span><span class="g-chip">شحن غير محدود</span>
    </div>`;
  }
  const ratio = r.available > 0 ? Math.min(1, r.remaining / r.available) : 0;
  const unit = r.id === 'data_gb' ? 'جيجا' : 'دقيقة';
  const shown = r.id === 'data_gb' ? one(Math.floor(r.remaining * 10) / 10) : int(Math.floor(r.remaining));
  let tone = 'ok';
  let chip = 'تكفيك للتجديد';
  if (r.remaining < (r.id === 'data_gb' ? 0.1 : 1)) {
    tone = 'out'; chip = 'خلصت';
  } else if (r.shortfall >= 0.5 && r.runs_out_in != null) {
    tone = 'low'; chip = r.runs_out_in <= 0 ? 'بتخلص اليوم' : `بتخلص بعد ${days(r.runs_out_in)}`;
  } else if (cyc.elapsed === 0) {
    chip = 'بداية الدورة';
  }
  return `
  <div class="gauge ${tone}">
    <span class="g-head"><span class="feature-icon">${icon(r.icon)}</span><span class="g-name">${esc(r.name)}</span></span>
    <span class="ring" style="--len:${RING.toFixed(1)};--off:${(RING * (1 - ratio)).toFixed(1)}">
      <svg viewBox="0 0 92 92" aria-hidden="true"><circle class="track" cx="46" cy="46" r="38"/><circle class="arc" cx="46" cy="46" r="38"/></svg>
      <span class="g-num"><b class="num">${shown}</b><small>${unit}</small></span>
    </span>
    <span class="g-of">من <span class="num">${r.id === 'data_gb' ? one(r.available) : int(r.available)}</span>${r.added ? ` <span class="added num">+${r.id === 'data_gb' ? one(r.added) : int(r.added)} شحن</span>` : ''}</span>
    <span class="g-chip">${chip}</span>
  </div>`;
}

// ---------------------------------------------------------------- plan builder
function plan(s, c) {
  const a = s.account;
  const active = a.status === 'active';
  const sub = a.subscription;
  const head = active
    ? `<header class="page-head"><h1>باقتك</h1><p>عدّل باقة الدورة الجاية، تبدأ ${date(sub.cycle.renews_on)}</p></header>
       <details class="card current"><summary><span>باقتك الحالية</span><b class="num">${sar(sub.quote.total)}</b></summary>${linesCard(sub.quote, { title: 'باقتك الحالية' })}</details>`
    : `<header class="page-head"><h1>ابنِ باقتك</h1><p>${icon('spark')} بدأنا لك من استهلاكك آخر 3 أشهر</p></header>`;
  return `
  ${head}
  <section class="card provider-row">
    <span>مزوّد الخدمة</span><b>${esc(c.operator.name_ar)}</b>
  </section>
  <section class="card builder" aria-label="مكونات الباقة">
    ${dataRow(s, c)}
    ${minutesRow(s, c, 'local_min', 'الدقائق المحلية', 'phone', 'لكل الشبكات داخل المملكة')}
    ${minutesRow(s, c, 'intl_min', 'الدقائق الدولية', 'globe', 'متوسط سعر لكل الدول')}
    <div class="b-row static"><span class="b-name">${icon('sms')} الرسائل المحلية</span><b>غير محدودة</b></div>
    <div class="b-row static"><span class="b-name">${icon('calendar')} الصلاحية</span><b>4 أسابيع</b></div>
  </section>

  <div id="plan-summary">${planSummary(s)}</div>

  <section class="card good">
    <h3>حلو تعرف</h3>
    <div class="g-item">${icon('shield')}<div><b>بدون عقد</b><small>تعدّل باقتك أو تلغيها قبل أي تجديد</small></div></div>
    <div class="g-item">${icon('bolt')}<div><b>اشحن بسعر الوحدة</b><small>${sar(c.raw.topup_unit.data / 100)} للجيجا + ${sar(c.raw.topup_fee / 100)} رسوم شحن ثابتة</small></div></div>
    <div class="g-item">${icon('data')}<div><b>تبي بيانات بلا حدود؟</b><small>اشحن «بيانات غير محدودة» وتبقى لين التجديد</small></div></div>
    <div class="g-item">${icon('receipt')}<div><b>فاتورة لكل دفعة</b><small>كل بند بسعره</small></div></div>
  </section>

  <div class="sticky-cta" id="plan-cta">${planCta(s)}</div>`;
}

function priceOf(s, id) {
  const l = s.draftQ?.quote.lines.find((x) => x.id === id);
  return l ? sar(l.amount) : '—';
}

function dataRow(s, c) {
  const d = s.draft;
  const spec = c.raw.data;
  return `
  <div class="b-row">
    <div class="b-top"><span class="b-name">${icon('data')} البيانات المحلية</span><span class="b-price num" id="bp-data_gb">${priceOf(s, 'data_gb')}</span></div>
    <div class="b-val"><b class="num" id="bv-data_gb">${int(d.data_gb)} <small>جيجا</small></b></div>
    <input type="range" min="${spec.min}" max="${spec.max}" step="${spec.step}" value="${d.data_gb}" data-input="draft" data-res="data_gb" aria-label="البيانات بالجيجا">
    <div class="range-ends"><span class="num">${spec.min} جيجا</span><span>أول 10 جيجا ${money(spec.tiers[0].price / 100)}، وبعدها ${money(spec.tiers[1].price / 100)} للجيجا</span><span class="num">${spec.max}</span></div>
  </div>`;
}

function minutesRow(s, c, res, name, ic, note) {
  const spec = c.raw[CARD_KEY[res]];
  const v = s.draft[res];
  return `
  <div class="b-row">
    <div class="b-top"><span class="b-name">${icon(ic)} ${name}</span><span class="b-price num" id="bp-${res}">${v ? priceOf(s, res) : sar(0)}</span></div>
    <div class="b-val"><b class="num" id="bv-${res}">${v ? `${int(v)} <small>دقيقة</small>` : 'بدون'}</b></div>
    <input type="range" min="${spec.min}" max="${spec.max}" step="${spec.step}" value="${v}" data-input="draft" data-res="${res}" aria-label="${name}">
    <div class="range-ends"><span class="num">0</span><span>${note}</span><span class="num">${int(spec.max)}</span></div>
  </div>`;
}

export function planSummary(s) {
  if (s.draftErr) return `<div class="error" role="alert">${esc(s.draftErr)}</div>`;
  return s.draftQ ? linesCard(s.draftQ.quote) : '';
}

function sameSpec(a, b) {
  return a && b && RES.every((r) => a[r] === b[r]);
}

export function planCta(s) {
  const q = s.draftQ?.quote;
  const a = s.account;
  const total = q ? `<div class="pay-total"><b class="num">${sar(q.total)}</b><small>كل 4 أسابيع</small></div>` : '<div class="pay-total"></div>';
  if (a.status === 'new') {
    return `<div class="paybar">${total}<button class="btn btn-primary" data-action="open-pay" data-what="plan" ${q && !s.busy ? '' : 'disabled'}>اشترك</button></div>`;
  }
  const sub = a.subscription;
  const target = sub.next_spec || sub.spec;
  const same = q && sameSpec(q.spec, target);
  const label = same ? (sub.next_spec ? 'محفوظة للدورة الجاية' : 'هذي باقتك الحالية') : 'احفظ للدورة الجاية';
  return `<div class="paybar">${total}<button class="btn btn-primary" data-action="save-next" ${q && !same && !s.busy ? '' : 'disabled'}>${label}</button></div>`;
}

// ---------------------------------------------------------------- top-up
function topup(s, c) {
  const a = s.account;
  if (a.status === 'new') {
    return `<header class="page-head"><h1>اشحن باقتك</h1></header>
    <section class="card empty-card">${icon('sliders')}<p>ابنِ باقتك أول، وبعدها تقدر تشحن وقت ما تحتاج.</p>
    <button class="btn btn-primary" data-action="start-build">ابنِ باقتك</button></section>`;
  }
  const sub = a.subscription;
  const sg = a.suggestions?.topup;
  const unit = c.raw.topup_unit;
  return `
  <header class="page-head"><h1>اشحن باقتك</h1><p>بسعر الوحدة في باقتك، ورسوم شحن ثابتة ${sar(c.raw.topup_fee / 100)}</p></header>
  ${sg ? `<div class="tip">${icon('spark')}<span>${esc(sg.reason)}. اقترحنا لك ${esc(qty(sg.resource, sg.amount))}.</span></div>` : ''}
  <section class="card builder">
    ${dataTopupRow(s, sub, unit.data)}
    ${stepRow(s, 'local_min', 'دقائق محلية إضافية', 'phone', unit.local_min, 50, 'دقيقة')}
    ${stepRow(s, 'intl_min', 'دقائق دولية إضافية', 'globe', unit.intl_min, 25, 'دقيقة')}
  </section>
  <div id="topup-summary">${topupSummary(s)}</div>
  <p class="fine">${icon('calendar')} الشحنة صالحة حتى نهاية دورتك، ${date(sub.cycle.renews_on)}.</p>
  <div class="sticky-cta" id="topup-cta">${topupCta(s)}</div>`;
}

function dataTopupRow(s, sub, unitH) {
  const u = sub.unl_topup;
  if (u.active) {
    return `<div class="b-row static"><span class="b-name">${icon('data')} بيانات إضافية</span><b>غير محدودة حتى التجديد</b></div>`;
  }
  const unl = s.topup.data_gb === UNL;
  return `
  ${unl ? `
  <div class="b-row">
    <div class="b-top"><span class="b-name">${icon('data')} بيانات إضافية</span><span class="b-price num">${sar(u.price)}</span></div>
    <div class="b-val"><b>غير محدودة</b></div>
  </div>` : stepRow(s, 'data_gb', 'بيانات إضافية', 'data', unitH, 1, 'جيجا')}
  <button class="unl-option ${unl ? 'on' : ''}" data-action="topup-unl" aria-pressed="${unl}">
    <span class="check">${icon('check')}</span>
    <span class="txt"><b>بيانات غير محدودة حتى التجديد</b><small>${days(u.days_left)} باقية من دورتك</small></span>
    <span class="num price">${sar(u.price)}</span>
  </button>`;
}

function stepRow(s, res, name, ic, unitH, step, unit) {
  const v = s.topup[res] || 0;
  return `
  <div class="b-row">
    <div class="b-top"><span class="b-name">${icon(ic)} ${name}</span><span class="b-price num">${money(unitH / 100)} لكل ${unit}</span></div>
    <div class="b-val">
      <b class="num">${v ? `${int(v)} <small>${unit}</small>` : '<span class="muted">0</span>'}</b>
      <span class="stepper">
        <button data-action="topup-step" data-res="${res}" data-step="${step}" aria-label="زيادة">${icon('plus')}</button>
        <button data-action="topup-step" data-res="${res}" data-step="-${step}" aria-label="نقص" ${v ? '' : 'disabled'}>${icon('minus')}</button>
      </span>
    </div>
  </div>`;
}

export function topupSummary(s) {
  if (s.topupErr) return `<div class="note-box">${esc(s.topupErr)}</div>`;
  return s.topupQ ? linesCard(s.topupQ.quote) : '';
}

export function topupCta(s) {
  const q = s.topupQ?.quote;
  return `<div class="paybar"><div class="pay-total">${q ? `<b class="num">${sar(q.total)}</b><small>شامل رسوم الشحن</small>` : ''}</div>
    <button class="btn btn-primary" data-action="open-pay" data-what="topup" ${q && !s.busy ? '' : 'disabled'}>ادفع</button></div>`;
}

// ---------------------------------------------------------------- invoices
const KIND_ICON = { subscription: 'receipt', renewal: 'calendar', topup: 'bolt' };

function invoices(s) {
  const list = s.account.invoices;
  return `
  <header class="page-head"><h1>فواتيرك</h1><p>فاتورة لكل دفعة، تفتحها وقت ما تبي</p></header>
  <section class="card">${list.length ? list.map((i) => `
    <button class="tx" data-action="open-invoice" data-number="${esc(i.number)}">
      <span class="feature-icon ${i.kind}">${icon(KIND_ICON[i.kind])}</span>
      <span class="d"><b>${esc(i.kind_label)}</b><small><span class="num">${esc(i.number)}</span> · ${date(i.issued_at, true)}</small></span>
      <span class="a num">${sar(i.total)}</span>
    </button>`).join('') : '<div class="empty">ما عندك فواتير للحين</div>'}</section>`;
}

// ---------------------------------------------------------------- sheets
export function sheet(s, c) {
  if (!s.sheet) return '';
  const body = { pay: paySheet, invoice: invoiceSheet }[s.sheet.type](s, c);
  return `<div class="overlay" data-action="close-sheet" data-self="1"><div class="sheet ${s.sheet.type}" role="dialog" aria-modal="true"><div class="grab"></div>${body}</div></div>`;
}

function paySheet(s) {
  const plan = s.sheet.what === 'plan';
  const q = plan ? s.draftQ?.quote : s.topupQ?.quote;
  if (!q) return '';
  return `
    <h2>${plan ? 'تأكيد الاشتراك' : 'تأكيد الشحن'}</h2>
    <p class="sub">${plan ? 'تبدأ باقتك الآن وتتجدد كل 4 أسابيع' : 'تنضاف لباقتك فورًا'}</p>
    ${linesCard(q)}
    <div class="method">${icon('card')}<span>مدى ••• 4821</span><span class="badge badge-ink">دفع تجريبي</span></div>
    <button class="btn btn-gold btn-block" data-action="pay" ${s.busy ? 'disabled' : ''}>${s.busy ? 'جاري الدفع…' : `ادفع ${sar(q.total)}`}</button>
    <p class="fine center">عرض تجريبي: ما يُخصم أي مبلغ.</p>`;
}

function invoiceSheet(s) {
  const inv = s.sheet.invoice;
  if (!inv) return '<div class="empty">جاري التحميل…</div>';
  const fresh = s.sheet.fresh;
  return `
    ${fresh ? `<div class="paid">${icon('check')}<span>${inv.kind === 'topup' ? 'تم الشحن' : 'تم الاشتراك'}، وهذي فاتورتك</span></div>` : ''}
    ${invoicePaper(inv)}
    <button class="btn btn-primary btn-block" data-action="close-sheet">تمام</button>`;
}

export function invoicePaper(inv) {
  return `
  <article class="invoice" aria-label="فاتورة ${esc(inv.number)}">
    <header>
      <div><b>${esc(inv.seller.name)}</b><small>${esc(inv.seller.name_en)}</small></div>
      <div class="inv-title"><b>${esc(inv.title)}</b><span class="badge badge-gold">${esc(inv.kind_label)}</span></div>
    </header>
    <dl class="meta">
      <div><dt>رقم الفاتورة</dt><dd class="num">${esc(inv.number)}</dd></div>
      <div><dt>التاريخ</dt><dd>${dateTime(inv.issued_at)}</dd></div>
      <div><dt>العميل</dt><dd>${esc(inv.customer.name)} · <span class="num" dir="ltr">${esc(inv.customer.phone)}</span></dd></div>
      ${inv.period ? `<div><dt>الفترة</dt><dd>${date(inv.period.from)} – ${date(inv.period.to, true)}</dd></div>` : ''}
    </dl>
    <table>
      <thead><tr><th>البند</th><th class="n">المبلغ</th></tr></thead>
      <tbody>${inv.lines.map((l) => `<tr><td><b>${esc(l.label)}</b><small>${esc(l.detail)}</small></td><td class="n num">${money(l.amount)}</td></tr>`).join('')}</tbody>
    </table>
    <div class="totals">
      <div class="grand"><span>الإجمالي</span><span class="num">${sar(inv.total)}</span></div>
    </div>
    <footer>
      <div class="foot-text">
        <span>طريقة الدفع: ${esc(inv.payment)}</span>
        <span>${mark()} مدعوم من Flexi</span>
        <small>نسخة للعرض: المشغّل افتراضي.</small>
      </div>
    </footer>
  </article>`;
}
