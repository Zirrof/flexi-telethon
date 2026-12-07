// Member app (inside the phone): plan dashboard, swap, rates, value statement, sheets.
// The customer never sees tokens: everything is features, or local minutes (the yardstick).
import { featureIcon, icon } from '../icons.js';
import { days, esc, greeting, int, pct, qty, sar, smart, timeAgo, times, units, unitWord } from '../format.js';

/** Pseudo-feature for the customer's spare credit ("extra local minutes"). */
export const TOKENS = 'tokens';
const ANCHOR = 'local_min';

export const TABS = [
  { id: 'home', label: 'الرئيسية', icon: 'home' },
  { id: 'rates', label: 'الأسعار', icon: 'rates' },
  { id: 'swap', label: 'بدّل', icon: 'swap' },
  { id: 'value', label: 'القيمة', icon: 'receipt' },
];

// ---------------------------------------------------------------- helpers
/** "60 دقيقة محلية إضافية": spare credit, spoken in the yardstick unit. */
export function extraMin(c, n) {
  return `${qty(c.f(ANCHOR), n)} إضافية`;
}

/** What `n` of a feature is worth in local minutes: "تعادل 24 دقيقة محلية" (nothing for local minutes). */
export function eqLocal(c, f, n) {
  if (f.id === ANCHOR || f.id === TOKENS) return '';
  return `تعادل ${qty(c.f(ANCHOR), n * f.rate.sell)}`;
}

// ---------------------------------------------------------------- shell
export function phone(s, c) {
  return `
  <div class="phone" role="region" aria-label="تطبيق العميل">
    <div class="screen">
      <div class="statusbar" aria-hidden="true">
        <span class="num">9:41</span><span class="island"></span>
        <span class="sys"><b><span style="height:4px"></span><span style="height:6px"></span><span style="height:8px"></span><span style="height:10px"></span></b><i></i></span>
      </div>
      <div class="scroll" id="scroll">${screen(s, c)}</div>
      ${tabbar(s)}
      <div id="sheet-layer">${sheet(s, c)}</div>
      <div id="toast-layer">${toast(s)}</div>
    </div>
  </div>`;
}

export function screen(s, c) {
  if (!s.wallet) return '<div class="empty">جاري التحميل…</div>';
  return { home, swap, rates, value }[s.tab](s, c);
}

function tabbar(s) {
  return `<nav class="tabbar" aria-label="التنقل">${TABS.map((t) => {
    const current = s.tab === t.id ? 'aria-current="page"' : '';
    if (t.id === 'swap') {
      return `<button class="tab swap-tab" data-action="tab" data-tab="swap" ${current}><span class="bubble">${icon('swap')}</span>${t.label}</button>`;
    }
    return `<button class="tab" data-action="tab" data-tab="${t.id}" ${current}>${icon(t.icon)}${t.label}</button>`;
  }).join('')}</nav>`;
}

export function toast(s) {
  if (!s.toast) return '';
  return `<div class="toast" role="status">${icon(s.toast.gift ? 'gift' : 'check')}<span>${esc(s.toast.text)}</span></div>`;
}

// ---------------------------------------------------------------- home (plan dashboard)
const RING = 2 * Math.PI * 38;

