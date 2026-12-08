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
  return { home, plan, topup, invoices, conversion }[s.tab](s, c);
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
  const selected = { ...spec, ...spec.demo_options };
  const chips = [
    `${icon('data')}${esc(qty('data_gb', selected.data_gb))}`,
    selected.local_min ? `${icon('phone')}${esc(qty('local_min', selected.local_min))}` : '',
    selected.intl_min ? `${icon('globe')}${esc(qty('intl_min', selected.intl_min))} دولية` : '',
    selected.sms !== undefined ? `${icon('sms')}${selected.sms === UNL ? 'رسائل غير محدودة' : `${int(selected.sms)} رسالة`}` : '',
  ].filter(Boolean);
  return `<div class="chips">${chips.map((x) => `<span class="chip">${x}</span>`).join('')}</div>`;
}

const PRICING_PENDING = 'قيد التسعير';
const PRICED_TOTAL = 'إجمالي البنود المسعّرة';

function linesCard(q, { title = 'ملخص السعر' } = {}) {
  if (!q) return '';
  const pending = q.pending_lines || [];
  return `
  <section class="card summary" aria-label="${title}">
    ${q.lines.map((l) => `<div class="line ${l.id.endsWith('fee') ? 'fee' : ''}"><span><b>${esc(l.label)}</b><small>${esc(l.detail)}</small></span><span class="val num">${money(l.amount)}</span></div>`).join('')}
    ${pending.map((l) => `<div class="line"><span><b>${esc(l.label)}</b><small>${esc(l.detail)}</small></span><span>${PRICING_PENDING}</span></div>`).join('')}
    <div class="line total"><span>${pending.length ? PRICED_TOTAL : 'الإجمالي'}</span><span class="val num">${sar(q.total)}</span></div>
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
  ${a.status === 'new' ? homeNew(c) : homeActive(s, c)}`;
}

