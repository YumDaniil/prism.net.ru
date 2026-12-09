/* Prism Preflight — web 0.5
   Проверка сайта идёт на сервере Prism: https://api.prism.net.ru/check
   При недоступности сервера показывается демо-отчёт. */

const LOCAL_CHECKER = 'http://127.0.0.1:8093';
const REMOTE_CHECKER = 'https://api.prism.net.ru';
const API_BASE = location.protocol === 'file:'
  ? LOCAL_CHECKER
  : (location.protocol === 'http:' || location.protocol === 'https:')
    ? REMOTE_CHECKER
    : LOCAL_CHECKER;
const STORAGE_PREFIX = 'prism-preflight:last:';

const demoReport = {
  url: 'https://example.com',
  agency: 'Example',
  score: 72,
  pages: 12,
  duration: '4,6 с',
  generatedAt: new Date().toISOString(),
  demo: true,
  findings: [
    {
      severity: 'critical',
      category: 'Ссылки',
      title: '4 битые ссылки',
      detail: '404 на /portfolio/atlas, /blog/2024 и ещё двух страницах. Клиент увидит ошибку раньше, чем сайт.',
      page: '/portfolio, /blog',
      fix: 'Обновить адреса или убрать ссылки до сдачи.'
    },
    {
      severity: 'warning',
      category: 'Безопасность',
      title: 'SSL-сертификат истекает',
      detail: 'До окончания сертификата осталось 23 дня. Лучше продлить до сдачи.',
      page: 'example.com',
      fix: 'Запланировать продление сертификата.'
    },
    {
      severity: 'warning',
      category: 'Безопасность',
      title: 'Нет security-заголовков',
      detail: 'Не найдены: HSTS, CSP, X-Content-Type-Options, Referrer-Policy, X-Frame-Options.',
      page: 'example.com',
      fix: 'Добавить заголовки безопасности на сервере.'
    },
    {
      severity: 'warning',
      category: 'Доступность',
      title: 'Изображения без alt',
      detail: 'У 6 изображений нет описания. Это мешает скринридерам.',
      page: 'Главная, /about',
      fix: 'Добавить описание или alt="" для декоративных картинок.'
    },
    {
      severity: 'warning',
      category: 'Мобильная версия',
      title: 'Нет meta viewport',
      detail: 'Без viewport мобильный браузер покажет страницу как широкую desktop-версию.',
      page: '/services',
      fix: 'Добавить meta viewport с width=device-width.'
    },
    {
      severity: 'warning',
      category: 'Скорость',
      title: 'Тяжёлая страница',
      detail: 'Вес HTML и изображений — около 2840 КБ. На мобильном интернете это заметно.',
      page: 'Главная',
      fix: 'Сжать изображения и уменьшить размер страницы.'
    }
  ],
  meta: {
    pages_checked: 12,
    links_checked: 33,
    broken_links: ['/portfolio/atlas (404)', '/blog/2024 (404)', '/old-page (410)', '/team (500)'],
    ssl_days: 23,
    ssl_not_after: '',
    security_headers_missing: ['HSTS', 'CSP', 'X-Content-Type-Options', 'Referrer-Policy', 'X-Frame-Options'],
    mobile_screenshot: null,
    mobile_screenshot_error: 'демо-режим',
    page_weight_kb: 2840,
    sitemap_pages: 0
  }
};

const state = {
  report: structuredClone(demoReport),
  filter: 'all',
  accent: '#e8c486',
  previous: null
};

const $ = (selector) => document.querySelector(selector);

const els = {
  form: $('#checkForm'),
  url: $('#urlInput'),
  agency: $('#agencyInput'),
  checkBtn: $('#checkBtn'),
  demoBtn: $('#demoBtn'),
  recheckBtn: $('#recheckBtn'),
  jsonBtn: $('#jsonBtn'),
  csvBtn: $('#csvBtn'),
  status: $('#formStatus'),
  report: $('#report'),
  reportMeta: $('#reportMeta'),
  findingList: $('#findingList'),
  empty: $('#emptyState'),
  filters: $('#filters'),
  clientViewBtn: $('#clientViewBtn'),
  printBtn: $('#printBtn'),
  toast: $('#toast'),
  sslValue: $('#sslValue'),
  sslNote: $('#sslNote'),
  mobileValue: $('#mobileValue'),
  mobileNote: $('#mobileNote'),
  brokenValue: $('#brokenValue'),
  weightValue: $('#weightValue'),
  mobilePreview: $('#mobilePreview'),
  mobileShot: $('#mobileShot'),
  mobileCaption: $('#mobileCaption'),
  diffBanner: $('#diffBanner')
};

