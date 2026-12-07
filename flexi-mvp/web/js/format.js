// Formatting: Western digits (clearer on stage), Arabic units, plurals and dates.

const nf0 = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 });
const nf2 = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export const int = (n) => nf0.format(Math.round(n));
export const one = (n) => nf1.format(n);

/** Money with halalas: "87.75", "5.00" */
export const money = (n) => nf2.format(n);

/** "87.75 ر.س"; whole numbers without decimals unless `exact` */
export function sar(n, exact = true) {
  const v = !exact && Number.isInteger(n) ? nf0.format(n) : nf2.format(n);
  return `${v} ر.س`;
}

export const pct = (x) => `${nf0.format(x * 100)}%`;

export function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

/** Arabic counted noun: 3–10 take the plural, 2 the dual when given. */
export function count(n, oneWord, few, two) {
  if (n === 2 && two) return two;
  return `${int(n)} ${n >= 3 && n <= 10 ? few : oneWord}`;
}

export const UNL = 'unl';

export function qty(res, n) {
  if (n === UNL) return 'غير محدود';
  if (res === 'data_gb') return `${one(n)} جيجا`;
  return count(n, 'دقيقة', 'دقائق', 'دقيقتين');
}

export function days(n) {
  if (n <= 0) return 'اليوم';
  if (n === 1) return 'يوم';
  if (n === 2) return 'يومين';
  if (n <= 10) return `${n} أيام`;
  return `${n} يومًا`;
}

const MONTHS = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر'];

function parse(iso) {
  // Dates from the server are local wall-clock times; parse without a timezone shift.
  const [d, t = '00:00:00'] = iso.split('T');
  const [y, m, day] = d.split('-').map(Number);
  const [hh, mm] = t.split(':').map(Number);
  return { y, m, day, hh, mm };
}

/** "9 ديسمبر" or "9 ديسمبر 2026" */
export function date(iso, withYear = false) {
  const p = parse(iso);
  return `${p.day} ${MONTHS[p.m - 1]}${withYear ? ` ${p.y}` : ''}`;
}

/** "9 ديسمبر 2026، 10:00 ص" */
export function dateTime(iso) {
  const p = parse(iso);
  const h12 = p.hh % 12 || 12;
  return `${date(iso, true)}، ${h12}:${String(p.mm).padStart(2, '0')} ${p.hh < 12 ? 'ص' : 'م'}`;
}

export function greeting(iso) {
  return parse(iso).hh < 12 ? 'صباح الخير' : 'مساء الخير';
}
