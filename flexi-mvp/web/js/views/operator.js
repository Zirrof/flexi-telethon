// Company console (Waha Mobile + Flexi): revenue, rate card, business case,
// subscribers and the invoice ledger.
import { icon } from '../icons.js';
import { UNL, date, esc, int, money, pct, qty, sar } from '../format.js';

const GROUPS = [
  { id: 'plan', title: 'أسعار مكونات الباقة', note: 'لكل 4 أسابيع' },
  { id: 'fees', title: 'رسوم Flexi', note: 'تظهر للعميل كبند مستقل في كل فاتورة' },
  { id: 'topup', title: 'أسعار الشحن', note: 'سعر الوحدة عند الشحن، وفوقها رسوم الشحن' },
];

export function operator(s, c) {
  const o = s.overview;
  if (!o) return '<main class="console"><div class="empty">جاري التحميل…</div></main>';
  return `
  <main class="console">
    <header class="console-head">
      <div>
        <h1>لوحة ${esc(c.operator.name_ar)} <span class="muted">· Flexi</span></h1>
        <p>Flexi منتج نبيعه للمشغّل: يظهر داخل تطبيقه وفواتيره باسمه، ونأخذ ${pct(o.unit_economics.platform_share)} من الرسوم فقط.</p>
      </div>
    </header>
    ${kpis(o)}
    <div class="grid-2">
      ${rateCard(s, o)}
      ${bizCase(s, o)}
    </div>
    <div class="grid-2">
      ${subscribersPanel(o)}
      ${ledgerPanel(o)}
    </div>
  </main>`;
}

// ---------------------------------------------------------------- KPIs
function kpis(o) {
  const k = o.kpis;
  const fees = k.flexi_fees + k.topup_fees;
  return `
  <section class="kpis">
    <div class="card kpi hero"><small>إجمالي المحصّل</small><b class="num">${sar(k.collected)}</b><span class="num">${int(k.invoices)} فاتورة</span></div>
    <div class="card kpi"><small>حصة المشغّل</small><b class="num">${sar(k.operator)}</b><span>الباقات + ${pct(1 - o.unit_economics.platform_share)} من الرسوم</span></div>
    <div class="card kpi"><small>حصة منصة Flexi</small><b class="num">${sar(k.platform)}</b><span>من رسوم ${sar(fees)}</span></div>
    <div class="card kpi"><small>متوسط الباقة</small><b class="num">${sar(o.avg_bill)}</b><span class="num">${int(k.subscribers)} مشترك فعّال</span></div>
    <div class="card kpi"><small>عمليات الشحن</small><b class="num">${int(k.topups)}</b><span>وحدات ${sar(k.topup_units)} + رسوم ${sar(k.topup_fees)}</span></div>
  </section>`;
}

// ---------------------------------------------------------------- rate card
function rateCard(s, o) {
  const d = s.rateDraft || {};
  const dirty = Object.keys(d).length > 0;
  return `
  <section class="card panel">
    <div class="panel-head">
      <div>
        <h2>جدول الأسعار</h2>
        <p>غيّر أي سعر واضغط «احفظ». الأسعار الجديدة تطبق فورًا على أي باقة أو شحن جديد.</p>
      </div>
    </div>
    ${GROUPS.map((g) => `
      <div class="rate-group">
        <div class="rate-group-head"><b>${g.title}</b><small>${g.note}</small></div>
        ${o.rate_fields.filter((f) => f.group === g.id).map((f) => `
          <label class="rate-row">
            <span>${esc(f.label)}</span>
            <span class="rate-input"><input class="cell-input ${d[f.key] != null ? 'changed' : ''}" type="number" min="0" step="0.05" inputmode="decimal"
              value="${d[f.key] ?? f.value}" data-input="rate" data-key="${f.key}" aria-label="${esc(f.label)}"><small>ر.س</small></span>
          </label>`).join('')}
      </div>`).join('')}
    ${s.rateErr ? `<div class="error" role="alert">${esc(s.rateErr)}</div>` : ''}
    <div class="rate-actions">
      <button class="btn btn-primary btn-sm" data-action="save-rates" ${dirty && !s.busy ? '' : 'disabled'}>${icon('check')} احفظ الأسعار</button>
      ${dirty ? '<button class="link" data-action="discard-rates">تراجع</button>' : ''}
    </div>
  </section>`;
}

// ---------------------------------------------------------------- business case
export function bizNumbers(s, o) {
  const ue = o.unit_economics;
  const subs = Math.max(0, Number(s.biz.subs) || 0);
  const tpc = Math.max(0, Number(s.biz.topups) || 0);
  const cycles = ue.cycles_per_year;
  const subFees = subs * cycles * ue.flexi_fee;
  const topFees = subs * cycles * tpc * ue.topup_fee;
  const fees = subFees + topFees;
  const platform = fees * ue.platform_share;
  const planAvg = Math.max(0, o.avg_bill - ue.flexi_fee);
  return { subFees, topFees, fees, platform, operatorFees: fees - platform, plans: subs * cycles * planAvg, planAvg };
}

