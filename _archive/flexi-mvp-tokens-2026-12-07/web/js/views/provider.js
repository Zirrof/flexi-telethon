// Provider console: economics, margin guard, rate card, exchange matrix, churn roster, ledger.
import { icon } from '../icons.js';
import { esc, int, pct, ratio, sar, smart, timeAgo, times } from '../format.js';
import { TOKENS, txLine } from './member.js';

const KIND = { swap: 'تبديل', convert: 'تحويل لتوكن', spend: 'صرف توكن', purchase: 'شحن توكن', gift: 'هدية ولاء' };
const TIER = { green: ['badge-green', 'مرتفع'], amber: ['badge-amber', 'متوسط'], red: ['badge-red', 'مكلف'] };

export function provider(s, c) {
  const o = s.overview;
  if (!o) return '<div class="console"><div class="empty">جاري التحميل…</div></div>';
  return `
  <main class="console">
    <header class="console-head">
      <h1>لوحة المزوّد</h1>
      <p>العميل يحس إنه كسب، والهامش محفوظ بالأرقام.</p>
    </header>
    ${kpis(o)}
    ${guardPanel(o, s)}
    ${rateCard(s, c)}
    ${matrixPanel(s, c)}
    <div class="grid-2">
      ${rosterPanel(o, s)}
      ${ledgerPanel(o, c)}
    </div>
  </main>`;
}

function kpis(o) {
  const k = o.kpis;
  return `
  <section class="kpis">
    <div class="card kpi hero"><small>القيمة عند العميل ÷ تكلفتنا</small><b class="num">${ratio(k.value_to_cost)}</b><span>على كل التبديلات</span></div>
    <div class="card kpi"><small>قيمة سلّمناها للعملاء</small><b class="num">${sar(k.customer_value_sar)}</b><span>بأسعار القائمة</span></div>
    <div class="card kpi"><small>تكلفتها الفعلية علينا</small><b class="num">${sar(k.fulfilment_cost_sar)}</b><span class="num">${int(k.exchanges)} ${k.exchanges >= 3 && k.exchanges <= 10 ? 'عمليات' : 'عملية'} تبديل</span></div>
    <div class="card kpi"><small>رسوم التبديل المحتجزة</small><b class="num">${sar(k.spread_tokens * o.guard.face_value_sar)}</b><span class="num">${int(k.spread_tokens)} توكن فرق سعر</span></div>
    <div class="card kpi"><small>توكن قائم في المحافظ</small><b class="num">${int(k.tokens_outstanding)}</b><span class="num">أقصى التزام ${sar(k.liability_worst_case_sar)}</span></div>
  </section>`;
}

function guardPanel(o, s) {
  const g = o.guard;
  return `
  <section class="card panel">
    <div class="panel-head">
      <div>
        <h2>صمام الهامش</h2>
        <p>التوكن وحدة حساب داخلية، وقيمته سعر الدقيقة المحلية (${sar(g.face_value_sar)})، والعميل ما يشوفه. المحرك يضمن أن أي توكن، مهما انصرف عليه، ما يكلفنا أكثر من ${sar(g.max_cost_per_token_sar, 2)}، والمكافآت ما تتجاوز ${sar(g.restricted_max_cpt_sar, 2)} لأنها ممنوعة على الميزات المكلفة.</p>
      </div>
      <span class="badge badge-ink" style="font-size:13px;padding:6px 12px">هامش مضمون ≥ ${pct(g.min_margin_per_paid_token)}</span>
    </div>
    <div>
      <div class="table-wrap">
        <table class="data">
          <thead><tr><th>الباقة</th><th class="n">الرسوم</th><th class="n">قيمتها بالتوكن</th><th class="n">أسوأ تكلفة</th><th class="n">أقل هامش</th></tr></thead>
          <tbody>${o.plans.map((p) => `<tr><td><b>${esc(p.name)}</b></td><td class="n num">${sar(p.fee_sar)}</td><td class="n num">${int(p.tokens)}</td><td class="n num">${sar(p.worst_case_cost_sar)}</td><td class="n num"><b>${pct(p.margin_floor)}</b></td></tr>`).join('')}</tbody>
        </table>
        <p class="muted" style="font-size:12px;margin:10px 0 0">أسوأ تكلفة = لو العميل بدّل كل باقته إلى أغلى ميزة علينا. الباقة تبقى رابحة حتى في هالحالة.</p>
      </div>
    </div>
  </section>`;
}