function home(s, c) {
  const w = s.wallet;
  const visible = (s.insights?.suggestions || []).filter((x) => !x.provider_only);
  const gauges = w.features.filter((r) => c.f(r.feature).kind === 'consumable');
  const perks = w.features.filter((r) => c.f(r.feature).kind !== 'consumable');
  const missing = c.order.filter((id) => !w.features.some((r) => r.feature === id));
  const cyc = w.cycle;
  return `
  <header class="hello">
    <div>
      <p>${greeting()}</p>
      <h1>${esc(w.member.name)}</h1>
    </div>
  </header>

  <section class="plan" aria-label="باقتك">
    <div class="plan-top">
      <div><small>باقتك الحالية</small><h2>${esc(w.plan.name)}</h2></div>
      <div class="plan-fee"><b class="num">${int(w.plan.fee_sar)}</b><span>ر.س / شهر</span></div>
    </div>
    <div class="cycle">
      <div class="bar"><i style="width:${(cyc.day / cyc.days_total) * 100}%"></i></div>
      <div class="cycle-meta"><span>اليوم <b class="num">${cyc.day}</b> من <b class="num">${cyc.days_total}</b></span><span>يتجدد بعد ${days(cyc.days_left)}</span></div>
    </div>
    <button class="btn btn-primary btn-block" data-action="tab" data-tab="swap">${icon('swap')} بدّل بين ميزاتك</button>
  </section>

  ${visible.slice(0, 1).map((sg) => suggestionCard(sg, 0, s)).join('')}

  <div class="section-title"><h3>استهلاكك هذا الشهر</h3><span>اضغط أي ميزة لتبديلها</span></div>
  <div class="gauges">${gauges.map((r) => gauge(r, c)).join('')}</div>

  ${extraCard(w, c)}

  ${visible.slice(1).map((sg, i) => suggestionCard(sg, i + 1, s)).join('')}

  ${perks.length ? `<div class="section-title"><h3>مزايا باقتك</h3><span>اضغط للتبديل</span></div>
  <div class="card rows">${perks.map((r) => perkRow(r, c)).join('')}</div>` : ''}

  ${missing.length ? `<div class="section-title"><h3>أضف لباقتك</h3><span>بالتبديل من أي ميزة</span></div>
  <div class="card rows">${missing.map((id) => addonRow(c.f(id))).join('')}</div>` : ''}
  `;
}

function suggestionCard(sg, i, s) {
  const open = s.openWhy === sg.id;
  const kicker = sg.kind === 'boost' ? 'فرصة' : 'اقتراح ذكي';
  return `
  <article class="suggestion ${i > 0 ? 'light' : ''}">
    <div class="kicker">${icon('spark')} ${kicker}</div>
    <h4>${esc(sg.headline)}</h4>
    <div class="eq">${esc(sg.body)}</div>
    ${open ? `<ul>${sg.reasons.map((r) => `<li>${esc(r)}</li>`).join('')}</ul>` : ''}
    <div class="row">
      <button class="btn ${i === 0 ? 'btn-gold' : 'btn-primary'} btn-sm" data-action="open-suggestion" data-id="${sg.id}">بدّل الآن</button>
      <button class="why" data-action="why" data-id="${sg.id}" aria-expanded="${open}">${open ? 'إخفاء السبب' : 'ليش هذا الاقتراح؟'}</button>
    </div>
  </article>`;
}

/** One ring per consumable, like a carrier app: what is left, out of what you have. */
function gauge(row, c) {
  const f = c.f(row.feature);
  const avail = Math.max(row.available, 0);
  const left = Math.max(row.remaining, 0);
  const ratio = avail > 0 ? Math.min(1, left / avail) : 0;
  const shown = Math.floor(left * 10 + 1e-9) / 10;
  let tone = 'ok';
  let chip = 'تكفيك للتجديد';
  if (left < 1) {
    tone = 'out'; chip = 'خلصت';
  } else if (row.shortfall > 0) {
    tone = 'low'; chip = 'بتخلص قبل التجديد';
  } else if (row.added > 0) {
    chip = 'أضفتها بالتبديل'; // swapped in on purpose: never nudge them to swap it back out
  } else if (avail > 0 && row.surplus >= 1 && row.surplus / avail >= 0.3) {
    tone = 'free'; chip = `فايض متوقع ${smart(Math.floor(row.surplus))}`;
  }
  return `
  <button class="gauge ${tone}" data-action="swap-from" data-feature="${f.id}" ${row.max_convertible < 1 ? 'aria-disabled="true"' : ''}>
    <span class="g-head">${featureIcon(f)}<span class="g-name">${esc(f.name)}</span></span>
    <span class="ring" style="--len:${RING.toFixed(1)};--off:${(RING * (1 - ratio)).toFixed(1)}">
      <svg viewBox="0 0 92 92" aria-hidden="true"><circle class="track" cx="46" cy="46" r="38"/><circle class="arc" cx="46" cy="46" r="38"/></svg>
      <span class="g-num"><b class="num">${smart(shown)}</b><small>${esc(unitWord(f, shown))}</small></span>
    </span>
    <span class="g-of">من <span class="num">${smart(avail)}</span></span>
    <span class="g-chip">${chip}</span>
  </button>`;
}

