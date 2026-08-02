/* ═══════════════════════════════════════════════════════
   API 封装 — Token 管理 + SSE 流式 + 上传进度
   ═══════════════════════════════════════════════════════ */

const API_BASE = '/api/v1';

// ─── Token ───────────────────────────────
function getToken() { return localStorage.getItem('token'); }
function setToken(t)  { localStorage.setItem('token', t); }
function clearToken() { localStorage.removeItem('token'); }

// ─── HTTP Wrapper ────────────────────────
async function request(method, path, body = null) {
  const headers = { 'Content-Type': 'application/json' };
  const token = getToken();
  if (token) headers['Authorization'] = `Bearer ${token}`;

  const opts = { method, headers };
  if (body && method !== 'GET') opts.body = JSON.stringify(body);

  const resp = await fetch(`${API_BASE}${path}`, opts);
  const data = await resp.json().catch(() => null);

  if (!resp.ok) {
    const err = new Error(data?.detail || `HTTP ${resp.status}`);
    err.status = resp.status;
    throw err;
  }
  return data;
}

// ─── Auth ────────────────────────────────
const auth = {
  login:    (u, p)   => request('POST', '/users/login', { username: u, password: p }),
  register: (u, e, p) => request('POST', '/users', { username: u, email: e, password: p }),
  me:       ()      => request('GET', '/users/me'),
};

// ─── Knowledge Bases ─────────────────────
const kbs = {
  list:   ()     => request('GET', '/knowledge-bases'),
  create: (data) => request('POST', '/knowledge-bases', data),
  get:    (id)   => request('GET', `/knowledge-bases/${id}`),
  update: (id, d)=> request('PUT', `/knowledge-bases/${id}`, d),
  delete: (id)   => request('DELETE', `/knowledge-bases/${id}`),
  stats:  ()     => request('GET', '/knowledge-bases').then(list => ({
    kb_count: list.length,
    doc_count: list.reduce((sum, kb) => sum + (kb.document_count || 0), 0),
  })),
};

// ─── Documents ───────────────────────────
const docs = {
  list:   (kbId)      => request('GET', `/knowledge-bases/${kbId}/documents`),
  get:    (kbId, dId) => request('GET', `/knowledge-bases/${kbId}/documents/${dId}`),
  delete: (kbId, dId) => request('DELETE', `/knowledge-bases/${kbId}/documents/${dId}`),
  batchDelete: (kbId, ids) => request('POST', `/knowledge-bases/${kbId}/documents/batch-delete`, { ids }),

  /**
   * Upload with progress callback.
   * Returns a promise that resolves with the response data.
   * onProgress({ loaded, total, percent }) is called during upload.
   */
  upload(kbId, file, onProgress) {
    return new Promise((resolve, reject) => {
      const form = new FormData();
      form.append('file', file);

      const xhr = new XMLHttpRequest();
      xhr.open('POST', `${API_BASE}/knowledge-bases/${kbId}/documents/upload`);

      const token = getToken();
      if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`);

      // Progress
      if (onProgress) {
        xhr.upload.addEventListener('progress', e => {
          if (e.lengthComputable) {
            onProgress({
              loaded: e.loaded,
              total: e.total,
              percent: Math.round((e.loaded / e.total) * 100),
            });
          }
        });
      }

      xhr.addEventListener('load', () => {
        try {
          const data = JSON.parse(xhr.responseText);
          if (xhr.status >= 200 && xhr.status < 300) {
            resolve(data);
          } else {
            reject(new Error(data?.detail || `HTTP ${xhr.status}`));
          }
        } catch {
          reject(new Error(`HTTP ${xhr.status}`));
        }
      });

      xhr.addEventListener('error', () => reject(new Error('上传失败，请检查网络')));
      xhr.addEventListener('abort', () => reject(new Error('上传已取消')));

      xhr.send(form);
    });
  },
};

// ─── Chat Sessions ───────────────────────
const sessions = {
  list:   (kbId)      => request('GET', `/chat/${kbId}/sessions`),
  get:    (kbId, sId) => request('GET', `/chat/${kbId}/sessions/${sId}`),
  create: (kbId, d)   => request('POST', `/chat/${kbId}/sessions`, d || {}),
  update: (kbId, sId, d) => request('PUT', `/chat/${kbId}/sessions/${sId}`, d),
  delete: (kbId, sId)    => request('DELETE', `/chat/${kbId}/sessions/${sId}`),
};

// ─── SSE Chat Stream ─────────────────────
async function* chatStream(kbId, question, sessionId) {
  const token = getToken();
  const resp = await fetch(`${API_BASE}/chat/${kbId}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': `Bearer ${token}`,
    },
    body: JSON.stringify({ question, session_id: sessionId }),
  });

  if (!resp.ok) {
    const err = await resp.json().catch(() => ({ detail: `HTTP ${resp.status}` }));
    throw new Error(err.detail);
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split('\n\n');
    buffer = parts.pop();
    for (const part of parts) {
      const line = part.replace(/^data: /, '').trim();
      if (!line) continue;
      try {
        yield JSON.parse(line);
      } catch {
        // skip invalid chunks
      }
    }
  }
}

// ─── Abortable Stream ────────────────────
function createAbortableStream(kbId, question, sessionId) {
  const controller = new AbortController();

  const stream = async function*() {
    const token = getToken();
    const resp = await fetch(`${API_BASE}/chat/${kbId}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify({ question, session_id: sessionId }),
      signal: controller.signal,
    });

    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ detail: `HTTP ${resp.status}` }));
      throw new Error(err.detail);
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split('\n\n');
      buffer = parts.pop();
      for (const part of parts) {
        const line = part.replace(/^data: /, '').trim();
        if (!line) continue;
        try {
          yield JSON.parse(line);
        } catch { /* skip */ }
      }
    }
  };

  return { stream: stream(), abort: () => controller.abort() };
}