function rateCard(s, c) {
  const d = s.rateDraft || {};
  const guard = d.guard ?? s.catalog.max_cost_per_token_sar;
  const prev = s.prevRates || {};
  return `
  <section class="card panel">
    <div class="panel-head">
      <div>
        <h2>جدول الأسعار والمحرك</h2>
        <p>غيّر سعر القائمة أو التكلفة علينا، والمحرك يعيد تسعير كل ميزة بالتوكن ويحدّث الفروقات كلها. السعر = الأعلى بين قيمتها بالدقائق المحلية وتكلفتها ÷ الصمام.</p>
      </div>
      <div class="guard-input">
        <label for="guard">الصمام (ر.س/توكن)</label>
        <input id="guard" class="cell-input ${d.guard != null ? 'changed' : ''}" type="number" step="0.005" min="0.01" value="${guard}" data-input="guard">
        <button class="btn btn-primary btn-sm" data-action="save-rates" ${s.busy ? 'disabled' : ''}>أعد التسعير</button>
      </div>
    </div>
    ${s.rateError ? `<div class="error" style="margin-bottom:12px">${esc(s.rateError)}</div>` : ''}
    <div class="table-wrap">
      <table class="data">
        <thead><tr>
          <th>الميزة</th><th class="n">سعر القائمة (ر.س)</th><th class="n">التكلفة علينا (ر.س)</th>
          <th class="n">سعر بالقيمة</th><th class="n">حد الصمام</th><th class="n">تبيعها بـ</th><th class="n">تشتريها بـ</th>
          <th class="n">تكلفة/توكن</th><th class="n">الهامش</th>
        </tr></thead>
        <tbody>${c.order.map((id) => {
          const f = c.f(id);
          const r = f.rate;
          const e = d[id] || {};
          const moved = prev[id] != null && prev[id] !== r.sell;
          const t = TIER[r.tier];
          return `<tr>
            <td><span class="fname">${icon(f.icon)}${esc(f.name)} <span class="subtle" style="font-weight:400">/ ${esc(f.unit_ar)}</span></span></td>
            <td class="n"><input class="cell-input ${e.list_price != null ? 'changed' : ''}" type="number" step="0.05" min="0.01" value="${e.list_price ?? f.list_price}" data-input="rate" data-feature="${id}" data-field="list_price" aria-label="سعر القائمة ${esc(f.name)}"></td>
            <td class="n"><input class="cell-input ${e.cost != null ? 'changed' : ''}" type="number" step="0.05" min="0" value="${e.cost ?? f.cost}" data-input="rate" data-feature="${id}" data-field="cost" aria-label="التكلفة ${esc(f.name)}"></td>
            <td class="n num">${int(r.value_rate)}</td>
            <td class="n num">${int(r.guard_rate)}</td>
            <td class="n num"><b>${int(r.sell)}</b>${r.guarded ? ' <span class="up" title="الصمام رفع السعر">▲</span>' : ''}${moved ? ` <span class="subtle">(كان ${int(prev[id])})</span>` : ''}</td>
            <td class="n num">${int(r.buy)}</td>
            <td class="n num">${sar(r.cost_per_token, 3)}</td>
            <td class="n"><span class="badge ${t[0]}">${t[1]}</span></td>
          </tr>`;
        }).join('')}</tbody>
      </table>
    </div>
    <p class="muted" style="font-size:12px;margin:12px 0 0">▲ يعني أن الصمام رفع السعر فوق قيمته، لأن تكلفته علينا عالية. "تشتريها بـ" تشمل رسوم الفرق: 0% للهامش المرتفع، 5% للمتوسط، 15% للمكلف.</p>
  </section>`;
}