function homeNew(c) {
  return `
  <section class="hero">
    <div class="kicker">${mark()} جديد: Flexi</div>
    <h2>ابنِ باقتك بنفسك</h2>
    <p>اختر البيانات والدقائق اللي تحتاجها، وادفع على قدّها. بدون عقد، وتعدّلها كل دورة.</p>
    <button class="btn btn-gold btn-sm" data-action="start-build">ابنِ باقتك</button>
  </section>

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
  const pending = sub.quote.pending_lines?.length;
  const rings = sub.resources.filter((r) => r.unlimited || r.available > 0);
  return `
  <section class="plan" aria-label="باقتك">
    <div class="plan-top">
      <div><small>${pending ? PRICED_TOTAL : 'باقتك المرنة'}</small><h2 class="num">${sar(sub.quote.total)}</h2></div>
      <div class="plan-fee"><span>كل 4 أسابيع</span></div>
    </div>
    ${specChips(sub.spec)}
    ${pending ? `<div class="next-note"><span>${PRICING_PENDING} · ${sub.quote.pending_lines.map((l) => esc(l.label)).join('، ')}</span></div>` : ''}
    ${sub.unl_topup.active && sub.spec.demo_options?.data_gb !== UNL ? `<div class="next-note">${icon('bolt')}<span>بياناتك غير محدودة حتى ${date(cyc.renews_on)}</span></div>` : ''}
    <div class="cycle">
      <div class="bar"><i style="width:${(cyc.elapsed / cyc.days_total) * 100}%"></i></div>
      <div class="cycle-meta"><span>اليوم <b class="num">${cyc.day}</b> من <b class="num">${cyc.days_total}</b></span><span>يتجدد ${date(cyc.renews_on)} (بعد ${days(cyc.days_left)})</span></div>
    </div>
    ${sub.next_spec ? `<div class="next-note">${icon('calendar')}<span>من الدورة الجاية: ${esc(qty('data_gb', sub.next_spec.demo_options?.data_gb ?? sub.next_spec.data_gb))} بـ <b class="num">${sar(sub.next_quote.total)}</b></span></div>` : ''}
    <div class="duo">
      <button class="btn btn-primary" data-action="tab" data-tab="topup">${icon('bolt')} اشحن</button>
      <button class="btn btn-ghost" data-action="tab" data-tab="conversion">${icon('sliders')} حوّل بياناتك</button>
    </div>
  </section>

  <div class="section-title"><h3>استهلاكك هذي الدورة</h3><span>${sub.spend.topups ? `شحنت بـ ${sar(sub.spend.topups)}` : 'متبقي من باقتك'}</span></div>
  <div class="gauges ${rings.length === 3 ? 'three' : ''}">${rings.map((r) => gauge(r, cyc)).join('')}</div>
  ${sub.conversion_balances?.length ? `<section class="card summary conversion-balances">
    ${sub.conversion_balances.map((balance) => `<div class="line"><span>${esc(balance.label)}
      ${balance.country ? `<small>${esc(countryName(balance.country))}</small>` : ''}</span>
      <b class="val">${conversionAmount(balance.unit, exactUnits(balance.unit, balance.quantity))}</b></div>`).join('')}
  </section>` : ''}

  <div class="section-title"><h3>مصروفك هذي الدورة</h3><button class="link" data-action="tab" data-tab="invoices">الفواتير</button></div>
  <section class="card summary">
    <div class="line"><span>الباقة</span><span class="val num">${money(sub.spend.plan)}</span></div>
    <div class="line"><span>الشحن</span><span class="val num">${money(sub.spend.topups)}</span></div>
    <div class="line total"><span>المجموع</span><span class="val num">${sar(sub.spend.total)}</span></div>
  </section>`;
}

function gauge(r, cyc) {
  if (r.unlimited) {
    return `
    <div class="gauge">
      <span class="g-head"><span class="feature-icon">${icon(r.icon)}</span><span class="g-name">${esc(r.name)}</span></span>
      <span class="ring" style="--len:${RING.toFixed(1)};--off:0"><svg viewBox="0 0 92 92" aria-hidden="true"><circle class="track" cx="46" cy="46" r="38"/><circle class="arc" cx="46" cy="46" r="38"/></svg>
        <span class="g-num"><b>∞</b><small>غير محدودة</small></span></span>
      ${r.included === UNL ? '<span class="g-of">ضمن الباقة</span>' : '<span class="g-of">حتى التجديد</span><span class="g-chip">شحن غير محدود</span>'}
    </div>`;
  }
  const ratio = r.available > 0 ? Math.min(1, r.remaining / r.available) : 0;
  const unit = r.id === 'data_gb' ? 'جيجا' : 'دقيقة';
  const shown = r.id === 'data_gb' ? one(Math.floor(r.remaining * 10) / 10) : int(Math.floor(r.remaining));
  const available = r.conversion_available_units === undefined
    ? r.id === 'data_gb' ? one(r.available) : int(r.available)
    : conversionAmount(r.id === 'data_gb' ? 'GB' : 'minute', r.conversion_available_units);
  let tone = 'ok';
  let chip = 'تكفيك للتجديد';
  const depleted = r.conversion_units === undefined ? r.remaining < (r.id === 'data_gb' ? 0.1 : 1) : r.conversion_units === 0;
  if (depleted) {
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
      <span class="g-num">${r.conversion_units === undefined ? `<b class="num">${shown}</b><small>${unit}</small>`
        : r.id === 'data_gb' ? `<b class="num">${conversionNumber.format(r.conversion_units / 1000)}</b><small>جيجا</small>`
          : `<small class="conversion-gauge">${conversionAmount('minute', r.conversion_units)}</small>`}</span>
    </span>
    <span class="g-of">من <span class="num">${available}</span>${r.added ? ` <span class="added num">+${r.id === 'data_gb' ? one(r.added) : int(r.added)} شحن</span>` : ''}</span>
    <span class="g-chip">${chip}</span>
  </div>`;
}

// ---------------------------------------------------------------- conversion
const countryNames = new Intl.DisplayNames(['ar'], { type: 'region' });
const countryName = (code) => countryNames.of(code);
const conversionNumber = new Intl.NumberFormat('en', { maximumFractionDigits: 3 });
const deliveryUnits = { GB: 1000, minute: 60, sms_segment: 1 };
const conversionDisplayNumber = new Intl.NumberFormat('en', { maximumFractionDigits: 2 });
const conversionLabels = { GB: 'جيجا', minute: 'دقيقة', sms_segment: 'جزء رسالة' };

function exactUnits(unit, amount) {
  return Number(BigInt(amount.numerator) * BigInt(deliveryUnits[unit]) / BigInt(amount.denominator));
}

function conversionAmount(unit, units) {
  if (unit === 'minute') {
    const seconds = units % 60;
    return `${int(Math.floor(units / 60))} د${seconds ? ` و${int(seconds)} ث` : ''}`;
  }
  if (unit === 'GB') return `${conversionNumber.format(units / 1000)} جيجا`;
  return `${int(units)} جزء رسالة`;
}

