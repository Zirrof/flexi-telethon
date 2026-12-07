// Formatting: Western digits (clearer on stage), Arabic units and plurals.

const nf0 = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 });
const nf2 = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 });

export const int = (n) => nf0.format(Math.round(n));

/** Smart precision: big numbers whole, small ones with decimals. */
export function smart(n) {
  const a = Math.abs(n);
  if (a >= 100) return nf0.format(n);
  if (a >= 10) return nf1.format(n);
  return nf2.format(n);
}

export function sar(n, digits) {
  const d = digits ?? (Number.isInteger(n) || Math.abs(n) >= 100 ? 0 : 2);
  return `${new Intl.NumberFormat('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }).format(n)} ر.س`;
}

export const pct = (x) => `${nf0.format(x * 100)}%`;
// Bidi isolate so '4.7×' never flips to '×4.7' inside Arabic text.
export const times = (x, f = smart) => `\u2066${f(x)}×\u2069`;
export const ratio = (x) => (x == null ? '—' : times(x, (v) => nf1.format(v)));

export function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

/** Arabic counted noun: 3–10 take the plural, everything else the singular. */
export function unitWord(f, n) {
  return Number.isInteger(n) && n >= 3 && n <= 10 ? f.unit_ar_pl : f.unit_ar;
}

/** "175 دقيقة محلية", "شهر بث", "1 جيجا تجوال" */
export function qty(f, n) {
  if (f.unit === 'month' && n === 1) return `شهر ${f.qty_suffix}`;
  return `${smart(n)} ${unitWord(f, n)} ${f.qty_suffix}`.trim();
}

/** "175 دقيقة" (no suffix), for compact rows. */
export function units(f, n) {
  return `${smart(n)} ${unitWord(f, n)}`;
}

export function days(n) {
  if (n === 0) return 'اليوم';
  if (n === 1) return 'يوم';
  if (n === 2) return 'يومين';
  if (n <= 10) return `${n} أيام`;
  return `${n} يومًا`;
}

export function timeAgo(iso) {
  const diff = (Date.now() - new Date(iso).getTime()) / 1000;
  if (diff < 60) return 'الآن';
  if (diff < 3600) return `قبل ${int(diff / 60)} د`;
  if (diff < 86400) return `قبل ${int(diff / 3600)} س`;
  return `قبل ${days(Math.round(diff / 86400))}`;
}

export function greeting() {
  const h = new Date().getHours();
  return h < 12 ? 'صباح الخير' : 'مساء الخير';
}
