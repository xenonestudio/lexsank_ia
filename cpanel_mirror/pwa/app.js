// LexSank - lexsank@lexsank.xyz - http://lexsank.xyz
// Creado: 2026-12-28 | Editado: 2026-12-28

(() => {
  'use strict';

  const QUEUE_KEY = 'lexai_offline_queue_v1';
  const TOKEN_KEY = 'lexai_mobile_sync_token_v1';
  const SETTINGS_KEY = 'lexai_settings_v1';
  const SYNC_ENDPOINT = '/api/v1/sync/queue';

  const netChip = document.getElementById('net-chip');
  const netText = document.getElementById('net-text');
  const queueCountEl = document.getElementById('queue-count');
  const queueListEl = document.getElementById('queue-list');
  const syncBtn = document.getElementById('btn-sync');
  const toastEl = document.getElementById('toast');
  const tokenInput = document.getElementById('mobile-token');
  const saveTokenBtn = document.getElementById('btn-save-token');
  const clearTokenBtn = document.getElementById('btn-clear-token');
  const clearQueueBtn = document.getElementById('btn-clear-queue');
  const settingsSyncBtn = document.getElementById('btn-settings-sync');
  const refAudioInput = document.getElementById('cfg-ref-audio');
  const refAudioInfo = document.getElementById('cfg-audio-info');
  const refAudioPreview = document.getElementById('cfg-audio-preview');
  const refAudioDownload = document.getElementById('cfg-audio-download');
  const voiceUploadBtn = document.getElementById('btn-voice-upload');
  const recStartBtn = document.getElementById('btn-rec-start');
  const recStopBtn = document.getElementById('btn-rec-stop');
  const recStatusEl = document.getElementById('cfg-rec-status');
  const VOICE_DB = 'lexai_voice_db_v1';
  const VOICE_STORE = 'clips';
  let recTimerId = 0;
  let recStartedAt = 0;
  let currentAudioUrl = '';
  let currentAudioBlob = null;

  function openVoiceDb() {
    return new Promise((resolve, reject) => {
      if (!window.indexedDB) return reject(new Error('IndexedDB no disponible'));
      const req = window.indexedDB.open(VOICE_DB, 1);
      req.onupgradeneeded = () => {
        if (!req.result.objectStoreNames.contains(VOICE_STORE)) {
          req.result.createObjectStore(VOICE_STORE);
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
  }

  async function saveVoiceClip(meta) {
    try {
      const db = await openVoiceDb();
      await new Promise((resolve, reject) => {
        const tx = db.transaction(VOICE_STORE, 'readwrite');
        tx.objectStore(VOICE_STORE).put(meta, 'ref_voice');
        tx.oncomplete = () => resolve();
        tx.onerror = () => reject(tx.error);
      });
    } catch {
      // Silencioso si el navegador bloquea IndexedDB
    }
  }

  async function loadVoiceClip() {
    try {
      const db = await openVoiceDb();
      return await new Promise((resolve) => {
        const tx = db.transaction(VOICE_STORE, 'readonly');
        const req = tx.objectStore(VOICE_STORE).get('ref_voice');
        req.onsuccess = () => resolve(req.result || null);
        req.onerror = () => resolve(null);
      });
    } catch {
      return null;
    }
  }

  function showAudioClip(blob, label) {
    if (currentAudioUrl) URL.revokeObjectURL(currentAudioUrl);
    currentAudioBlob = blob;
    currentAudioUrl = URL.createObjectURL(blob);
    refAudioPreview.src = currentAudioUrl;
    refAudioPreview.hidden = false;
    refAudioDownload.href = currentAudioUrl;
    refAudioDownload.hidden = false;
    voiceUploadBtn.hidden = false;
    refAudioInfo.textContent = label;
  }

  async function uploadVoiceToServer(blob) {
    const token = (window.localStorage.getItem(TOKEN_KEY) || '').trim();
    if (!token) {
      recStatusEl.textContent = 'Audio guardado en app. Pega MOBILE_SYNC_TOKEN y pulsa "Subir voz ahora".';
      return false;
    }
    if (!navigator.onLine) {
      recStatusEl.textContent = 'Sin conexión: audio guardado en app; pulsa "Subir voz ahora" al volver red.';
      return false;
    }
    const voiceId = (document.getElementById('cfg-voice-id').value || 'lexsank').trim() || 'lexsank';
    const refText = (document.getElementById('cfg-ref-text').value || '').trim();
    const form = new FormData();
    form.append('voice_id', voiceId);
    form.append('ref_text', refText);
    form.append('audio', blob, `${voiceId}.wav`);

    recStatusEl.textContent = 'Subiendo audio WAV a ia.lexsank.xyz…';
    try {
      const resp = await fetch('/api/v1/voice/upload', {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      });
      if (resp.ok) {
        recStatusEl.textContent = `Voz guardada automáticamente en el servidor (${voiceId}).`;
        showToast('Voz subida y lista para clonar');
        return true;
      }
      recStatusEl.textContent = `No se pudo subir (HTTP ${resp.status}). Verifica MOBILE_SYNC_TOKEN.`;
      return false;
    } catch {
      recStatusEl.textContent = 'Error de red al subir; quedó guardada en la app.';
      return false;
    }
  }

  const DEFAULT_SETTINGS = {
    voice_id: 'lexsank',
    tts_mode: 'colab',
    tts_lang: 'es',
    colab_url: '',
    ref_text: '',
    local_url: 'https://localpc.lexsank.xyz',
    default_currency: 'USD',
    default_scope: 'private',
  };

  function loadSettings() {
    try {
      const raw = window.localStorage.getItem(SETTINGS_KEY);
      return raw ? { ...DEFAULT_SETTINGS, ...JSON.parse(raw) } : { ...DEFAULT_SETTINGS };
    } catch {
      return { ...DEFAULT_SETTINGS };
    }
  }

  function applySettingsToForm(cfg) {
    document.getElementById('cfg-voice-id').value = cfg.voice_id;
    document.getElementById('cfg-tts-mode').value = cfg.tts_mode;
    document.getElementById('cfg-tts-lang').value = cfg.tts_lang;
    document.getElementById('cfg-colab-url').value = cfg.colab_url;
    document.getElementById('cfg-ref-text').value = cfg.ref_text;
    document.getElementById('cfg-local-url').value = cfg.local_url;
    document.getElementById('cfg-currency').value = cfg.default_currency;
    document.getElementById('cfg-scope').value = cfg.default_scope;
    const finCurrency = document.getElementById('fin-currency');
    if (finCurrency) finCurrency.value = cfg.default_currency;
  }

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

  clearTokenBtn.addEventListener('click', () => {
    window.localStorage.removeItem(TOKEN_KEY);
    tokenInput.value = '';
    showToast('Token borrado');
  });

  recStartBtn.addEventListener('click', async () => {
    try {
      await window.LexaiWavRecorder.start();
      recStartBtn.disabled = true;
      recStopBtn.disabled = false;
      recStartedAt = Date.now();
      recStatusEl.textContent = 'Grabando… 00:00 (ideal: 10–30 s)';
      recTimerId = window.setInterval(() => {
        const sec = Math.floor((Date.now() - recStartedAt) / 1000);
        const mm = String(Math.floor(sec / 60)).padStart(2, '0');
        const ss = String(sec % 60).padStart(2, '0');
        recStatusEl.textContent = `Grabando… ${mm}:${ss} (ideal: 10–30 s)`;
      }, 500);
    } catch (err) {
      recStatusEl.textContent = err && err.message ? err.message : 'No se pudo iniciar el micrófono.';
      showToast('Permite el acceso al micrófono');
    }
  });

  recStopBtn.addEventListener('click', async () => {
    window.clearInterval(recTimerId);
    recStopBtn.disabled = true;
    const res = await window.LexaiWavRecorder.stop();
    recStartBtn.disabled = false;
    if (!res || !res.blob) return;
    const kb = (res.blob.size / 1024).toFixed(1);
    const label = `WAV PCM16 · ${res.durationSec}s · ${res.sampleRate} Hz mono · ${kb} KB (guardado en app)`;
    showAudioClip(res.blob, label);
    await saveVoiceClip({ blob: res.blob, label, saved_at: new Date().toISOString() });
    await uploadVoiceToServer(res.blob);
  });

  voiceUploadBtn.addEventListener('click', async () => {
    if (currentAudioBlob) {
      await uploadVoiceToServer(currentAudioBlob);
    }
  });

  refAudioInput.addEventListener('change', async () => {
    const file = refAudioInput.files && refAudioInput.files[0];
    if (!file) {
      refAudioInfo.textContent = 'Sin audio guardado.';
      refAudioPreview.hidden = true;
      refAudioDownload.hidden = true;
      voiceUploadBtn.hidden = true;
      return;
    }
    const kb = (file.size / 1024).toFixed(1);
    const label = `${file.name} (${kb} KB) — guardado en app`;
    showAudioClip(file, label);
    await saveVoiceClip({ blob: file, label, saved_at: new Date().toISOString() });
    await uploadVoiceToServer(file);
  });

  document.getElementById('form-settings').addEventListener('submit', (e) => {
    e.preventDefault();
    const cfg = {
      voice_id: document.getElementById('cfg-voice-id').value.trim() || 'lexsank',
      tts_mode: document.getElementById('cfg-tts-mode').value,
      tts_lang: document.getElementById('cfg-tts-lang').value,
      colab_url: document.getElementById('cfg-colab-url').value.trim(),
      ref_text: document.getElementById('cfg-ref-text').value.trim(),
      local_url: document.getElementById('cfg-local-url').value.trim() || 'https://localpc.lexsank.xyz',
      default_currency: document.getElementById('cfg-currency').value,
      default_scope: document.getElementById('cfg-scope').value,
    };
    window.localStorage.setItem(SETTINGS_KEY, JSON.stringify(cfg));
    applySettingsToForm(cfg);
    enqueue(
      'context_kv',
      {
        key: 'voice_and_app_settings',
        value: { ...cfg, updated_at: new Date().toISOString() },
      },
      'private'
    );
    showToast('Ajustes y voz guardados');
  });

  settingsSyncBtn.addEventListener('click', () => void flushQueue());
  let confirmClearArmed = false;
  clearQueueBtn.addEventListener('click', () => {
    if (!confirmClearArmed) {
      confirmClearArmed = true;
      clearQueueBtn.textContent = 'Confirmar vaciado';
      window.setTimeout(() => {
        confirmClearArmed = false;
        clearQueueBtn.textContent = 'Vaciar cola';
      }, 3500);
      return;
    }
    confirmClearArmed = false;
    clearQueueBtn.textContent = 'Vaciar cola';
    saveQueue([]);
    showToast('Cola local vaciada');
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
  applySettingsToForm(loadSettings());
  void loadVoiceClip().then((saved) => {
    if (saved && saved.blob) {
      showAudioClip(saved.blob, saved.label || 'Audio WAV guardado en app');
    }
  });
  updateNetworkUI();
  renderQueue(loadQueue());
})();
