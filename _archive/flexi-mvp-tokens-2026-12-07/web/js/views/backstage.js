// "Behind the scenes": the provider's view of whatever the member is doing.
import { icon } from '../icons.js';
import { esc, int, ratio, sar, times } from '../format.js';
import { TOKENS, txLine } from './member.js';

const TIER = {
  green: ['badge-green', 'هامش مرتفع · بدون رسوم'],
  amber: ['badge-amber', 'هامش متوسط · رسوم 5%'],
  red: ['badge-red', 'مكلف علينا · رسوم 15%'],
};

export function backstage(s, c) {
  return `
  <aside class="backstage" aria-label="خلف الكواليس">
    <div class="bs-head">
      <span class="eye">${icon('eye')}</span>
      <div><h2>خلف الكواليس</h2><p>نفس العملية، من جهة المزوّد</p></div>
    </div>
    ${focusCard(s, c)}
    ${riskCard(s)}
  </aside>`;
}

function focus(s) {
  if (s.sheet?.type === 'confirm') return { q: s.sheet.suggestion.quote, label: 'الاقتراح المعروض' };
  if (s.tab === 'swap' && s.quote && !s.quoteError) return { q: s.quote, label: 'التسعيرة الحالية' };
  if (s.lastTx && s.lastTx.detail?.economics?.provider) return { q: s.lastTx.detail, label: 'آخر عملية' };
  return null;
}

function focusCard(s, c) {
  const f = focus(s);
  if (!f) return guardCard(s);
  const q = f.q;
  const p = q.economics.provider;
  const toFeature = q.to.feature !== TOKENS ? c.f(q.to.feature) : null;
  const custValue = toFeature ? q.to.units * toFeature.list_price : q.tokens.to_wallet * s.catalog.face_value_sar;
  const guard = s.catalog.max_cost_per_token_sar;
  const cpt = p.cost_per_token_sar;
  const tier = q.destination_tier ? TIER[q.destination_tier] : null;
  const head = `<h3><span>${f.label}</span>${tier ? `<span class="badge ${tier[0]}">${tier[1]}</span>` : ''}</h3>`;
  const what = `<p class="bs-explain" style="margin-bottom:12px">${esc(txLine({ kind: q.kind || 'swap', detail: q }, c))}</p>`;

  if (!toFeature) {
    return `<section class="card bs-card">${head}${what}
      <div class="kv">
        <div><span>تكلفة علينا الآن</span><b class="num">0 ر.س</b></div>
        <div><span>تكلفة محررة لو كان بيستخدمها</span><b class="num">${sar(p.released_cost_sar)}</b></div>
        <div><span>التزام أقصى على التوكن الجديد</span><b class="num">${sar(q.tokens.to_wallet * guard)}</b></div>
      </div>
      <p class="bs-explain" style="margin-top:10px">التوكن ينتهي بعد 60 يومًا، وأي توكن ينصرف تكلفته علينا ما تتجاوز ${sar(guard)}.</p>
    </section>`;
  }

  const share = guard ? Math.min(100, (cpt / guard) * 100) : 0;
  return `
  <section class="card bs-card">${head}${what}
    <div class="versus">
      <div class="cust"><small>العميل يشوف قيمة</small><b class="num">${sar(custValue)}</b></div>
      <div><small>تكلفتها الفعلية علينا</small><b class="num">${sar(p.fulfilment_cost_sar)}</b></div>
    </div>
    <div class="ratio"><span>القيمة عند العميل ÷ تكلفتنا</span><b class="num">${ratio(p.perceived_to_cost)}</b></div>
    <div class="guard">
      <div class="legend"><span>تكلفة كل توكن انصرف</span><b class="num">${sar(cpt, 3)}</b></div>
      <div class="meter"><i class="${share > 90 ? 'warn' : ''}" style="width:${share}%"></i></div>
      <div class="legend"><span>صمام الهامش: ما يتجاوز ${sar(guard, 2)} للتوكن</span><b style="color:var(--green)">محمي</b></div>
    </div>
    <div class="kv" style="margin-top:12px">
      <div><span>رسوم الفرق (spread)</span><b class="num">${int(p.spread_tokens)} توكن</b></div>
      <div><span>تكلفة محررة لو كان بيستخدم المصدر</span><b class="num">${sar(p.released_cost_sar)}</b></div>
      <div><span>صافي التكلفة في أسوأ حالة</span><b class="num">${sar(Math.max(p.fulfilment_cost_sar, 0))}</b></div>
    </div>
  </section>`;
}

