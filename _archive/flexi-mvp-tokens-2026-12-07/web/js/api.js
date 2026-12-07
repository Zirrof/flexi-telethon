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
  matrix: () => request('GET', '/api/matrix'),
  members: () => request('GET', '/api/members'),
  wallet: (id) => request('GET', m(id)),
  insights: (id) => request('GET', `${m(id)}/insights`),
  ledger: (id) => request('GET', `${m(id)}/ledger`),
  quote: (id, body) => request('POST', `${m(id)}/quote`, body),
  exchange: (id, body) => request('POST', `${m(id)}/exchange`, body),
  purchase: (id, packId) => request('POST', `${m(id)}/purchase`, { pack_id: packId }),
  gift: (id, tokens) => request('POST', `${m(id)}/gift`, { tokens }),
  overview: () => request('GET', '/api/provider/overview'),
  updateRateCard: (body) => request('PUT', '/api/provider/rate-card', body),
  reset: () => request('POST', '/api/demo/reset'),
};
