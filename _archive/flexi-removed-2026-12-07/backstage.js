// "Behind the scenes": the operator's view of whatever the customer is doing.
import { icon, mark } from '../icons.js';
import { date, esc, int, money, one, pct, qty, sar } from '../format.js';

export function backstage(s, c) {
  return `
  <aside class="backstage" aria-label="خلف الكواليس">
    <div class="bs-head">
      <span class="eye">${icon('eye')}</span>
      <div><h2>خلف الكواليس</h2><p>نفس العملية، من جهة ${esc(c.operator.name_ar)}</p></div>
    </div>
    ${cards(s, c)}
  </aside>`;
}

function cards(s, c) {
  const a = s.account;
  if (!a) return '';
  if (s.sheet?.type === 'invoice' && s.sheet.invoice) return invoiceCard(s.sheet.invoice, c);
  const what = s.sheet?.type === 'pay' ? s.sheet.what : null;
  if (what === 'topup' || (!what && s.tab === 'topup' && a.status === 'active')) return topupCard(s, c);
  if (what === 'plan' || s.tab === 'plan') return planCard(s, c) + (a.status === 'new' ? sizingCard(a) : '');
  if (a.status === 'new') return sizingCard(a) + principleCard(c);
  return customerCard(s, c);
}

// -- shared ----------------------------------------------------------------------
function split(e, c) {
  const opShare = e.net ? e.operator_net / e.net : 1;
  return `
    <div class="split" aria-label="توزيع الإيراد">
      <div class="bar2"><i style="width:${opShare * 100}%"></i><i class="flexi" style="width:${(1 - opShare) * 100}%"></i></div>
      <div class="legend2"><span><b class="dot op"></b>${esc(c.operator.name_ar)} <b class="num">${sar(e.operator_net)}</b></span>
      <span><b class="dot fx"></b>منصة Flexi <b class="num">${sar(e.platform_net)}</b></span></div>
      <p class="bs-explain">حصة Flexi = ${pct(e.platform_share)} من صافي الرسوم فقط. إيراد الباقة كامل للمشغّل.</p>
    </div>`;
}

function marketBlock(m, intl) {
  if (intl) {
    return `<div class="mkt neutral"><span>فيها دقائق دولية: ما لها باقة ثابتة مقابلة في السوق. المشغلين يبيعون الدولي كحزم منفصلة لكل دولة.</span></div>`;
  }
  if (!m) return '';
  const p = m.plan;
  const good = m.saving > 0;
  const spec = [p.gb == null ? 'بيانات غير محدودة' : `${int(p.gb)} جيجا`, p.minutes == null ? 'دقائق غير محدودة' : `${int(p.minutes)} دقيقة`, `سوشيال: ${p.social}`].join(' · ');
  return `
    <div class="mkt ${good ? 'good' : 'bad'}">
      <small>أرخص باقة ثابتة في السوق تغطي نفس الاحتياج</small>
      <div class="mkt-row"><b>${esc(p.operator)} · ${esc(p.name)}</b><b class="num">${sar(p.price)}</b></div>
      <small>${esc(spec)}</small>
      <div class="mkt-verdict">${good ? `${icon('trend')} العميل يوفّر <b class="num">${sar(m.saving)}</b> كل 4 أسابيع` : `${icon('info')} الباقة الثابتة أرخص بـ <b class="num">${sar(-m.saving)}</b> لهذا الاحتياج`}</div>
    </div>`;
}

function benchmarkFoot(c) {
  const b = c.benchmark.market;
  return `<p class="bs-explain foot">قارنّا ${int(b.needs)} احتياج: Flexi مع رسومه أرخص من أرخص باقة ثابتة في السوق في <b>${pct(b.cheaper_share)}</b> منها، والوسيط توفير <b class="num">${sar(b.median_saving)}</b>.</p>`;
}