function matrixPanel(s, c) {
  const m = s.matrix;
  if (!m) return '';
  const mode = s.matrixMode;
  const vals = [];
  m.order.forEach((a) => m.order.forEach((b) => { if (a !== b) vals.push(m.rows[a][b][mode]); }));
  const lo = Math.log10(Math.min(...vals));
  const hi = Math.log10(Math.max(...vals));
  const cell = (v) => {
    const t = (Math.log10(v) - lo) / (hi - lo || 1);
    const bg = `rgba(242, 180, 52, ${(0.06 + t * 0.86).toFixed(3)})`;
    const txt = v >= 1 ? smart(v) : String(Number(v.toPrecision(2)));
    return { bg, txt };
  };
  return `
  <section class="card panel">
    <div class="panel-head">
      <div>
        <h2>مصفوفة الفروقات بين كل الميزات</h2>
        <p>كل خانة: وحدة واحدة من ميزة الصف تساوي كم من ميزة العمود. مثال: الصف "دقائق دولية" والعمود "دقائق محلية" = ${smart(m.rows.intl_min.local_min.mid)}.</p>
      </div>
      <div class="segmented" role="group" aria-label="نوع السعر">
        <button data-action="matrix-mode" data-mode="mid" aria-pressed="${mode === 'mid'}">السعر المرجعي</button>
        <button data-action="matrix-mode" data-mode="effective" aria-pressed="${mode === 'effective'}">بعد الرسوم</button>
      </div>
    </div>
    <div class="table-wrap">
      <table class="matrix">
        <thead><tr><th></th>${m.order.map((b) => `<th class="col-h"><div>${icon(c.f(b).icon)}<span>${esc(c.f(b).short)}</span></div></th>`).join('')}</tr></thead>
        <tbody>${m.order.map((a) => `<tr>
          <th class="row-h"><span class="fname" style="display:flex;gap:6px;align-items:center">${icon(c.f(a).icon)} 1 ${esc(c.f(a).unit_ar)} ${esc(c.f(a).qty_suffix)}</span></th>
          ${m.order.map((b) => {
            if (a === b) return '<td class="self">—</td>';
            const v = m.rows[a][b][mode];
            const { bg, txt } = cell(v);
            return `<td style="background:${bg}" title="1 ${esc(c.f(a).name)} = ${txt} ${esc(c.f(b).unit_ar)} ${esc(c.f(b).qty_suffix)}">${txt}</td>`;
          }).join('')}
        </tr>`).join('')}</tbody>
      </table>
    </div>
    <div class="matrix-legend"><span>الأغمق = ميزة الصف أغلى بكثير من ميزة العمود</span><span>${mode === 'mid' ? 'السعر المرجعي: تبيعها بـ ÷ تبيعها بـ' : 'بعد الرسوم: تبيعها بـ ÷ تشتريها بـ'}</span></div>
  </section>`;
}

function rosterPanel(o, s) {
  return `
  <section class="card panel">
    <div class="panel-head"><div><h2>كشف خطر الإلغاء</h2><p>النظام يتدخل قبل ما يلغي العميل، بهدية تكلفتها محسوبة.</p></div></div>
    <div class="table-wrap">
      <table class="data roster">
        <thead><tr><th>العميل</th><th>الخطر</th><th>الأسباب</th><th></th></tr></thead>
        <tbody>${o.members.map((m) => {
          const ch = m.churn;
          const sent = s.giftSent?.[m.id];
          return `<tr>
            <td><div class="who"><span class="avatar">${esc(m.name[0])}</span><div><b>${esc(m.name)}</b><small>${esc(m.plan)} · قيمة <span class="num">${times(m.value_multiple)}</span></small></div></div></td>
            <td><div class="score ${ch.level}"><b class="num">${ch.score}</b><div class="bar"><i style="width:${ch.score}%"></i></div></div></td>
            <td class="drv">${ch.drivers.length ? ch.drivers.slice(0, 2).map((d) => esc(d.label)).join('، ') : '<span class="subtle">لا مؤشرات</span>'}</td>
            <td>${ch.gift_tokens ? `<button class="btn btn-ghost btn-sm" data-action="send-gift" data-member="${m.id}" data-tokens="${ch.gift_tokens}" ${sent || s.busy ? 'disabled' : ''}>${icon('gift')} ${sent ? 'أُرسلت' : int(ch.gift_tokens)}</button>` : ''}</td>
          </tr>`;
        }).join('')}</tbody>
      </table>
    </div>
  </section>`;
}

function ledgerPanel(o, c) {
  return `
  <section class="card panel">
    <div class="panel-head"><div><h2>سجل العمليات</h2><p>كل عملية بقيمتها عند العميل وتكلفتها علينا.</p></div></div>
    <div class="table-wrap">
      <table class="data">
        <thead><tr><th>العميل</th><th>العملية</th><th class="n">القيمة للعميل</th><th class="n">تكلفتنا</th></tr></thead>
        <tbody>${o.ledger.map((t) => {
          const d = t.detail;
          let val = '—';
          let cost = '—';
          if (t.kind === 'purchase') { val = `+${sar(d.price_sar)} إيراد`; cost = `≤ ${sar(d.economics.worst_case_cost_sar)}`; }
          else if (t.kind === 'gift') { val = `${int(d.tokens)} توكن`; cost = `≤ ${sar(d.economics.worst_case_cost_sar)}`; }
          else if (d.to.feature !== TOKENS) { val = sar(d.to.units * c.f(d.to.feature).list_price); cost = sar(d.economics.provider.fulfilment_cost_sar); }
          else { val = `${int(d.tokens.to_wallet)} توكن`; cost = sar(0); }
          return `<tr>
            <td><b>${esc(t.member_name)}</b><div class="subtle" style="font-size:11px">${timeAgo(t.created_at)}</div></td>
            <td><b>${KIND[t.kind]}</b><div class="subtle" style="font-size:12px;white-space:normal">${esc(txLine(t, c))}</div></td>
            <td class="n num">${val}</td><td class="n num">${cost}</td>
          </tr>`;
        }).join('')}</tbody>
      </table>
    </div>
  </section>`;
}