function escapeHTML(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');
}

function normalizeUrl(raw) {
  const value = String(raw || '').trim();
  if (!value) return null;
  const candidate = /^[a-z][a-z0-9+.-]*:\/\//i.test(value) ? value : `https://${value}`;
  try {
    const url = new URL(candidate);
    if (!['http:', 'https:'].includes(url.protocol)) return null;
    return url;
  } catch {
    return null;
  }
}

function displayDomain(raw) {
  const url = normalizeUrl(raw);
  return url ? url.hostname.replace(/^www\./, '') : 'example.ru';
}

function initials(name) {
  const parts = String(name || 'Prism').trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return 'P';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[1][0]).toUpperCase();
}

function dateLabel(iso) {
  const date = iso ? new Date(iso) : new Date();
  if (Number.isNaN(date.getTime())) return 'сегодня';
  return new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'long', year: 'numeric' }).format(date);
}

function plural(n, one, few, many) {
  const value = Math.abs(Number(n)) || 0;
  const mod10 = value % 10;
  const mod100 = value % 100;
  if (mod10 === 1 && mod100 !== 11) return one;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return few;
  return many;
}

function setStatus(text, isError = false) {
  els.status.textContent = text;
  els.status.classList.toggle('is-error', isError);
}

function showToast(text) {
  els.toast.textContent = text;
  els.toast.classList.add('is-visible');
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => els.toast.classList.remove('is-visible'), 3200);
}

function setLoading(loading) {
  els.checkBtn.disabled = loading;
  els.recheckBtn.disabled = loading;
  els.checkBtn.classList.toggle('is-loading', loading);
  els.checkBtn.querySelector('.btn__label').textContent = loading ? 'Проверяем…' : 'Проверить сайт';
}

function reportCounts(report) {
  const findings = Array.isArray(report.findings) ? report.findings : [];
  return {
    all: findings.length,
    critical: findings.filter((f) => f.severity === 'critical').length,
    warning: findings.filter((f) => f.severity === 'warning').length
  };
}

function findingIcon(severity) {
  if (severity === 'critical') return '!';
  if (severity === 'ok') return '✓';
  return '—';
}

function findingLabel(severity) {
  if (severity === 'critical') return 'Критично';
  if (severity === 'ok') return 'В порядке';
  return 'Желательно';
}

function renderFindings() {
  const findings = Array.isArray(state.report.findings) ? state.report.findings : [];
  const filtered = state.filter === 'all'
    ? findings
    : findings.filter((f) => f.severity === state.filter);

  els.findingList.innerHTML = filtered.map((finding, index) => `
    <article class="finding finding--${escapeHTML(finding.severity || 'warning')}"
             style="animation-delay:${Math.min(index * 35, 210)}ms">
      <div class="finding__icon" aria-hidden="true">${findingIcon(finding.severity)}</div>
      <div class="finding__body">
        <div class="finding__top">
          <h4 class="finding__title">${escapeHTML(finding.title)}</h4>
          <span class="finding__cat">${escapeHTML(finding.category || findingLabel(finding.severity))}</span>
        </div>
        <p class="finding__detail">${escapeHTML(finding.detail)}</p>
        ${finding.fix ? `<p class="finding__fix"><strong>Что сделать:</strong> ${escapeHTML(finding.fix)}</p>` : ''}
      </div>
      <div class="finding__page">${escapeHTML(finding.page || 'публичная страница')}</div>
    </article>
  `).join('');

  els.empty.hidden = filtered.length > 0;
}