function perkRow(row, c) {
  const f = c.f(row.feature);
  const left = Math.max(row.remaining, 0);
  let status;
  let idle = false;
  if (f.kind === 'subscription') {
    idle = left >= 1 && row.engagement === 0;
    status = left >= 1 ? (idle ? 'ما استخدمته هذا الشهر' : 'فعّال هذا الشهر') : 'تم تبديله';
  } else {
    status = left >= 1 ? `${units(f, Math.floor(left))} متبقية` : 'خلصت';
  }
  return `
  <button class="row-item" data-action="swap-from" data-feature="${f.id}" ${row.max_convertible < 1 ? 'aria-disabled="true"' : ''}>
    ${featureIcon(f)}
    <span class="body">
      <span class="name">${esc(f.name)}</span>
      <span class="left ${idle ? 'idle' : ''}">${status}</span>
    </span>
    <span class="swap-chip" aria-hidden="true">${icon('swap')}</span>
  </button>`;
}

function addonRow(f) {
  return `
  <button class="row-item" data-action="swap-to" data-feature="${f.id}">
    ${featureIcon(f)}
    <span class="body">
      <span class="name">${esc(f.name)}</span>
      <span class="left">غير مشمول في باقتك</span>
    </span>
    <span class="swap-chip add" aria-hidden="true">${icon('plus')}</span>
  </button>`;
}

/** Spare credit (leftovers, gifts): shown as extra local minutes, only when there is some. */
function extraCard(w, c) {
  const t = w.tokens;
  if (!t.balance) return '';
  const soon = t.next_expiry;
  const note = soon
    ? `${int(soon.tokens)} منها تنتهي بعد ${days(soon.days)}، ونصرفها أولًا`
    : 'تصرفها على أي ميزة تبي';
  return `
  <button class="extra" data-action="swap-from" data-feature="${TOKENS}">
    <span class="feature-icon">${icon('gift')}</span>
    <span class="body">
      <span class="name">${esc(extraMin(c, t.balance))}</span>
      <span class="left">${note}</span>
    </span>
    <span class="swap-chip" aria-hidden="true">${icon('swap')}</span>
  </button>`;
}

// ---------------------------------------------------------------- swap
function options(s, c, side) {
  const w = s.wallet;
  if (side === 'from') {
    const feats = w.features.filter((r) => r.max_convertible >= 1).map((r) => r.feature);
    if (w.tokens.balance > 0) feats.push(TOKENS);
    return feats;
  }
  return c.order;
}

function pickChip(c, id, pressed, action, disabled) {
  const f = c.f(id);
  const visual = icon(f.icon);
  const free = id !== TOKENS && action === 'pick-to' && f.rate.tier === 'green' ? '<span class="free-dot" title="تبديل مجاني"></span>' : '';
  return `<button class="pick" data-action="${action}" data-feature="${id}" aria-pressed="${pressed}" ${disabled ? 'disabled' : ''}>${visual}${esc(f.short)}${free}</button>`;
}

function swap(s, c) {
  const sw = s.swap;
  const fromOpts = options(s, c, 'from');
  const toOpts = options(s, c, 'to').filter((id) => id !== sw.from);
  return `
  <header class="page-head">
    <h1>بدّل</h1>
    <p>بدّل بين أي ميزتين في باقتك، والفرق ينحسب لك فورًا</p>
  </header>

  <section class="card leg" aria-label="تعطي">
    <div class="leg-label"><span>تعطي</span><span id="from-max"></span></div>
    <div class="picker">${fromOpts.map((id) => pickChip(c, id, id === sw.from, 'pick-from')).join('')}</div>
    <div id="from-amount">${fromAmount(s, c)}</div>
  </section>

  <div class="flip">${sw.from === TOKENS ? '' : `<button data-action="flip" aria-label="اعكس الاتجاه">${icon('flip')}</button>`}</div>

  <section class="card leg" aria-label="تاخذ">
    <div class="leg-label"><span>تاخذ</span>${c.f(sw.to).rate.tier === 'green' ? '<span class="badge badge-free">تبديل مجاني</span>' : ''}</div>
    <div class="picker">${toOpts.map((id) => pickChip(c, id, id === sw.to, 'pick-to')).join('')}</div>
    <div id="to-amount">${toAmount(s, c)}</div>
  </section>

  <div id="swap-quote" aria-live="polite">${swapQuote(s, c)}</div>`;
}

