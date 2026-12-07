// Thin JSON client. Errors carry the server's code and Arabic message.

export class ApiError extends Error {
  constructor(status, error) {
    super(error?.message || 'خطأ غير متوقع');
    this.status = status;
    this.code = error?.code || 'unknown';
    this.details = error?.details || {};
  }
}

async function request(method, path, body) {
  let res;
  try {
    res = await fetch(path, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, { code: 'offline', message: 'تعذر الاتصال بالخادم' });
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, data.error);
  return data;
}

const m = (id) => `/api/members/${encodeURIComponent(id)}`;

export const api = {
  catalog: () => request('GET', '/api/catalog'),
  members: () => request('GET', '/api/members'),
  quote: (spec) => request('POST', '/api/quote', { spec }),
  account: (id) => request('GET', m(id)),
  subscribe: (id, spec) => request('POST', `${m(id)}/subscribe`, { spec }),
  nextPlan: (id, spec) => request('POST', `${m(id)}/next-plan`, { spec }),
  topupQuote: (id, spec) => request('POST', `${m(id)}/topup/quote`, { spec }),
  topup: (id, spec) => request('POST', `${m(id)}/topup`, { spec }),
  invoice: (number) => request('GET', `/api/invoices/${encodeURIComponent(number)}`),
  overview: () => request('GET', '/api/operator/overview'),
  updateRateCard: (values) => request('PUT', '/api/operator/rate-card', { values }),
  advance: (days) => request('POST', '/api/demo/advance', { days }),
  reset: () => request('POST', '/api/demo/reset'),
};