function setHealthClass(element, kind) {
  const item = element.closest('.health__item');
  if (!item) return;
  item.classList.remove('health__item--ok', 'health__item--warn', 'health__item--bad');
  if (kind) item.classList.add(`health__item--${kind}`);
}

function renderHealth(report) {
  const meta = report.meta || {};
  const hasSsl = meta.ssl_days !== null && meta.ssl_days !== undefined;
  const sslDays = hasSsl ? Number(meta.ssl_days) : NaN;

  if (Number.isFinite(sslDays)) {
    els.sslValue.textContent = `${sslDays} дн.`;
    els.sslNote.textContent = sslDays < 0 ? 'сертификат истёк' : 'до окончания';
    setHealthClass(els.sslValue, sslDays <= 14 ? 'bad' : sslDays <= 30 ? 'warn' : 'ok');
  } else {
    els.sslValue.textContent = '—';
    els.sslNote.textContent = 'нет данных';
    setHealthClass(els.sslValue, null);
  }

  const hasViewportIssue = (report.findings || []).some(
    (item) => item.category === 'Мобильная версия' && /viewport/i.test(item.title)
  );
  const hasScreenshot = Boolean(meta.mobile_screenshot);
  els.mobileValue.textContent = hasScreenshot ? 'Есть' : hasViewportIssue ? 'Нет' : '—';
  els.mobileNote.textContent = hasScreenshot ? 'снимок 390 × 844' : hasViewportIssue ? 'нет viewport' : 'снимок недоступен';
  setHealthClass(els.mobileValue, hasScreenshot ? 'ok' : hasViewportIssue ? 'bad' : 'warn');

  const broken = Array.isArray(meta.broken_links) ? meta.broken_links.length : 0;
  els.brokenValue.textContent = String(broken);
  setHealthClass(els.brokenValue, broken > 0 ? 'bad' : 'ok');

  const weight = Number(meta.page_weight_kb);
  if (Number.isFinite(weight) && weight > 0) {
    els.weightValue.textContent = `${weight} КБ`;
    setHealthClass(els.weightValue, weight > 2500 ? 'warn' : 'ok');
  } else {
    els.weightValue.textContent = '—';
    setHealthClass(els.weightValue, null);
  }

  if (meta.mobile_screenshot) {
    const source = meta.mobile_screenshot.startsWith('http')
      ? meta.mobile_screenshot
      : `${API_BASE}${meta.mobile_screenshot}`;
    els.mobileShot.src = source;
    els.mobilePreview.hidden = false;
    els.mobileCaption.textContent = 'Снимок сделан автоматически в мобильном размере 390 × 844.';
  } else {
    els.mobilePreview.hidden = true;
    els.mobileShot.removeAttribute('src');
    els.mobileCaption.textContent = meta.mobile_screenshot_error
      ? `Снимок недоступен: ${meta.mobile_screenshot_error}`
      : 'Снимок недоступен.';
  }
}

function renderDiff(report) {
  const previous = state.previous;
  if (!previous || previous.demo || report.demo) {
    els.diffBanner.hidden = true;
    return;
  }

  const was = Number(previous.score) || 0;
  const now = Number(report.score) || 0;
  const delta = now - was;
  const previousTitles = new Set((previous.findings || []).map((item) => item.title));
  const currentTitles = new Set((report.findings || []).map((item) => item.title));
  const resolved = [...previousTitles].filter((title) => !currentTitles.has(title));
  const added = [...currentTitles].filter((title) => !previousTitles.has(title));
  const sign = delta > 0 ? '+' : '';
  const parts = [`Оценка: <strong>${was} → ${now} (${sign}${delta})</strong>`];

  if (resolved.length) parts.push(`исправлено: ${resolved.slice(0, 2).map(escapeHTML).join(', ')}`);
  if (added.length) parts.push(`новое: ${added.slice(0, 2).map(escapeHTML).join(', ')}`);
  if (!resolved.length && !added.length) parts.push('состав замечаний не изменился');

  els.diffBanner.innerHTML = parts.join(' · ');
  els.diffBanner.hidden = false;
}