export function fromAmount(s, c) {
  const sw = s.swap;
  if (sw.from === TOKENS) {
    return `<div class="amount-row"><span class="muted">من رصيدك الإضافي</span><span class="eqt num">${esc(extraMin(c, s.wallet.tokens.balance))}</span></div>`;
  }
  const f = c.f(sw.from);
  const row = s.wallet.features.find((r) => r.feature === sw.from);
  const max = row ? row.max_convertible : 0;
  if (max < 1) return `<div class="amount-row"><span class="muted">ما عندك رصيد قابل للتبديل هنا</span></div>`;
  return `
    <div class="amount-row">
      <span><span class="big num" id="amount-big">${int(sw.amount)}</span><span class="unit">${esc(unitWord(f, sw.amount))}</span></span>
      <span class="eqt" id="amount-eq">${esc(eqLocal(c, f, sw.amount))}</span>
    </div>
    <input type="range" min="1" max="${max}" step="1" value="${sw.amount}" data-input="amount" aria-label="الكمية">
    <div class="range-ends"><span class="num">1</span><span class="num">${int(max)} ${esc(f.unit_ar)}</span></div>`;
}

export function toAmount(s, c) {
  const sw = s.swap;
  const f = c.f(sw.to);
  const n = s.quote ? s.quote.to.units : sw.toUnits ?? 0;
  return `
    <div class="amount-row">
      <span><span class="big num">${int(n)}</span><span class="unit">${esc(unitWord(f, n))}</span></span>
      <span class="stepper">
        <button data-action="to-step" data-step="1" aria-label="زيادة">${icon('plus')}</button>
        <button data-action="to-step" data-step="-1" aria-label="نقص">${icon('minus')}</button>
      </span>
    </div>
    <div class="range-ends"><span>${sw.toUnits == null ? 'الكمية محسوبة تلقائيًا من اللي تعطيه' : `<button class="auto-toggle" data-action="to-auto">رجّعها تلقائي</button>`}</span><span class="num">${perUnit(c, f)}</span></div>`;
}

/** Price of one unit in local minutes (the yardstick): "6 دقائق محلية = 1 جيجا". */
function perUnit(c, f) {
  if (f.id === ANCHOR) return 'الدقيقة المحلية هي المقياس';
  return `${esc(qty(c.f(ANCHOR), f.rate.buy))} = ${esc(units(f, 1))}`;
}

export function swapQuote(s, c) {
  const sw = s.swap;
  const q = s.quote;
  const parts = [];
  if (sw.from !== TOKENS) {
    const a = c.f(sw.from);
    const b = c.f(sw.to);
    const eff = a.rate.sell / b.rate.buy;
    const mid = a.rate.sell / b.rate.sell;
    const say = (one, other, x) => {
      const n = Math.round(x * 100) / 100;
      return `1 ${esc(one.unit_ar)} ${esc(one.qty_suffix)} = <b class="num">${smart(n)}</b> ${esc(unitWord(other, n))} ${esc(other.qty_suffix)}`;
    };
    const line = eff >= 1 ? say(a, b, eff) : say(b, a, 1 / eff);
    parts.push(`<div class="rate-line">${icon('swap')}<span>${line}</span>${Math.abs(eff - mid) > 1e-9 ? '<span class="badge badge-gold">شامل رسوم التبديل</span>' : ''}</div>`);
  }
  if (s.quoteError) {
    parts.push(`<div class="error" role="alert">${esc(errorText(s.quoteError, c))}</div>`);
  } else if (q) {
    parts.push(summary(q, c));
  }
  parts.push(capCard(s));
  const ok = q && !s.quoteError && !s.busy;
  parts.push(`<div class="sticky-cta"><button class="btn btn-primary btn-block" data-action="confirm-swap" ${ok ? '' : 'disabled'}>${s.busy ? 'جاري التنفيذ…' : 'تأكيد التبديل'}</button></div>`);
  return parts.join('');
}

