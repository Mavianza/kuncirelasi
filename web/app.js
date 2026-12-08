'use strict';

const node = id => document.getElementById(id);
const fields = {
  name: node('name'),
  attributes: node('attributes'),
  dependencies: node('dependencies'),
  seed: node('seed'),
};
const action = {
  demo: node('demo'),
  analyze: node('analyze'),
  save: node('save'),
  export: node('export'),
  trace: node('trace-button'),
  archive: node('archive-open'),
};
const archive = node('archive');
const archiveItems = node('archive-items');
const editorStatus = node('editor-status');
const archiveStatus = node('archive-status');
const traceStatus = node('trace-status');
const state = {
  result: null,
  trace: null,
  schemaVersion: 0,
  traceVersion: 0,
  dirty: false,
  editorBusy: false,
  traceBusy: false,
  archiveBusy: false,
};
const example = {
  name: 'Penempatan tutor',
  attributes: 'SISWA, MODUL, TUTOR',
  dependencies: 'SISWA, MODUL → TUTOR\nTUTOR → MODUL',
};
const formatDate = new Intl.DateTimeFormat('id-ID', { dateStyle: 'medium', timeStyle: 'short' });

function element(tag, label = '', className = '') {
  const el = document.createElement(tag);
  el.textContent = label;
  if (className) el.className = className;
  return el;
}

function setLabel(names) {
  return names.length ? '{' + names.join(', ') + '}' : '∅';
}

function announce(region, message, kind = 'neutral') {
  region.textContent = message;
  region.dataset.kind = kind;
  region.hidden = !message;
}

function showError(region, error) {
  const field = fields[error.field];
  announce(region, error.message, 'error');
  if (field) {
    field.setAttribute('aria-invalid', 'true');
    field.focus();
  }
}

function updateControls() {
  action.demo.disabled = state.editorBusy || state.archiveBusy;
  action.analyze.disabled = state.editorBusy;
  action.save.disabled = state.editorBusy || !state.result;
  action.export.disabled = !state.result;
  action.trace.disabled = state.traceBusy || !state.result;
  action.archive.disabled = state.archiveBusy || state.editorBusy;
}

function editorData() {
  return {
    name: fields.name.value,
    attributes: fields.attributes.value,
    dependencies: fields.dependencies.value,
  };
}

class ApiError extends Error {
  constructor(message, field) {
    super(message);
    this.field = field;
  }
}

async function request(path, method = 'GET', body) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 12000);
  try {
    const options = { method, signal: controller.signal };
    if (body !== undefined) {
      options.headers = { 'Content-Type': 'application/json' };
      options.body = JSON.stringify(body);
    }
    const response = await fetch(path, options);
    const data = await response.json();
    if (!response.ok) throw new ApiError(data.error, data.field);
    return data;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    throw new ApiError('Server lokal tidak merespons. Periksa jendela KunciRelasi, lalu coba lagi.');
  } finally {
    clearTimeout(timer);
  }
}

function clearTrace() {
  state.traceVersion++;
  state.trace = null;
  node('trace-output').hidden = true;
  fields.seed.removeAttribute('aria-invalid');
  announce(traceStatus, '');
}

function clearResult() {
  state.schemaVersion++;
  state.result = null;
  node('empty').hidden = false;
  node('result-body').hidden = true;
  fields.seed.value = '';
  clearTrace();
  updateControls();
}

function setEditor(data, dirty) {
  for (const key of ['name', 'attributes', 'dependencies']) {
    fields[key].value = data[key];
    fields[key].removeAttribute('aria-invalid');
  }
  state.dirty = dirty;
  clearResult();
}

function verdict(nodeId, passed) {
  const el = node(nodeId);
  el.textContent = passed ? 'Memenuhi' : 'Tidak memenuhi';
  el.dataset.passed = String(passed);
}

function effect(witness) {
  return witness.violates_3nf ? 'Melanggar · sisi kanan nonprima' : 'Lolos · sisi kanan prima';
}