const M = (n) => (n >= 1e6 ? `${money(n / 1e6)} مليون ر.س` : sar(n));

export function bizResults(s, o) {
  const x = bizNumbers(s, o);
  return `
    <div class="biz-out">
      <div class="biz-big"><small>إيراد الرسوم في السنة</small><b class="num">${M(x.fees)}</b>
        <span>اشتراك ${M(x.subFees)} + شحن ${M(x.topFees)}</span></div>
      <div class="biz-split">
        <div><small>للمشغّل (${pct(1 - o.unit_economics.platform_share)})</small><b class="num">${M(x.operatorFees)}</b></div>
        <div class="fx"><small>لمنصة Flexi (${pct(o.unit_economics.platform_share)})</small><b class="num">${M(x.platform)}</b></div>
      </div>
      <p class="fine">وفوقها إيراد الباقات نفسها للمشغّل: تقريبًا ${M(x.plans)} في السنة (متوسط ${sar(x.planAvg)} للباقة، من المشتركين الحاليين في العرض).</p>
    </div>`;
}

function bizCase(s, o) {
  const ue = o.unit_economics;
  return `
  <section class="card panel biz">
    <div class="panel-head">
      <div>
        <h2>دراسة الجدوى بالأرقام</h2>
        <p>رسوم الاشتراك ${sar(ue.flexi_fee)} لكل دورة، ورسوم الشحن ${sar(ue.topup_fee)} لكل عملية، و${int(ue.cycles_per_year)} دورة في السنة. غيّر الافتراضات:</p>
      </div>
    </div>
    <div class="biz-in">
      <label><span>مشتركين Flexi</span><input class="cell-input wide" type="number" min="0" step="1000" value="${s.biz.subs}" data-input="biz" data-key="subs"></label>
      <label><span>متوسط الشحنات لكل مشترك في الدورة</span><input class="cell-input wide" type="number" min="0" step="0.1" value="${s.biz.topups}" data-input="biz" data-key="topups"></label>
    </div>
    <div id="biz-results">${bizResults(s, o)}</div>
    <p class="fine">افتراضات للعرض، مو أرقام سوق. غيّرها حسب حجم المشغّل.</p>
  </section>`;
}

// ---------------------------------------------------------------- subscribers & ledger
function specText(spec) {
  const selected = { ...spec, ...spec.demo_options };
  const parts = [qty('data_gb', selected.data_gb)];
  if (selected.local_min) parts.push(`${selected.local_min === UNL ? 'غير محدود' : int(selected.local_min)} محلية`);
  if (selected.intl_min) parts.push(`${selected.intl_min === UNL ? 'غير محدود' : int(selected.intl_min)} دولية`);
  if (selected.sms !== undefined) parts.push(selected.sms === UNL ? 'رسائل غير محدودة' : `${int(selected.sms)} رسالة`);
  return parts.join(' · ');
}

function subscribersPanel(o) {
  return `
  <section class="card panel">
    <div class="panel-head"><div><h2>المشتركين</h2><p>كل واحد باقته مختلفة، والسعر من نفس جدول الأسعار.</p></div></div>
    <div class="table-wrap"><table class="data">
      <thead><tr><th>العميل</th><th>الباقة</th><th class="n">الدورة</th><th class="n">السعر</th></tr></thead>
      <tbody>${o.subscribers.length ? o.subscribers.map((x) => `
        <tr><td><b>${esc(x.name)}</b></td><td class="wrap">${esc(specText(x.spec))}</td><td class="n num">${int(x.cycle_no)}</td><td class="n num">${x.pricing_pending ? 'قيد التسعير' : sar(x.total)}</td></tr>`).join('')
        : '<tr><td colspan="4" class="empty">ما فيه مشتركين</td></tr>'}</tbody>
    </table></div>
  </section>`;
}

const KIND_BADGE = { subscription: 'badge-ink', renewal: 'badge-green', topup: 'badge-gold' };

function ledgerPanel(o) {
  return `
  <section class="card panel">
    <div class="panel-head"><div><h2>سجل الفواتير</h2><p>فاتورة لكل دفعة، باسم المشغّل.</p></div></div>
    <div class="table-wrap"><table class="data">
      <thead><tr><th>الفاتورة</th><th>العميل</th><th class="n">الإجمالي</th><th class="n">حصة Flexi</th></tr></thead>
      <tbody>${o.invoices.map((i) => `
        <tr><td><button class="link num" data-action="open-invoice" data-number="${esc(i.number)}">${esc(i.number)}</button><br><span class="badge ${KIND_BADGE[i.kind]}">${esc(i.kind_label)}</span> <small class="subtle">${date(i.issued_at)}</small></td>
        <td>${esc(i.customer)}</td><td class="n num">${i.pricing_pending ? 'قيد التسعير' : money(i.total)}</td><td class="n num">${money(i.platform)}</td></tr>`).join('')}</tbody>
    </table></div>
  </section>`;
}