function guardCard(s) {
  const cat = s.catalog;
  const plan = cat.plans.find((p) => p.id === s.wallet?.plan.id);
  return `
  <section class="card bs-card">
    <h3><span>صمام الهامش</span><span class="badge badge-ink">مبدأ التسعير</span></h3>
    <p class="bs-explain">التوكن وحدة حسابنا الداخلية، وقيمته <b class="num"> ${sar(cat.face_value_sar)} </b>(سعر الدقيقة المحلية) والعميل ما يشوفه. أي ميزة تنصرف عليها التوكن ما تكلفنا أكثر من <b class="num">${sar(cat.max_cost_per_token_sar, 2)}</b> للتوكن. المحرك يرفع سعر أي ميزة تتجاوز هذا الحد تلقائيًا.</p>
    <div class="ratio"><span>أقل هامش مضمون على التوكن المدفوع</span><b class="num">${Math.round(cat.min_margin_per_paid_token * 100)}%</b></div>
    ${plan ? `<div class="kv" style="margin-top:8px">
      <div><span>${esc(plan.name)}: قيمتها بالتوكن</span><b class="num">${int(plan.tokens)} توكن</b></div>
      <div><span>أسوأ تكلفة لو بدّلها كلها لأغلى ميزة</span><b class="num">${sar(plan.worst_case_cost_sar)}</b></div>
      <div><span>مقابل رسوم شهرية</span><b class="num">${sar(plan.fee_sar)}</b></div>
    </div>` : ''}
    <p class="bs-explain" style="margin-top:12px">ابدأ تبديل من الجوال وشوف التكلفة الحقيقية هنا.</p>
  </section>`;
}

function riskCard(s) {
  const ins = s.insights;
  if (!ins) return '';
  const ch = ins.churn;
  const color = ch.level === 'high' ? '#B23A2A' : ch.level === 'medium' ? '#A86A0B' : '#2F7D4F';
  const label = { high: 'خطر إلغاء مرتفع', medium: 'خطر إلغاء متوسط', low: 'عميل مستقر' }[ch.level];
  const r = 26;
  const circ = 2 * Math.PI * r;
  const retention = ins.suggestions.find((x) => x.kind === 'retention');
  const sent = s.giftSent?.[s.memberId];
  return `
  <section class="card bs-card">
    <h3><span>كشف خطر الإلغاء</span><span class="num muted">قيمة ${times(ins.value.multiple)}</span></h3>
    <div class="risk">
      <svg class="dial" viewBox="0 0 64 64" aria-hidden="true">
        <circle cx="32" cy="32" r="${r}" fill="none" stroke="#E9E3D6" stroke-width="7"/>
        <circle cx="32" cy="32" r="${r}" fill="none" stroke="${color}" stroke-width="7" stroke-linecap="round"
          stroke-dasharray="${(ch.score / 100) * circ} ${circ}" transform="rotate(-90 32 32)"/>
        <text x="32" y="38" text-anchor="middle" fill="#16140F">${ch.score}</text>
      </svg>
      <div><b style="color:${color}">${label}</b><div class="muted" style="font-size:12.5px">يستفيد بـ${times(ins.value.multiple)} مما يدفع</div></div>
    </div>
    ${ch.drivers.length ? `<ul class="drivers">${ch.drivers.map((d) => `<li><span>${esc(d.label)}</span><b class="num">+${d.points}</b></li>`).join('')}</ul>` : ''}
    ${retention ? `
      <div style="margin-top:14px;display:grid;gap:8px">
        <button class="btn btn-primary btn-block" data-action="send-gift" data-tokens="${retention.action.tokens}" ${sent || s.busy ? 'disabled' : ''}>
          ${icon('gift')} ${sent ? 'تم إرسال الهدية' : `أرسل هدية ${int(retention.action.tokens)} توكن`}
        </button>
        <span class="muted" style="font-size:12px;text-align:center">أقصى تكلفة علينا ${sar(ch.gift_max_cost_sar)}، لأنها ما تُصرف إلا على ميزات هامشها مرتفع</span>
      </div>` : ''}
  </section>`;
}