function summary(q, c) {
  const t = q.tokens;
  const to = c.f(q.to.feature);
  const fee = to.rate.fee_pct;
  const lines = [];
  if (q.from.feature !== TOKENS) lines.push(['تعطي', qty(c.f(q.from.feature), q.from.units)]);
  if (t.from_wallet) lines.push(['من رصيدك الإضافي', esc(extraMin(c, t.from_wallet))]);
  lines.push(['تاخذ', qty(to, q.to.units)]);
  if (t.to_wallet) lines.push(['الباقي يرجع لك', esc(extraMin(c, t.to_wallet))]);
  lines.push(['رسوم التبديل', fee ? `<span class="num">${pct(fee)}</span>` : '<span class="badge badge-free">مجانًا</span>']);
  const hint = `<div class="value-hint">${icon('spark')}<span>قيمتها لو اشتريتها مباشرة: <b class="num">${sar(q.to.units * to.list_price)}</b></span></div>`;
  return `<div class="card summary">${lines.map(([k, v]) => `<div class="line"><span>${k}</span><span class="val">${v}</span></div>`).join('')}</div>${hint}`;
}

function capCard(s) {
  const cap = s.wallet.cap;
  const pending = s.quote && s.swap.from !== TOKENS ? s.quote.tokens.from_source : 0;
  const share = Math.min(1, (cap.used + pending) / Math.max(cap.total, 1));
  return `<div class="card cap"><div class="top"><span>اللي استخدمته من حد التبديل الشهري</span><span class="num">${pct(share)}</span></div><div class="bar"><i style="width:${share * 100}%"></i></div></div>`;
}

export function errorText(err, c) {
  const d = err.details || {};
  switch (err.code) {
    case 'insufficient_tokens': return `رصيدك الإضافي ما يكفي: تحتاج ${extraMin(c, d.needed)}، والمتاح لهذه الميزة ${extraMin(c, d.available)}. الهدايا ما تُصرف على التجوال والدولي والتأمين.`;
    case 'cap_exceeded': return `وصلت حد التبديل الشهري. تقدر تبدّل ما يعادل ${qty(c.f(ANCHOR), d.cap_remaining)} بعد.`;
    case 'insufficient_allowance': return `رصيدك من هذه الميزة ${int(d.available)} فقط.`;
    default: return err.message;
  }
}

// ---------------------------------------------------------------- rates
function rates(s, c) {
  const intl = c.f('intl_min');
  return `
  <header class="page-head"><h1>الأسعار</h1><p>الفرق بين أي ميزتين، بمقياس وحدة</p></header>
  <section class="anchor">
    <div class="eq">${icon('phone')} الدقيقة المحلية هي المقياس</div>
    <p>كل ميزة تُقاس بعدد الدقائق المحلية اللي تعادلها، فتعرف الفرق بين أي ميزتين فورًا: الدقيقة الدولية تعادل ${int(intl.rate.sell)} دقائق محلية.</p>
  </section>

  <div class="section-title"><h3>احسب الفرق</h3><span>اختر ميزة وكمية</span></div>
  <section class="card calc">
    <div class="picker">${c.order.map((id) => pickChip(c, id, id === s.calc.from, 'calc-from')).join('')}</div>
    <div class="calc-input">
      <input class="num" type="number" min="1" step="1" value="${s.calc.amount}" data-input="calc" aria-label="الكمية">
      <span class="muted" id="calc-unit">${esc(c.f(s.calc.from).unit_ar)} ${esc(c.f(s.calc.from).qty_suffix)} تساوي:</span>
    </div>
    <div class="equivs" id="calc-results">${calcResults(s, c)}</div>
  </section>

  <div class="section-title"><h3>لوحة الأسعار</h3><span>بالدقائق المحلية لكل وحدة</span></div>
  <section class="card">
    <table class="board">
      <thead><tr><th>الميزة</th><th>لما تعطيها</th><th>لما تاخذها</th></tr></thead>
      <tbody>${c.order.map((id) => {
        const f = c.f(id);
        return `<tr>
          <td><span class="fname">${featureIcon(f)}<span>${esc(f.name)}<small>لكل ${esc(f.unit_ar)}</small></span></span></td>
          <td class="n num">${int(f.rate.sell)}</td>
          <td class="n num">${int(f.rate.buy)}</td>
        </tr>`;
      }).join('')}</tbody>
    </table>
    <div class="note" style="padding-top:12px">"لما تعطيها" هو اللي يُحسب لك لما تتنازل عن الميزة، و"لما تاخذها" شامل رسوم التبديل. التبديل إلى البيانات السوشيال والدعم والقسائم والدقائق المحلية مجاني.</div>
  </section>`;
}