function renderResult(data) {
  node('key-count').textContent = data.keys.length;
  verdict('nf3', data.is_3nf);
  verdict('bcnf', data.is_bcnf);
  node('prime').textContent = setLabel(data.prime);
  const keys = data.keys.map(item => {
    const label = setLabel(item);
    const button = element('button', label, 'key code');
    button.type = 'button';
    button.setAttribute('aria-label', 'Pakai kunci ' + label);
    button.addEventListener('click', () => {
      fields.seed.value = item.length ? item.join(', ') : '∅';
      clearTrace();
      fields.seed.focus();
    });
    return button;
  });
  node('keys').replaceChildren(...keys);
  let witnessNote = 'Tidak ada dependensi nontrivial yang diberikan.';
  if (data.witnesses.length) {
    witnessNote = 'Penutupan sisi kiri di bawah belum mencakup semua atribut.';
  } else if (data.schema.dependencies) {
    witnessNote = 'Semua dependensi nontrivial yang diberikan memiliki superkey di sisi kiri.';
  }
  node('witness-note').textContent = witnessNote;
  const rows = data.witnesses.map(item => {
    const rule = element('td', setLabel(item.left) + ' → ' + item.right, 'code');
    const covered = element('td', setLabel(item.closure), 'code');
    covered.append(element('div', 'Kurang ' + item.missing.join(', '), 'help'));
    const nf3 = element('td', effect(item));
    nf3.dataset.violates = String(item.violates_3nf);
    const row = element('tr');
    row.append(rule, covered, nf3);
    return row;
  });
  node('witnesses').replaceChildren(...rows);
  node('table-wrap').hidden = !rows.length;
  node('empty').hidden = true;
  node('result-body').hidden = false;
}

async function analyze() {
  if (state.editorBusy) return false;
  const version = state.schemaVersion;
  state.editorBusy = true;
  fields.attributes.removeAttribute('aria-invalid');
  fields.dependencies.removeAttribute('aria-invalid');
  announce(editorStatus, 'Menghitung kunci kandidat…');
  updateControls();
  try {
    const data = await request('/api/analisis', 'POST', editorData());
    if (version !== state.schemaVersion) return false;
    state.result = data;
    renderResult(data);
    announce(editorStatus, 'Analisis selesai.', 'success');
    return true;
  } catch (error) {
    if (version === state.schemaVersion) showError(editorStatus, error);
    return false;
  } finally {
    state.editorBusy = false;
    updateControls();
  }
}

async function checkClosure() {
  if (!state.result || state.traceBusy) return;
  clearTrace();
  const version = state.traceVersion;
  state.traceBusy = true;
  announce(traceStatus, 'Menghitung penutupan…');
  updateControls();
  try {
    const trace = await request('/api/penutupan', 'POST', {
      ...state.result.schema,
      seed: fields.seed.value,
    });
    if (version !== state.traceVersion) return;
    state.trace = trace;
    node('trace-summary').textContent =
      setLabel(trace.seed) + '⁺ = ' + setLabel(trace.attributes) +
      (trace.superkey ? ' · superkey.' : ' · bukan superkey.');
    const steps = trace.steps.map(step => element(
      'li', step.rule + ' menambah ' + step.added + '. Hasil ' + setLabel(step.attributes) + '.',
    ));
    if (!steps.length) steps.push(element('li', 'Tidak ada atribut tambahan yang dapat diturunkan.'));
    node('trace-steps').replaceChildren(...steps);
    node('trace-output').hidden = false;
    announce(traceStatus, '');
  } catch (error) {
    if (version === state.traceVersion) showError(traceStatus, error);
  } finally {
    state.traceBusy = false;
    updateControls();
  }
}

async function save() {
  if (!state.result || state.editorBusy) return;
  const snapshot = editorData();
  state.editorBusy = true;
  fields.name.removeAttribute('aria-invalid');
  announce(editorStatus, 'Menyimpan salinan…');
  updateControls();
  try {
    const saved = await request('/api/arsip', 'POST', snapshot);
    const current = editorData();
    if (Object.keys(snapshot).every(key => snapshot[key] === current[key])) {
      fields.name.value = saved.name;
      state.dirty = false;
    }
    announce(editorStatus, 'Salinan “' + saved.name + '” tersimpan di arsip.', 'success');
  } catch (error) {
    showError(editorStatus, error);
  } finally {
    state.editorBusy = false;
    updateControls();
  }
}

function canReplaceDraft() {
  const draftHasText = Object.values(editorData()).some(value => value.trim());
  return !state.dirty || !draftHasText || window.confirm('Ganti isi editor yang belum disimpan?');
}

function renderArchive(items) {
  const rows = items.map(item => {
    const meta = element('div', '', 'archive-meta');
    const time = element('time', formatDate.format(new Date(item.created_at)));
    time.dateTime = item.created_at;
    meta.append(element('strong', item.name), time);
    const open = element('button', 'Buka', 'outline');
    const remove = element('button', 'Hapus', 'outline delete');
    open.setAttribute('aria-label', 'Buka ' + item.name);
    remove.setAttribute('aria-label', 'Hapus ' + item.name);
    const row = element('li');
    row.append(meta, open, remove);
    open.addEventListener('click', () => openSnapshot(item.id));
    remove.addEventListener('click', () => removeSnapshot(item, row));
    return row;
  });
  archiveItems.replaceChildren(...rows);
}