// -- plan being built --------------------------------------------------------------
function planCard(s, c) {
  const d = s.draftQ;
  if (!d) return '<section class="card bs-card"><div class="empty">جاري التسعير…</div></section>';
  const q = d.quote;
  const e = d.economics;
  return `
  <section class="card bs-card">
    <h3><span>التسعيرة الحالية</span><span class="badge badge-ink">كل 4 أسابيع</span></h3>
    <div class="versus">
      <div class="cust"><small>العميل يدفع</small><b class="num">${money(q.total)}</b><small>شامل الضريبة</small></div>
      <div><small>صافي الإيراد</small><b class="num">${money(e.net)}</b><small>قبل الضريبة</small></div>
    </div>
    <div class="kv" style="margin-top:12px">
      <div><span>الباقة نفسها</span><b class="num">${sar(e.units_net)}</b></div>
      <div><span>رسوم Flexi</span><b class="num">${sar(e.fees_net)}</b></div>
      <div><span>ضريبة القيمة المضافة (تُورَّد للزكاة والضريبة)</span><b class="num">${sar(e.vat)}</b></div>
    </div>
    ${split(e, c)}
    ${marketBlock(d.market, q.spec.intl_min > 0)}
    ${benchmarkFoot(c)}
  </section>`;
}

function sizingCard(a) {
  const z = a.sizing;
  const h = a.member.history;
  return `
  <section class="card bs-card">
    <h3><span>من وين جا الاقتراح؟</span><span class="badge badge-gold">${icon('spark')} حجم ذكي</span></h3>
    <table class="mini">
      <thead><tr><th></th>${h.map((m) => `<th>${esc(m.month)}</th>`).join('')}<th>المقترح</th></tr></thead>
      <tbody>
        <tr><td>بيانات</td>${h.map((m) => `<td class="num">${one(m.data_gb)}</td>`).join('')}<td class="num"><b>${esc(qty('data_gb', z.spec.data_gb))}</b></td></tr>
        <tr><td>محلي</td>${h.map((m) => `<td class="num">${int(m.local_min)}</td>`).join('')}<td class="num"><b>${int(z.spec.local_min)}</b></td></tr>
        <tr><td>دولي</td>${h.map((m) => `<td class="num">${int(m.intl_min)}</td>`).join('')}<td class="num"><b>${int(z.spec.intl_min)}</b></td></tr>
      </tbody>
    </table>
    <p class="bs-explain" style="margin-top:10px">متوسط آخر 3 أشهر + 10% احتياط، والتطبيقات اللي استخدمها شهرين على الأقل. قواعد واضحة، كل رقم له سبب.</p>
  </section>`;
}

function principleCard(c) {
  const ue = c.raw;
  return `
  <section class="card bs-card">
    <h3><span>كيف يكسب الطرفين</span>${mark()}</h3>
    <div class="kv">
      <div><span>أسعار الوحدات</span><b>مبنية على 38 باقة رسمية في السوق</b></div>
      <div><span>رسوم اشتراك Flexi</span><b class="num">${sar(ue.flexi_fee / 100)} / دورة</b></div>
      <div><span>رسوم الشحن</span><b class="num">${sar(ue.topup_fee / 100)} / عملية</b></div>
    </div>
    ${benchmarkFoot(c)}
  </section>`;
}

// -- top-up ------------------------------------------------------------------------
function topupCard(s, c) {
  const t = s.topupQ;
  if (!t) {
    return `<section class="card bs-card"><h3><span>الشحن من جهة المشغّل</span></h3><p class="bs-explain">${s.topupErr ? esc(s.topupErr) : 'اختر كمية تشحنها.'}</p></section>`;
  }
  const q = t.quote;
  const e = t.economics;
  return `
  <section class="card bs-card">
    <h3><span>الشحن من جهة المشغّل</span><span class="badge badge-ink">عملية واحدة</span></h3>
    <div class="versus">
      <div class="cust"><small>العميل يدفع</small><b class="num">${money(q.total)}</b><small>شامل الضريبة</small></div>
      <div><small>صافي الإيراد</small><b class="num">${money(e.net)}</b><small>قبل الضريبة</small></div>
    </div>
    <div class="kv" style="margin-top:12px">
      <div><span>الوحدات</span><b class="num">${sar(e.units_net)}</b></div>
      <div><span>رسوم الشحن</span><b class="num">${sar(e.fees_net)}</b></div>
      <div><span>ضريبة القيمة المضافة</span><b class="num">${sar(e.vat)}</b></div>
    </div>
    ${split(e, c)}
    ${t.market.map((m) => `
      <div class="mkt good">
        <small>أرخص إضافة رسمية اليوم لنفس الكمية</small>
        <div class="mkt-row"><b>${esc(m.ref.operator)} · ${esc(m.ref.name)}${m.packs > 1 ? ` × ${int(m.packs)}` : ''}</b><b class="num">${sar(m.market_price)}</b></div>
        <small>${esc(qty(m.resource, m.ref.qty))} بـ ${sar(m.ref.price)}، صالحة ${esc(m.ref.validity)}</small>
      </div>`).join('')}
    <p class="bs-explain foot">الشحن المتكرر إشارة: Flexi يقترح على العميل يكبّر باقته للدورة الجاية، فيتحول دخل الشحن المتقطع إلى إيراد ثابت كل دورة.</p>
  </section>`;
}