export function conversionSelection(draft) {
  const unit = draft.options.services[draft.sourceId].unit;
  return conversionDisplayAmount(unit, draft.units / deliveryUnits[unit]);
}

function conversionDisplayAmount(unit, quantity) {
  return `${conversionDisplayNumber.format(quantity)} ${conversionLabels[unit]}`;
}

function conversionFeeAmount(quote, unit) {
  const quantity = ({ numerator, denominator }) => Number(numerator) / Number(denominator);
  const { sourceQuantity, sourceValueSAR, switchingFeeSAR } = quote.exact;
  const fee = quantity(sourceQuantity) * (quantity(switchingFeeSAR) / quantity(sourceValueSAR));
  return fee > 0 && fee < 0.01 ? `أقل من 0.01 ${conversionLabels[unit]}` : conversionDisplayAmount(unit, fee);
}

function conversion(s) {
  const draft = s.conversion;
  const head = `<header class="page-head">
    <button class="link conversion-back" data-action="tab" data-tab="home">الرجوع للرئيسية</button>
    <h1>حوّل بياناتك</h1><p>حوّل من رصيدك المتبقي إلى خدمة ثانية خلال نفس الدورة.</p>
  </header>`;
  if (!draft?.options) {
    return `${head}${draft?.error ? `<div class="error" role="alert">${esc(draft.error)}</div>
      <button class="btn btn-ghost" data-action="reload-conversion">أعد المحاولة</button>`
      : '<div class="empty" role="status">جاري تحميل الرصيد…</div>'}`;
  }
  const { sources, services, countries } = draft.options;
  if (!sources.length) return `${head}<div class="empty">ما عندك رصيد قابل للتحويل في هذي الدورة.</div>`;
  const source = services[draft.sourceId];
  const balance = sources.find((item) => item.id === draft.sourceId);
  const step = source.unit === 'GB' ? deliveryUnits.GB : 1;
  const max = Math.floor(balance.available / step) * step;
  const target = services[draft.targetId];
  const option = (value, label, selected) =>
    `<option value="${esc(value)}" ${value === selected ? 'selected' : ''}>${esc(label)}</option>`;
  return `${head}
  <fieldset class="card builder conversion-form" aria-label="خدمات التحويل" ${s.busy ? 'disabled' : ''}>
    <div class="b-row"><label for="conversion-source">تحويل من</label>
      <select id="conversion-source" data-conversion="sourceId">${sources.map(({ id }) =>
        option(id, services[id].label, draft.sourceId)).join('')}</select>
      <small>المتبقي <b>${conversionDisplayAmount(source.unit, balance.available / deliveryUnits[source.unit])}</b></small>
    </div>
    <div class="b-row"><label for="conversion-target">تحويل إلى</label>
      <select id="conversion-target" data-conversion="targetId">
        ${option('', 'اختر الخدمة', draft.targetId)}
        ${Object.entries(services).filter(([id, service]) => id !== draft.sourceId && service.canSwitchIn)
          .map(([id, service]) => option(id, service.label, draft.targetId)).join('')}
      </select>
    </div>
    ${target?.requiresCountry ? `<div class="b-row"><label for="conversion-country">الدولة</label>
      <select id="conversion-country" data-conversion="countryCode">
        ${option('', 'اختر الدولة', draft.countryCode)}
        ${countries.map((code) => [code, countryName(code)]).sort((a, b) => a[1].localeCompare(b[1], 'ar'))
          .map(([code, name]) => option(code, name, draft.countryCode)).join('')}
      </select>
    </div>` : ''}
    <div class="b-row">
      <div class="b-top"><label for="conversion-quantity">الكمية المراد تحويلها</label>
        <b id="conversion-selected">${conversionSelection(draft)}</b></div>
      <input id="conversion-quantity" type="range" min="0" max="${max}" step="${step}"
        value="${draft.units}" aria-valuetext="${conversionSelection(draft)}" data-input="conversion" ${max === 0 ? 'disabled' : ''}>
      <div class="range-ends"><span>${conversionDisplayAmount(source.unit, 0)}</span>
        <span>${conversionDisplayAmount(source.unit, max / deliveryUnits[source.unit])}</span></div>
      ${max === 0 ? '<small>الحد الأدنى للتحويل من البيانات هو 1 جيجا.</small>' : ''}
    </div>
  </fieldset>
  <div id="conversion-quote" aria-live="polite">${conversionQuote(s)}</div>`;
}