async function archiveOperation(working, work) {
  if (state.archiveBusy) return;
  state.archiveBusy = true;
  updateControls();
  archiveItems.querySelectorAll('button').forEach(button => { button.disabled = true; });
  announce(archiveStatus, working);
  try {
    await work();
  } catch (error) {
    announce(archiveStatus, error.message, 'error');
  } finally {
    state.archiveBusy = false;
    updateControls();
    archiveItems.querySelectorAll('button').forEach(button => { button.disabled = false; });
  }
}

function openSnapshot(id) {
  if (!canReplaceDraft()) return;
  return archiveOperation('Membuka salinan…', async () => {
    const item = await request('/api/arsip/' + id);
    if (!archive.open) return;
    archive.close();
    setEditor(item, false);
    await analyze();
    action.analyze.focus();
  });
}

function removeSnapshot(item, row) {
  if (!window.confirm('Hapus salinan “' + item.name + '” dari arsip?')) return;
  return archiveOperation('Menghapus salinan…', async () => {
    await request('/api/arsip/' + item.id, 'DELETE');
    row.remove();
    const message = archiveItems.childElementCount ? 'Salinan dihapus.' : 'Salinan dihapus. Arsip sekarang kosong.';
    announce(archiveStatus, message, 'success');
    if (archive.open) archive.querySelector('button').focus();
  });
}

function downloadReport() {
  const data = state.result;
  if (!data) return;
  const verb = passed => passed ? 'Memenuhi' : 'Tidak memenuhi';
  const tick = String.fromCharCode(96);
  const code = value => tick + value + tick;
  const title = fields.name.value.trim().replace(/[\\\x60*_{}\[\]<>&#+.!|()~]/g, '\\$&');
  const lines = [
    '# Analisis KunciRelasi', '',
    '**Skema** ' + (title || 'Tanpa nama'),
    '**Atribut** ' + code(data.schema.attributes), '',
    '## Dependensi nontrivial', '',
    ...(data.schema.dependencies ? data.schema.dependencies.split('\n').map(rule => '- ' + code(rule)) : ['Tidak ada.']), '',
    '## Kunci kandidat', '',
    ...data.keys.map(key => '- ' + code(setLabel(key))), '',
    '**Atribut prima** ' + code(setLabel(data.prime)), '',
    '## Bentuk normal', '',
    '- 3NF — ' + verb(data.is_3nf),
    '- BCNF — ' + verb(data.is_bcnf), '',
  ];
  if (data.witnesses.length) {
    lines.push('### Saksi pelanggaran BCNF', '');
    for (const item of data.witnesses) {
      lines.push('- ' + code(setLabel(item.left) + ' → ' + item.right) +
        '. Penutupan ' + code(setLabel(item.closure)) + '. Kurang ' +
        code(item.missing.join(', ')) + '. 3NF — ' + effect(item) + '.');
    }
    lines.push('');
  }
  if (state.trace) {
    lines.push('## Penutupan atribut', '', code(setLabel(state.trace.seed) + '⁺ = ' + setLabel(state.trace.attributes)), '');
    for (const step of state.trace.steps) {
      lines.push('- ' + code(step.rule) + ' menambah ' + code(step.added) + ' dan menghasilkan ' + code(setLabel(step.attributes)) + '.');
    }
    lines.push('');
  }
  const url = URL.createObjectURL(new Blob([lines.join('\n')], { type: 'text/markdown; charset=utf-8' }));
  const link = element('a');
  link.href = url;
  link.download = 'analisis-relasi.md';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

for (const key of ['name', 'attributes', 'dependencies']) {
  fields[key].addEventListener('input', () => {
    state.dirty = true;
    const wasInvalid = fields[key].hasAttribute('aria-invalid');
    fields[key].removeAttribute('aria-invalid');
    if (key !== 'name') {
      clearResult();
      announce(editorStatus, 'Jalankan analisis untuk skema saat ini.');
    } else if (wasInvalid) {
      announce(editorStatus, state.result ? 'Skema siap disimpan.' : 'Jalankan analisis sebelum menyimpan.');
    }
  });
}
fields.seed.addEventListener('input', clearTrace);
node('schema-form').addEventListener('submit', event => { event.preventDefault(); analyze(); });
node('closure-form').addEventListener('submit', event => { event.preventDefault(); checkClosure(); });
action.save.addEventListener('click', save);
action.export.addEventListener('click', downloadReport);
action.demo.addEventListener('click', async () => {
  if (!canReplaceDraft()) return;
  setEditor(example, true);
  if (await analyze()) {
    fields.seed.value = 'TUTOR';
    await checkClosure();
  }
});
action.archive.addEventListener('click', () => {
  archive.showModal();
  archiveOperation('Memuat arsip…', async () => {
    const data = await request('/api/arsip');
    renderArchive(data.items);
    announce(archiveStatus, data.items.length ? data.items.length + ' skema tersimpan.' : 'Arsip masih kosong.');
  });
});
updateControls();