// -- invoice -----------------------------------------------------------------------
function invoiceCard(inv, c) {
  const e = inv.economics;
  return `
  <section class="card bs-card">
    <h3><span>الفاتورة من جهة المشغّل</span><span class="badge badge-gold">${esc(inv.kind_label)}</span></h3>
    <div class="kv">
      <div><span>رقم الفاتورة</span><b class="num">${esc(inv.number)}</b></div>
      <div><span>صافي قبل الضريبة</span><b class="num">${sar(e.net)}</b></div>
      <div><span>ضريبة 15% (تُورَّد للزكاة والضريبة)</span><b class="num">${sar(e.vat)}</b></div>
    </div>
    ${split(e, c)}
    <div class="mkt neutral">
      <small>رمز QR في الفاتورة</small>
      <span>يحمل 5 حقول بصيغة TLV: اسم البائع، الرقم الضريبي، وقت الفاتورة، الإجمالي، والضريبة. هذا شكل رمز «فاتورة» في المرحلة الأولى من الفوترة الإلكترونية.</span>
    </div>
    <p class="bs-explain foot">كل دفعة لها فاتورة مستقلة: الاشتراك، وكل شحنة، وكل تجديد. العميل يشوف وين راحت فلوسه بالضبط، وهذا يقلل اتصالات «ليش فاتورتي كذا؟».</p>
  </section>`;
}

// -- active customer (home / invoices) ----------------------------------------------
function customerCard(s, c) {
  const a = s.account;
  const sub = a.subscription;
  const sg = a.suggestions || {};
  const urgent = sub.resources.filter((r) => !r.unlimited && r.daily && r.available).sort((x, y) => (y.shortfall - x.shortfall))[0];
  const rs = sg.resize;
  return `
  <section class="card bs-card">
    <h3><span>${esc(a.member.name)}: هذي الدورة</span><span class="badge badge-ink">الدورة ${int(sub.cycle.no)}</span></h3>
    <div class="kv">
      <div><span>الباقة</span><b class="num">${sar(sub.spend.plan)}</b></div>
      <div><span>الشحن</span><b class="num">${sar(sub.spend.topups)}</b></div>
      <div><span>المجموع</span><b class="num">${sar(sub.spend.total)}</b></div>
      <div><span>الفواتير كلها</span><b class="num">${int(a.invoices.length)}</b></div>
    </div>
    ${urgent ? `<div class="mkt neutral"><small>التوقع حتى ${date(sub.cycle.renews_on)}</small>
      <span>معدل الاستهلاك ${esc(urgent.id === 'data_gb' ? `${one(urgent.daily)} جيجا` : `${int(urgent.daily)} دقيقة`)} يوميًا، والمتوقع ${esc(qty(urgent.id, Math.ceil(urgent.projected)))} من أصل ${esc(qty(urgent.id, urgent.available))}.${urgent.shortfall >= 0.5 ? ' فظهر للعميل تنبيه يشحن قبل لا تخلص.' : ' الباقة تكفي للتجديد.'}</span></div>` : ''}
    ${rs ? `<div class="mkt ${rs.kind === 'grow' ? 'good' : 'neutral'}"><small>اقتراح الدورة الجاية</small>
      <span>${rs.kind === 'grow'
        ? `لو قبِل العميل: الباقة تصير <b class="num">${sar(rs.price_next)}</b> (+${money(rs.diff)} كل دورة، إيراد ثابت) بدل شحنات متقطعة.`
        : `لو قبِل العميل: يوفّر <b class="num">${sar(-rs.diff)}</b>. نخسر شوي إيراد ونكسب عميل يثق إننا ما نستغله.`}</span></div>` : ''}
    ${marketBlock(sub.market, sub.spec.intl_min > 0)}
  </section>`;
}