export function conversionQuote(s) {
  const draft = s.conversion;
  const { sources, services } = draft.options;
  const sourceUnit = services[draft.sourceId].unit;
  const available = sources.find(({ id }) => id === draft.sourceId).available;
  const target = services[draft.targetId];
  const quote = draft.units > 0 && !draft.pending && !draft.error ? draft.result?.quote : null;
  const amount = (unit, value) => exactUnits(unit, value) / deliveryUnits[unit];
  const row = (label, value) => `<div class="line"><span>${label}</span><b class="val">${value}</b></div>`;
  const percent = quote ? conversionDisplayNumber.format(Number(quote.feeRate) * 100) : '5';
  const zero = draft.units === 0;
  const received = quote ? amount(quote.targetUnit, quote.exact.targetQuantity) : 0;
  const displayedReceived = quote || (zero && target) ? conversionDisplayAmount(
    target.unit, target.unit === 'minute' ? Math.floor(received) : received) : '—';
  const residual = quote ? Number(quote.customerRoundingCreditSAR) : 0;
  return `<section class="conversion-received" aria-label="ستحصل على">
    <span>ستحصل على</span><strong>${displayedReceived}</strong>
  </section>
  <section class="card summary" aria-label="تفاصيل التحويل">
    ${row(`رسوم التحويل (${percent}%)`, quote ? conversionFeeAmount(quote, sourceUnit)
      : zero ? conversionDisplayAmount(sourceUnit, 0) : '—')}
    ${row('الرصيد المتبقي بعد التحويل', quote || zero ? conversionDisplayAmount(sourceUnit,
      quote ? amount(sourceUnit, quote.remainingSourceQuantity) : available / deliveryUnits[sourceUnit]) : '—')}
  </section>
  ${draft.pending ? '<p class="fine" role="status">جاري حساب التحويل…</p>' : ''}
  ${draft.error ? `<div class="error" role="alert">${esc(draft.error)}</div>
    ${draft.reload ? '<button class="btn btn-ghost" data-action="reload-conversion">حدّث الرصيد</button>' : ''}` : ''}
  ${quote ? `<p class="fine">الصلاحية حتى ${date(quote.expiresAt.slice(0, 10))}. ${esc(quote.pricingLabel)}.
    ${quote.exact.customerRoundingCreditSAR.numerator !== '0' ?
      `فرق التقريب المحفوظ لك ${residual < 0.01 ? 'أقل من 0.01' : conversionDisplayNumber.format(residual)} ر.س.` : ''}</p>` : ''}
  ${draft.confirmationError ? `<div class="error" role="alert">${esc(draft.confirmationError)}</div>` : ''}
  <button class="btn btn-primary btn-block conversion-confirm" data-action="confirm-conversion" ${s.busy || !quote ? 'disabled' : ''}>
    ${s.busy ? 'جاري التحويل…' : 'تأكيد التحويل'}</button>`;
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
    ${smsRow(s)}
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

export function planServicePrice(s, id) {
  if (s.draftUnlimited[id]) {
    const price = s.catalog.demo_unlimited_price_h;
    return price === undefined ? '—' : sar(price / 100);
  }
  if (!s.draft[id]) return sar(0);
  const l = s.draftPriceLines.find((x) => x.id === id);
  return l ? sar(l.amount) : '—';
}

export function planQuantity(res, value) {
  if (res === 'data_gb') return `${int(value)} <small>جيجا</small>`;
  if (res === 'sms') return `${int(value)} <small>رسالة</small>`;
  return value ? `${int(value)} <small>دقيقة</small>` : 'بدون';
}

function planQuantityControls(s, res, name, spec, value) {
  const unlimited = s.draftUnlimited[res];
  return `
    <div class="b-val">
      <b class="${unlimited ? '' : 'num'}" id="bv-${res}">${unlimited ? 'غير محدود' : planQuantity(res, value)}</b>
      <button type="button" class="btn btn-ghost btn-sm" data-action="draft-unlimited" data-res="${res}"
        aria-label="غير محدود: ${name}" aria-pressed="${Boolean(unlimited)}">غير محدود</button>
    </div>
    <input type="range" min="${spec.min}" max="${spec.max}" step="${spec.step}" value="${value}" data-input="draft" data-res="${res}" aria-label="${name}"${unlimited ? ' disabled' : ''}>`;
}

function dataRow(s, c) {
  const spec = c.raw.data;
  return `
  <div class="b-row">
    <div class="b-top"><span class="b-name">${icon('data')} البيانات المحلية</span><span class="b-price num" id="bp-data_gb">${planServicePrice(s, 'data_gb')}</span></div>
    ${planQuantityControls(s, 'data_gb', 'البيانات بالجيجا', spec, s.draft.data_gb)}
    <div class="range-ends"><span class="num">${spec.min} جيجا</span><span>أول 10 جيجا ${money(spec.tiers[0].price / 100)}، وبعدها ${money(spec.tiers[1].price / 100)} للجيجا</span><span class="num">${spec.max}</span></div>
  </div>`;
}

function minutesRow(s, c, res, name, ic, note) {
  const spec = c.raw[CARD_KEY[res]];
  return `
  <div class="b-row">
    <div class="b-top"><span class="b-name">${icon(ic)} ${name}</span><span class="b-price num" id="bp-${res}">${planServicePrice(s, res)}</span></div>
    ${planQuantityControls(s, res, name, spec, s.draft[res])}
    <div class="range-ends"><span class="num">0</span><span>${note}</span><span class="num">${int(spec.max)}</span></div>
  </div>`;
}

function smsRow(s) {
  const range = { min: 0, max: 500, step: 1 };
  return `
  <div class="b-row">
    <div class="b-top"><span class="b-name">${icon('sms')} الرسائل المحلية</span>
      ${s.draftSmsBundled ? '' : `<span class="b-price num" id="bp-sms">${smsPrice(s)}</span>`}</div>
    ${planQuantityControls(s, 'sms', 'الرسائل المحلية', range, s.draftSms)}
    <div class="range-ends"><span class="num">${range.min}</span><span>${money(smsRate(s))} للرسالة</span><span class="num">${int(range.max)}</span></div>
  </div>`;
}

function smsRate(s) {
  return (s.catalog.sms_price_h ?? 0) / 100;
}

export function smsPrice(s) {
  if (s.draftUnlimited.sms) return planServicePrice(s, 'sms');
  return sar(Math.round(s.draftSms * (s.catalog.sms_price_h ?? 0)) / 100);
}

export function planDemoOptions(s) {
  const options = {};
  for (const res of RES) {
    if (s.draftUnlimited[res]) options[res] = UNL;
  }
  if (!s.draftSmsBundled) options.sms = s.draftUnlimited.sms ? UNL : s.draftSms;
  return Object.keys(options).length ? options : undefined;
}

export function canSubscribe(s) {
  return s.account.status === 'new' && s.draft && !s.draftErr && !s.busy &&
    (!planDemoOptions(s) || s.catalog.demo_subscription);
}

function planPreview(s) {
  const q = s.draftQ?.quote;
  const options = planDemoOptions(s);
  const rate = s.catalog.demo_unlimited_price_h;
  if (!q || !options) return q;
  if (rate === undefined) return null;
  const lines = q.lines.filter((l) => !Object.hasOwn(options, l.id));
  const fee = lines.pop();
  for (const res of [...RES, 'sms']) {
    const label = res === 'sms' ? 'الرسائل المحلية' : s.catalog.resources[res].name;
    if (options[res] === UNL) {
      lines.push({ id: res, label, detail: 'غير محدود', amount_h: rate, amount: rate / 100 });
    } else if (res === 'sms' && options.sms) {
      const amount_h = options.sms * (s.catalog.sms_price_h ?? 0);
      lines.push({ id: res, label, detail: `${int(options.sms)} رسالة`, amount_h, amount: amount_h / 100 });
    }
  }
  lines.push(fee);
  const total = lines.reduce((sum, l) => sum + l.amount_h, 0) / 100;
  return { ...q, lines, total, pending_lines: [] };
}

export function planSummary(s) {
  if (s.draftErr) return `<div class="error" role="alert">${esc(s.draftErr)}</div>`;
  if (planDemoOptions(s) && !s.catalog.demo_subscription) {
    return '<p class="note-box" role="status">تسعير الخيارات المحددة غير متاح حالياً.</p>';
  }
  return linesCard(planPreview(s));
}

function sameSpec(a, b) {
  const left = { ...a, ...a.demo_options };
  const right = { ...b, ...b.demo_options };
  return [...RES, 'sms'].every((r) => left[r] === right[r]);
}

export function canSavePlan(s) {
  const options = planDemoOptions(s);
  return s.draftQ && !s.busy && (!options || s.catalog.demo_subscription);
}

export function planCta(s) {
  const q = planPreview(s);
  const a = s.account;
  const total = q ? `<div class="pay-total"><b class="num">${sar(q.total)}</b><small>${q.pending_lines?.length ? PRICED_TOTAL : 'كل 4 أسابيع'}</small></div>` : '<div class="pay-total"></div>';
  if (a.status === 'new') {
    return `<div class="paybar">${total}<button class="btn btn-primary" data-action="open-pay" data-what="plan" ${canSubscribe(s) ? '' : 'disabled'}>اشترك</button></div>`;
  }
  const sub = a.subscription;
  const target = sub.next_spec || sub.spec;
  const same = q && sameSpec({ ...s.draft, demo_options: planDemoOptions(s) }, target);
  const label = same ? (sub.next_spec ? 'محفوظة للدورة الجاية' : 'هذي باقتك الحالية') : 'احفظ للدورة الجاية';
  return `<div class="paybar">${total}<button class="btn btn-primary" data-action="save-next" ${canSavePlan(s) && !same ? '' : 'disabled'}>${label}</button></div>`;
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
  const unit = c.raw.topup_unit;
  return `
  <header class="page-head"><h1>اشحن باقتك</h1><p>بسعر الوحدة في باقتك، ورسوم شحن ثابتة ${sar(c.raw.topup_fee / 100)}</p></header>
  <section class="card builder">
    ${dataTopupRow(s, sub, unit.data)}
    ${sub.spec.demo_options?.local_min === UNL ? '' : stepRow(s, 'local_min', 'دقائق محلية إضافية', 'phone', unit.local_min, 50, 'دقيقة')}
    ${sub.spec.demo_options?.intl_min === UNL ? '' : stepRow(s, 'intl_min', 'دقائق دولية إضافية', 'globe', unit.intl_min, 25, 'دقيقة')}
  </section>
  <div id="topup-summary">${topupSummary(s)}</div>
  <p class="fine">${icon('calendar')} الشحنة صالحة حتى نهاية دورتك، ${date(sub.cycle.renews_on)}.</p>
  <div class="sticky-cta" id="topup-cta">${topupCta(s)}</div>`;
}

function dataTopupRow(s, sub, unitH) {
  if (sub.unl_topup.active) {
    return `<div class="b-row static"><span class="b-name">${icon('data')} بيانات إضافية</span><b>${sub.spec.demo_options?.data_gb === UNL ? 'غير محدودة ضمن الباقة' : 'غير محدودة حتى التجديد'}</b></div>`;
  }
  return stepRow(s, 'data_gb', 'بيانات إضافية', 'data', unitH, 1, 'جيجا');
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
      <span class="a num">${i.pricing_pending ? PRICING_PENDING : sar(i.total)}</span>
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
  const q = plan ? (s.sheet.quote || s.draftQ?.quote) : s.topupQ?.quote;
  if (!q) return '';
  const pending = q.pending_lines?.length;
  return `
    <h2>${plan ? 'تأكيد الاشتراك' : 'تأكيد الشحن'}</h2>
    <p class="sub">${plan ? 'تبدأ باقتك الآن وتتجدد كل 4 أسابيع' : 'تنضاف لباقتك فورًا'}</p>
    ${linesCard(q)}
    <div class="method">${icon('card')}<span>مدى ••• 4821</span><span class="badge badge-ink">دفع تجريبي</span></div>
    <button class="btn btn-gold btn-block" data-action="pay" ${s.busy ? 'disabled' : ''}>${pending ? 'أكّد الاشتراك التجريبي' : s.busy ? 'جاري الدفع…' : `ادفع ${sar(q.total)}`}</button>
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
  const pending = inv.pending_lines || [];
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
      <tbody>${inv.lines.map((l) => `<tr><td><b>${esc(l.label)}</b><small>${esc(l.detail)}</small></td><td class="n num">${money(l.amount)}</td></tr>`).join('')}
        ${pending.map((l) => `<tr><td><b>${esc(l.label)}</b><small>${esc(l.detail)}</small></td><td class="n">${PRICING_PENDING}</td></tr>`).join('')}</tbody>
    </table>
    <div class="totals">
      <div class="grand"><span>${pending.length ? PRICED_TOTAL : 'الإجمالي'}</span><span class="num">${sar(inv.total)}</span></div>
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