export function calcResults(s, c) {
  const a = c.f(s.calc.from);
  const amount = Math.max(0, Number(s.calc.amount) || 0);
  const row = s.matrix?.rows?.[a.id];
  if (!row) return '';
  return c.order.filter((id) => id !== a.id).map((id) => {
    const b = c.f(id);
    const mid = Math.round(amount * row[id].mid * 100) / 100;
    const eff = Math.round(amount * row[id].effective * 100) / 100;
    return `<div class="equiv">${featureIcon(b)}<span class="n">${esc(b.name)}</span>
      <span class="v"><b class="num">${smart(mid)} <span class="muted" style="font-weight:500;font-size:12px">${esc(unitWord(b, mid))}</span></b>
      ${Math.abs(eff - mid) > 1e-9 ? `<small class="num">تحصل فعليًا ${smart(eff)}</small>` : '<small>بدون رسوم</small>'}</span></div>`;
  }).join('');
}

// ---------------------------------------------------------------- value
function value(s, c) {
  const v = s.insights?.value;
  if (!v) return '<div class="empty">جاري التحميل…</div>';
  const good = v.multiple >= 1;
  const max = Math.max(...v.breakdown.map((b) => b.value_sar), v.gained_value_sar, 1);
  const txs = (s.ledger || []).filter((t) => ['swap', 'convert', 'spend', 'gift'].includes(t.kind));
  return `
  <header class="page-head"><h1>فاتورة القيمة</h1><p>هذا الشهر، بأسعار القائمة الرسمية</p></header>
  <section class="receipt">
    <div class="k">استفدت بقيمة</div>
    <div class="vbig num">${int(v.total_value_sar)}<small>ر.س</small></div>
    <span class="multiple ${good ? 'good' : 'low'}">${icon(good ? 'trend' : 'minus')} <span class="num">${times(v.multiple)}</span> ${good ? 'مقابل اللي دفعته' : 'مما دفعت'}</span>
    <div class="vs">
      <div><span class="muted">دفعت</span><b class="num">${sar(v.paid_sar)}</b></div>
      <div><span class="muted">قيمة باقتك كاملة</span><b class="num">${sar(v.plan_list_value_sar)}</b></div>
    </div>
  </section>

  <div class="section-title"><h3>من وين جات القيمة</h3><span>متوقع حتى نهاية الدورة</span></div>
  <section class="card bars">
    ${v.breakdown.map((b) => {
      const f = c.f(b.feature);
      return `<div class="hbar"><div class="top"><span>${esc(f.name)}</span><b class="num">${sar(b.value_sar)}</b></div><div class="bar"><i style="width:${(b.value_sar / max) * 100}%"></i></div></div>`;
    }).join('')}
    ${v.gained_value_sar ? `<div class="hbar"><div class="top"><span>من تبديلاتك</span><b class="num">${sar(v.gained_value_sar)}</b></div><div class="bar gain"><i style="width:${(v.gained_value_sar / max) * 100}%"></i></div></div>` : ''}
  </section>

  <div class="section-title"><h3>عملياتك</h3><span>${txs.length ? int(txs.length) : ''}</span></div>
  <section class="card">${txs.length ? txs.map((t) => txRow(t, c)).join('') : '<div class="empty">ما سويت أي تبديل هذا الشهر بعد</div>'}</section>`;
}

const KIND = { swap: 'تبديل', convert: 'تحويل إلى رصيد إضافي', spend: 'صرف الرصيد الإضافي', purchase: 'شحن توكن', gift: 'هدية ولاء' };
const CUSTOMER_KIND = { ...KIND, gift: 'هدية من Flexi' };

/** One-line description of a transaction. Provider views keep token wording; the phone passes customer = true. */
export function txLine(t, c, customer = false) {
  const d = t.detail;
  if (t.kind === 'purchase') return `${int(d.tokens)} توكن${d.bonus ? ` + ${int(d.bonus)} مكافأة` : ''} مقابل ${sar(d.price_sar)}`;
  if (t.kind === 'gift') return customer ? extraMin(c, d.tokens) : `${int(d.tokens)} توكن مكافأة`;
  const leg = (side, wallet) => (side.feature === TOKENS
    ? (customer ? extraMin(c, wallet) : `${int(wallet)} توكن`)
    : qty(c.f(side.feature), side.units));
  return `${leg(d.from, d.tokens.from_wallet)} ← ${leg(d.to, d.tokens.to_wallet)}`;
}

