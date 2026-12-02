const CACHE = 'atlas-v48';
const ASSETS = [
  '/',
  '/index.html',
  '/politica-privacidade.html',
  '/termos-uso.html',
  '/assets/css/main.css',
  '/assets/css/device-fixes.css',
  '/assets/css/painel.css',
  '/assets/img/icons/logo-atlas-mark-white.png',
  '/assets/js/icons.js',
  '/assets/js/app.js',
  '/assets/js/api.js',
  '/assets/js/notify.js',
  '/assets/js/auth.js',
  '/assets/js/router.js',
  '/assets/js/dashboard.js',
  '/assets/js/notas.js',
  '/assets/js/frequencia.js',
  '/assets/js/comunicados.js',
  '/assets/js/chat.js',
  '/assets/js/biblioteca.js',
  '/assets/js/cantina.js',
  '/assets/js/calendario.js',
  '/assets/js/cronograma.js',
  '/assets/js/ranking.js',
  '/assets/js/admin.js',
  '/assets/js/laboratorios.js',
  '/assets/js/static-pages.js',
  '/assets/js/tarefas.js',
  '/assets/js/mural.js',
  '/assets/js/reunioes.js',
  '/assets/js/diario.js',
  '/assets/js/documentos.js',
  '/assets/js/risco.js',
  '/manifest.json',
];

const FREQ_OFFLINE_STORE = 'atlas-freq-offline';

// ── Install ───────────────────────────────────────────────────────────────────
self.addEventListener('install', e => {
  e.waitUntil(
    caches.open(CACHE).then(c => c.addAll(ASSETS)).then(() => self.skipWaiting())
  );
});

// ── Activate ──────────────────────────────────────────────────────────────────
self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

// ── Fetch ─────────────────────────────────────────────────────────────────────
self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);

  // Same-origin API check — cross-origin requests (dev: porta 8000 ≠ 3000) passam direto
  const isSameOrigin = url.origin === self.location.origin;
  const isApi = isSameOrigin && url.pathname.startsWith('/api/');

  // Intercept offline frequency batch — queue locally (same-origin only)
  if (isApi && url.pathname === '/api/frequencia/batch' && e.request.method === 'POST') {
    e.respondWith(handleFrequênciaBatch(e.request));
    return;
  }

  // Same-origin API: network first, offline error response
  if (isApi) {
    e.respondWith(
      fetch(e.request).catch(() =>
        new Response(JSON.stringify({ detail: 'Sem conexão — operação indisponível offline.' }), {
          status: 503,
          headers: { 'Content-Type': 'application/json' },
        })
      )
    );
    return;
  }

  // Cross-origin requests (ex: API em porta diferente no dev): não intercepta
  if (!isSameOrigin) {
    return;
  }

  // Static: network first para evitar JS antigo preso no cache
  e.respondWith(
    fetch(e.request).then(res => {
      if (res.ok) {
        const clone = res.clone();
        caches.open(CACHE).then(c => c.put(e.request, clone));
      }
      return res;
    }).catch(() => caches.match(e.request).then(cached => cached || caches.match('/index.html')))
  );
});

async function handleFrequênciaBatch(request) {
  try {
    // Online: passa direto
    const res = await fetch(request.clone());
    return res;
  } catch {
    // Offline: salva no IndexedDB para sincronizar depois
    const body = await request.json().catch(() => null);
    if (body) await saveOfflineFrequência(body);
    return new Response(JSON.stringify({
      detail: 'Sem conexão — frequência salva offline e será sincronizada quando a internet voltar.',
      offline: true,
    }), {
      status: 202,
      headers: { 'Content-Type': 'application/json' },
    });
  }
}

async function saveOfflineFrequência(data) {
  const db = await openOfflineDB();
  const tx = db.transaction('frequencia_queue', 'readwrite');
  tx.objectStore('frequencia_queue').add({
    timestamp: Date.now(),
    data,
  });
  await new Promise((res, rej) => { tx.oncomplete = res; tx.onerror = rej; });
}

function openOfflineDB() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open('atlas-offline', 1);
    req.onupgradeneeded = e => {
      const db = e.target.result;
      if (!db.objectStoreNames.contains('frequencia_queue')) {
        db.createObjectStore('frequencia_queue', { autoIncrement: true });
      }
    };
    req.onsuccess = e => resolve(e.target.result);
    req.onerror = () => reject(req.error);
  });
}

// ── Background Sync: sincroniza frequências offline quando online ─────────────
self.addEventListener('sync', e => {
  if (e.tag === 'sync-frequencia') {
    e.waitUntil(syncOfflineFrequência());
  }
});

async function syncOfflineFrequência() {
  const db = await openOfflineDB();
  const tx = db.transaction('frequencia_queue', 'readonly');
  const store = tx.objectStore('frequencia_queue');
  const allKeys = [];
  const allItems = [];

  await new Promise((res) => {
    const cursor = store.openCursor();
    cursor.onsuccess = e => {
      if (e.target.result) {
        allKeys.push(e.target.result.key);
        allItems.push(e.target.result.value);
        e.target.result.continue();
      } else { res(); }
    };
  });

  for (let i = 0; i < allItems.length; i++) {
    try {
      await fetch('/api/frequencia/batch', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        credentials: 'include',
        body: JSON.stringify(allItems[i].data),
      });
      // Remove synced item
      const delTx = db.transaction('frequencia_queue', 'readwrite');
      delTx.objectStore('frequencia_queue').delete(allKeys[i]);
    } catch { break; }
  }
}

// ── Push Notifications ────────────────────────────────────────────────────────
self.addEventListener('push', e => {
  let data = { title: 'ATLAS', body: 'Nova notificação', icon: '/assets/img/icons/logo-atlas-192.png' };
  try { data = { ...data, ...e.data.json() }; } catch {}
  e.waitUntil(
    self.registration.showNotification(data.title, {
      body: data.body,
      icon: data.icon || '/assets/img/icons/logo-atlas-192.png',
      badge: '/assets/img/icons/logo-atlas-192.png',
      data: { url: data.url || '/' },
    })
  );
});

self.addEventListener('notificationclick', e => {
  e.notification.close();
  const url = e.notification.data?.url || '/';
  e.waitUntil(
    self.clients.matchAll({ type: 'window' }).then(clients => {
      const existing = clients.find(c => c.url === url && 'focus' in c);
      if (existing) return existing.focus();
      return self.clients.openWindow(url);
    })
  );
});

// ── Message handler (token relay) ────────────────────────────────────────────
self.addEventListener('message', e => {
  if (e.data?.type === 'SKIP_WAITING') self.skipWaiting();
});