function renderReport(report) {
  state.report = report;
  const counts = reportCounts(report);
  const domain = displayDomain(report.url);
  const agency = report.agency || 'Ваша студия';
  const score = Math.max(0, Math.min(100, Number(report.score) || 0));
  const pages = Number(report.pages) || 0;
  const meta = report.meta || {};

  $('#agencyName').textContent = agency;
  $('#agencyMark').textContent = initials(agency);
  $('#reportDomain').textContent = domain;
  $('#coverDate').textContent = dateLabel(report.generatedAt);
  $('#coverPages').textContent = `${pages} ${plural(pages, 'страница', 'страницы', 'страниц')}`;
  $('#coverVerdict').textContent = counts.critical
    ? `Критичных замечаний: ${counts.critical}`
    : 'Критичных замечаний нет — можно сдавать';
  $('#scoreValue').textContent = String(score);
  $('#scoreRing').style.setProperty('--score', String(score));
  $('#criticalCount').textContent = String(counts.critical);
  $('#warningCount').textContent = String(counts.warning);
  $('#checkedCount').textContent = String(pages);
  $('#timeCount').textContent = report.duration || '—';
  $('#allCount').textContent = String(counts.all);
  $('#criticalFilterCount').textContent = String(counts.critical);
  $('#warningFilterCount').textContent = String(counts.warning);
  $('#reportMeta').textContent = `${report.demo ? 'демо' : 'проверка'} · ${pages} ${plural(pages, 'страница', 'страницы', 'страниц')} · ${meta.links_checked || 0} ссылок`;
  $('#footerAgency').textContent = agency;
  $('#nextStepText').textContent = counts.critical
    ? 'Сначала закройте критичные пункты: они влияют на доверие клиента и работу сайта. Остальное можно исправить в течение недели, не задерживая сдачу.'
    : 'Критичных замечаний нет. Можно передавать клиенту и закрыть желательные пункты в течение недели.';

  renderHealth(report);
  renderDiff(report);
  renderFindings();
}

function setAccent(color) {
  state.accent = color;
  const root = document.documentElement;
  root.style.setProperty('--accent', color);
  root.style.setProperty('--accent-soft', hexToRgba(color, 0.14));
  root.style.setProperty('--accent-line', hexToRgba(color, 0.42));

  document.querySelectorAll('.swatch').forEach((swatch) => {
    const active = swatch.dataset.accent === color;
    swatch.classList.toggle('is-active', active);
    swatch.setAttribute('aria-pressed', String(active));
  });
}

