// LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
// Creado: 2026-12-28 | Editado: 2026-12-28

(() => {
  'use strict';

  const QUEUE_KEY = 'lexai_offline_queue_v1';
  const TOKEN_KEY = 'lexai_mobile_sync_token_v1';
  const SYNC_ENDPOINT = '/api/v1/sync/queue';

  const netChip = document.getElementById('net-chip');
  const netText = document.getElementById('net-text');
  const queueCountEl = document.getElementById('queue-count');
  const queueListEl = document.getElementById('queue-list');
  const syncBtn = document.getElementById('btn-sync');
  const toastEl = document.getElementById('toast');
  const tokenInput = document.getElementById('mobile-token');
  const saveTokenBtn = document.getElementById('btn-save-token');

  let toastTimer = 0;

  function showToast(msg) {
    toastEl.textContent = msg;
    toastEl.classList.add('show');
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => toastEl.classList.remove('show'), 2600);
  }

  function loadQueue() {
    try {
      const raw = window.localStorage.getItem(QUEUE_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  }

  function saveQueue(items) {
    window.localStorage.setItem(QUEUE_KEY, JSON.stringify(items));
    renderQueue(items);
  }

  function makeId(prefix) {
    if (window.crypto && typeof window.crypto.randomUUID === 'function') {
      return `${prefix}-${window.crypto.randomUUID()}`;
    }
    return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 100000)}`;
  }

  function enqueue(entity, payload, visibilityScope = 'private') {
    const items = loadQueue();
    items.push({
      op_id: makeId('mob'),
      entity,
      operation: 'upsert',
      visibility_scope: visibilityScope,
      source_node: 'mobile',
      payload,
      queued_at: new Date().toISOString(),
    });
    saveQueue(items);
    showToast('Guardado en cola local');
    if (navigator.onLine) {
      void flushQueue();
    }
  }

  function renderQueue(items) {
    queueCountEl.textContent = `${items.length} pendiente(s)`;
    queueListEl.innerHTML = '';
    for (const item of items.slice(-6).reverse()) {
      const li = document.createElement('li');
      li.className = 'queue-item';
      const label = document.createElement('span');
      label.textContent =
        item.entity === 'tasks_work'
          ? item.payload.title
          : item.entity === 'daily_checks'
            ? `Chequeo: ${item.payload.check_type}`
            : item.entity === 'finance_entries'
              ? `${item.payload.currency} ${(item.payload.amount_cents / 100).toFixed(2)} — ${item.payload.description}`
              : item.entity === 'somatic_logs'
                ? `Cuerpo: ${item.payload.mood} (fatiga ${item.payload.fatigue_level})`
                : `Nota: ${item.payload.key}`;
      const tag = document.createElement('code');
      tag.textContent = item.entity;
      li.append(label, tag);
      queueListEl.append(li);
    }
  }

  function updateNetworkUI() {
    const online = navigator.onLine;
    netChip.classList.toggle('offline', !online);
    netText.textContent = online ? 'En línea' : 'Sin red';
  }

  async function flushQueue() {
    const token = (window.localStorage.getItem(TOKEN_KEY) || '').trim();
    const items = loadQueue();
    if (items.length === 0) {
      showToast('Cola vacía');
      return;
    }
    if (!token) {
      showToast('Configura MOBILE_SYNC_TOKEN en Ajustes');
      return;
    }
    if (!navigator.onLine) {
      showToast('Sin conexión: queda en cola local');
      return;
    }

    syncBtn.disabled = true;
    const remaining = [];
    let sent = 0;

    for (const item of items) {
      try {
        const resp = await fetch(SYNC_ENDPOINT, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify(item),
        });
        if (resp.ok) {
          sent += 1;
        } else if (resp.status === 401) {
          remaining.push(item);
          showToast('Token inválido (401)');
          break;
        } else {
          remaining.push(item);
        }
      } catch {
        remaining.push(item);
      }
    }

    saveQueue(remaining);
    syncBtn.disabled = false;
    if (sent > 0) {
      showToast(`Sincronizado(s): ${sent}`);
    }
  }

  // Tabs
  const tabs = Array.from(document.querySelectorAll('.tab-btn'));
  const panels = Array.from(document.querySelectorAll('.panel'));
  for (const tab of tabs) {
    tab.addEventListener('click', () => {
      const targetId = tab.getAttribute('aria-controls');
      for (const t of tabs) {
        t.setAttribute('aria-selected', t === tab ? 'true' : 'false');
      }
      for (const p of panels) {
        p.hidden = p.id !== targetId;
      }
    });
  }

  // M1 Task form
  document.getElementById('form-task').addEventListener('submit', (e) => {
    e.preventDefault();
    const title = document.getElementById('task-title').value.trim();
    if (!title) return;
    enqueue(
      'tasks_work',
      {
        id: makeId('t'),
        title,
        category: document.getElementById('task-category').value,
        difficulty: document.getElementById('task-difficulty').value,
        status: 'pending',
        is_incident: document.getElementById('task-incident').checked,
        created_at: new Date().toISOString(),
      },
      'private'
    );
    e.target.reset();
  });

  // M3 Daily check form
  document.getElementById('form-check').addEventListener('submit', (e) => {
    e.preventDefault();
    const energyVal = document.getElementById('check-energy').value;
    enqueue(
      'daily_checks',
      {
        id: makeId('dc'),
        check_type: document.getElementById('check-type').value,
        energy_level: energyVal ? Number(energyVal) : null,
        unavailable_min: Number(document.getElementById('check-unavail').value || 0),
        idle_min: Number(document.getElementById('check-idle').value || 0),
        notes: document.getElementById('check-notes').value.trim(),
        created_at: new Date().toISOString(),
      },
      'private'
    );
    e.target.reset();
  });

  // M5 Finance form
  document.getElementById('form-finance').addEventListener('submit', (e) => {
    e.preventDefault();
    const amountRaw = Number(document.getElementById('fin-amount').value || 0);
    const desc = document.getElementById('fin-desc').value.trim();
    if (!desc || amountRaw <= 0) return;
    const accType = document.getElementById('fin-account').value;
    enqueue(
      'finance_entries',
      {
        id: makeId('f'),
        account_type: accType,
        account_name: accType.charAt(0).toUpperCase() + accType.slice(1),
        currency: document.getElementById('fin-currency').value,
        entry_type: document.getElementById('fin-type').value,
        amount_cents: Math.round(amountRaw * 100),
        tax_iva_cents: 0,
        status: 'disponible',
        description: desc,
        is_unnecessary: document.getElementById('fin-unnecessary').checked,
        occurred_at: new Date().toISOString(),
      },
      'private'
    );
    e.target.reset();
  });

  // M10 Somatic form
  document.getElementById('form-somatic').addEventListener('submit', (e) => {
    e.preventDefault();
    const mood = document.getElementById('som-mood').value.trim();
    if (!mood) return;
    enqueue(
      'somatic_logs',
      {
        id: makeId('s'),
        hydration_level: Number(document.getElementById('som-hydration').value || 5),
        hunger_level: Number(document.getElementById('som-hunger').value || 5),
        fatigue_level: Number(document.getElementById('som-fatigue').value || 5),
        pain_level: Number(document.getElementById('som-pain').value || 0),
        mood,
        partner_tension: 0,
        created_at: new Date().toISOString(),
      },
      'private'
    );
    e.target.reset();
  });

  // Context note form (M10 / context_kv)
  document.getElementById('form-note').addEventListener('submit', (e) => {
    e.preventDefault();
    const key = document.getElementById('note-key').value.trim() || 'quick_note';
    const text = document.getElementById('note-text').value.trim();
    if (!text) return;
    enqueue(
      'context_kv',
      {
        key,
        value: { text, captured_at: new Date().toISOString() },
      },
      'private'
    );
    e.target.reset();
  });

  saveTokenBtn.addEventListener('click', () => {
    const val = tokenInput.value.trim();
    if (!val) {
      window.localStorage.removeItem(TOKEN_KEY);
      showToast('Token eliminado');
      return;
    }
    window.localStorage.setItem(TOKEN_KEY, val);
    showToast('Token guardado solo en este dispositivo');
  });

  syncBtn.addEventListener('click', () => void flushQueue());
  window.addEventListener('online', () => {
    updateNetworkUI();
    void flushQueue();
  });
  window.addEventListener('offline', updateNetworkUI);

  if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('/pwa/sw.js').catch(() => {});
    });
  }

  tokenInput.value = window.localStorage.getItem(TOKEN_KEY) || '';
  updateNetworkUI();
  renderQueue(loadQueue());
})();