function txRow(t, c) {
  const d = t.detail;
  const target = t.kind === 'gift' || d.to.feature === TOKENS ? null : c.f(d.to.feature);
  const ic = target ? featureIcon(target) : `<span class="feature-icon">${icon('gift')}</span>`;
  return `<div class="tx">${ic}<span class="d"><b>${CUSTOMER_KIND[t.kind]}</b><small>${esc(txLine(t, c, true))} · ${timeAgo(t.created_at)}</small></span></div>`;
}

// ---------------------------------------------------------------- sheets
export function sheet(s, c) {
  if (!s.sheet) return '';
  const body = { confirm: confirmSheet, done: doneSheet }[s.sheet.type](s, c);
  return `<div class="overlay" data-action="close-sheet" data-self="1"><div class="sheet" role="dialog" aria-modal="true">${'<div class="grab"></div>'}${body}</div></div>`;
}

function confirmSheet(s, c) {
  const sg = s.sheet.suggestion;
  const q = sg.quote;
  const a = c.f(q.from.feature);
  const b = c.f(q.to.feature);
  const fromNote = q.tokens.from_wallet
    ? `+ ${extraMin(c, q.tokens.from_wallet)}`
    : eqLocal(c, a, q.from.units);
  return `
    <h2>${esc(sg.headline)}</h2>
    <p class="sub">${esc(sg.reasons[0])}</p>
    <div class="trade">
      <div class="side">${featureIcon(a)}<b>${esc(qty(a, q.from.units))}</b>${fromNote ? `<small>${esc(fromNote)}</small>` : ''}</div>
      <span class="arrow">${icon('swap')}</span>
      <div class="side get">${featureIcon(b)}<b>${esc(qty(b, q.to.units))}</b><small class="num">قيمتها ${sar(q.to.units * b.list_price)}</small></div>
    </div>
    ${summary(q, c)}
    <div style="display:grid;gap:8px;margin-top:16px">
      <button class="btn btn-gold btn-block" data-action="accept-suggestion" ${s.busy ? 'disabled' : ''}>${s.busy ? 'جاري التنفيذ…' : 'بدّل الآن'}</button>
      <button class="btn btn-ghost btn-block" data-action="edit-suggestion">عدّل الكمية</button>
    </div>`;
}

function doneSheet(s, c) {
  const d = s.sheet.tx.detail;
  const to = c.f(d.to.feature);
  const rowOf = (fid) => s.wallet.features.find((r) => r.feature === fid);
  const lines = [];
  if (d.from.feature !== TOKENS) {
    const f = c.f(d.from.feature);
    const r = rowOf(f.id);
    lines.push([`المتبقي من ${esc(f.name)}`, r ? units(f, Math.floor(Math.max(r.remaining, 0) * 10 + 1e-9) / 10) : '—']);
  } else {
    lines.push(['رصيدك الإضافي', esc(extraMin(c, s.wallet.tokens.balance))]);
  }
  const r = rowOf(to.id);
  lines.push([`رصيدك من ${esc(to.name)}`, r ? units(to, Math.floor(Math.max(r.remaining, 0) * 10 + 1e-9) / 10) : '—']);
  if (d.from.feature !== TOKENS && s.wallet.tokens.balance) lines.push(['رصيدك الإضافي', esc(extraMin(c, s.wallet.tokens.balance))]);
  return `
    <div class="done">
      <div class="check">${icon('check')}</div>
      <h2>تم التبديل</h2>
      <p class="sub">${esc(qty(to, d.to.units))} صارت في باقتك</p>
      <div class="card summary" style="text-align:start;margin-bottom:16px">
        ${lines.map(([k, v]) => `<div class="line"><span>${k}</span><span class="val num">${v}</span></div>`).join('')}
      </div>
      <button class="btn btn-primary btn-block" data-action="close-sheet">تمام</button>
    </div>`;
}