function hexToRgba(hex, alpha) {
  const value = String(hex).replace('#', '');
  if (value.length !== 6) return `rgba(232, 196, 134, ${alpha})`;
  const r = parseInt(value.slice(0, 2), 16);
  const g = parseInt(value.slice(2, 4), 16);
  const b = parseInt(value.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function demoFor(url, agency) {
  const report = structuredClone(demoReport);
  report.url = url;
  report.agency = agency || 'Ваша студия';
  report.generatedAt = new Date().toISOString();
  return report;
}

function fallbackReport(url, agency, reason) {
  const report = demoFor(url, agency);
  report.demo = true;
  state.previous = null;
  renderReport(report);
  setStatus(reason || 'Локальный чекер не запущен — показан демо-отчёт.');
  showToast('Демо-режим: сервер проверки не ответил.');
}

function storageKey(url) {
  return `${STORAGE_PREFIX}${url}`;
}

function loadPrevious(url) {
  try {
    const raw = localStorage.getItem(storageKey(url));
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function saveReport(report) {
  if (!report || report.demo) return;
  try {
    localStorage.setItem(storageKey(report.url), JSON.stringify(report));
  } catch {
    // localStorage может быть переполнен или отключён
  }
}

async function runCheck(event) {
  event?.preventDefault();
  const url = normalizeUrl(els.url.value);
  const agency = els.agency.value.trim() || 'Ваша студия';

  if (!url) {
    setStatus('Введите адрес вида https://example.ru', true);
    els.url.focus();
    return;
  }

  els.url.value = url.toString();
  setLoading(true);
  setStatus('Проверяем сайт: страницы, ссылки, SSL и заголовки…');

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 45000);

  try {
    const response = await fetch(`${API_BASE}/check?url=${encodeURIComponent(url.toString())}`, {
      signal: controller.signal,
      headers: { Accept: 'application/json' }
    });

    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw new Error(payload.error || `HTTP ${response.status}`);
    }
    const data = await response.json();
    if (!data || !Array.isArray(data.findings)) throw new Error('Некорректный ответ чекера');

    data.agency = agency;
    data.demo = false;
    state.previous = loadPrevious(data.url);
    renderReport(data);
    saveReport(data);
    setStatus(`Проверено: ${data.pages || 1} ${plural(data.pages || 1, 'страница', 'страницы', 'страниц')}. Замечаний: ${data.findings.length}.`);
    showToast('Отчёт готов. Можно передавать клиенту.');
  } catch (error) {
    const reason = error.name === 'AbortError'
      ? 'Проверка заняла слишком много времени — показан демо-отчёт.'
      : `Сервер проверки не отвечает — показан демо-отчёт. ${error.message || ''}`.trim();
    fallbackReport(url.toString(), agency, reason);
  } finally {
    clearTimeout(timer);
    setLoading(false);
  }
}

function resetDemo() {
  const url = normalizeUrl(els.url.value)?.toString() || demoReport.url;
  const agency = els.agency.value.trim() || demoReport.agency;
  state.previous = null;
  renderReport(demoFor(url, agency));
  setStatus('Демо-режим. Это пример отчёта, а не проверка вашего сайта.');
  showToast('Показан демонстрационный отчёт.');
}

function csvCell(value) {
  const text = String(value ?? '').replaceAll('"', '""');
  return `"${text}"`;
}

function downloadBlob(filename, content, type) {
  const blob = new Blob([content], { type });
  const link = document.createElement('a');
  link.href = URL.createObjectURL(blob);
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

function reportFilename(extension) {
  const domain = displayDomain(state.report.url).replace(/[^a-z0-9.-]/gi, '-');
  return `preflight-${domain}.${extension}`;
}

function exportJson() {
  downloadBlob(
    reportFilename('json'),
    JSON.stringify(state.report, null, 2),
    'application/json;charset=utf-8'
  );
  showToast('JSON скачан.');
}

function exportCsv() {
  const rows = [
    ['severity', 'category', 'title', 'detail', 'page', 'fix'],
    ...(state.report.findings || []).map((item) => [
      item.severity || '',
      item.category || '',
      item.title || '',
      item.detail || '',
      item.page || '',
      item.fix || ''
    ])
  ];
  const csv = '\uFEFF' + rows.map((row) => row.map(csvCell).join(';')).join('\r\n');
  downloadBlob(reportFilename('csv'), csv, 'text/csv;charset=utf-8');
  showToast('CSV скачан.');
}

els.form.addEventListener('submit', runCheck);

els.demoBtn.addEventListener('click', resetDemo);

els.recheckBtn.addEventListener('click', () => runCheck());

els.jsonBtn.addEventListener('click', exportJson);

els.csvBtn.addEventListener('click', exportCsv);

els.agency.addEventListener('input', () => {
  state.report.agency = els.agency.value.trim() || 'Ваша студия';
  renderReport(state.report);
});

els.url.addEventListener('change', () => {
  const url = normalizeUrl(els.url.value);
  if (url) els.url.value = url.toString();
});

document.querySelectorAll('.swatch').forEach((swatch) => {
  swatch.addEventListener('click', () => setAccent(swatch.dataset.accent));
});

els.filters.addEventListener('click', (event) => {
  const button = event.target.closest('[data-filter]');
  if (!button) return;
  state.filter = button.dataset.filter;
  document.querySelectorAll('.filter').forEach((filter) => {
    filter.classList.toggle('is-active', filter === button);
  });
  renderFindings();
});

els.clientViewBtn.addEventListener('click', () => {
  document.body.classList.toggle('client-view');
  const active = document.body.classList.contains('client-view');
  els.clientViewBtn.textContent = active ? 'Выйти из вида клиента' : 'Вид клиента';
  window.scrollTo({ top: 0, behavior: 'smooth' });
});

els.printBtn.addEventListener('click', () => window.print());

setAccent(state.accent);
renderReport(state.report);
