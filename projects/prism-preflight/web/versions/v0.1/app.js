/* Prism Preflight — web prototype 0.1
   Демо-данные + локальный чекер на 127.0.0.1:8093. */

const API_BASE = 'http://127.0.0.1:8093';

const demoReport = {
  url: 'https://northline.studio',
  agency: 'Northline Studio',
  score: 78,
  pages: 24,
  duration: '3,2 с',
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
      severity: 'critical',
      category: 'Формы',
      title: 'Форма обратной связи не отправляется',
      detail: 'POST /api/contact возвращает 500. На тестовой заявке письмо не создалось.',
      page: '/contacts',
      fix: 'Проверить обработчик и повторить тестовую заявку.'
    },
    {
      severity: 'warning',
      category: 'Доступность',
      title: 'Нет описания у 6 изображений',
      detail: 'У шести <img> отсутствует alt. Это мешает скринридерам и снижает оценку доступности.',
      page: 'Главная, /about',
      fix: 'Добавить описание или alt="" для декоративных картинок.'
    },
    {
      severity: 'warning',
      category: 'SEO',
      title: 'Слишком длинный title',
      detail: 'Заголовок страницы — 92 символа, в выдаче он обрежется. Смысл теряется.',
      page: '/services',
      fix: 'Сократить до 55–65 символов и оставить главный запрос.'
    },
    {
      severity: 'warning',
      category: 'Индексация',
      title: 'Нет sitemap.xml',
      detail: 'Карта сайта не отвечает. Поисковые системы будут медленнее находить новые страницы.',
      page: '/sitemap.xml',
      fix: 'Сгенерировать карту и добавить ссылку в robots.txt.'
    },
    {
      severity: 'warning',
      category: 'Скорость',
      title: 'Медленный первый ответ',
      detail: 'Сервер отвечает 2,4 секунды. Для мобильного пользователя это заметная задержка.',
      page: 'Главная',
      fix: 'Проверить хостинг, кэш и размер первого ответа.'
    },
    {
      severity: 'warning',
      category: 'Структура',
      title: 'Два H1 на странице',
      detail: 'На /about два главных заголовка. Это путает структуру документа и SEO.',
      page: '/about',
      fix: 'Оставить один H1, остальные понизить до H2.'
    }
  ]
};

const state = {
  report: structuredClone(demoReport),
  filter: 'all',
  accent: '#e8c486'
};

const $ = (selector) => document.querySelector(selector);

const els = {
  form: $('#checkForm'),
  url: $('#urlInput'),
  agency: $('#agencyInput'),
  checkBtn: $('#checkBtn'),
  demoBtn: $('#demoBtn'),
  status: $('#formStatus'),
  report: $('#report'),
  reportMeta: $('#reportMeta'),
  findingList: $('#findingList'),
  empty: $('#emptyState'),
  filters: $('#filters'),
  clientViewBtn: $('#clientViewBtn'),
  printBtn: $('#printBtn'),
  toast: $('#toast')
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

function renderReport(report) {
  state.report = report;
  const counts = reportCounts(report);
  const domain = displayDomain(report.url);
  const agency = report.agency || 'Ваша студия';
  const score = Math.max(0, Math.min(100, Number(report.score) || 0));
  const pages = Number(report.pages) || 0;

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
  $('#reportMeta').textContent = `${report.demo ? 'демо' : 'проверка'} · ${pages} ${plural(pages, 'страница', 'страницы', 'страниц')}`;
  $('#footerAgency').textContent = agency;
  $('#nextStepText').textContent = counts.critical
    ? 'Сначала закройте критичные пункты: они влияют на доверие клиента и работу сайта. Остальное можно исправить в течение недели, не задерживая сдачу.'
    : 'Критичных замечаний нет. Можно передавать клиенту и закрыть желательные пункты в течение недели.';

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
  renderReport(report);
  setStatus(reason || 'Локальный чекер не запущен — показан демо-отчёт.');
  showToast('Демо-режим: для реальной проверки запустите server.py');
}

async function runCheck(event) {
  event.preventDefault();
  const url = normalizeUrl(els.url.value);
  const agency = els.agency.value.trim() || 'Ваша студия';

  if (!url) {
    setStatus('Введите адрес вида https://example.ru', true);
    els.url.focus();
    return;
  }

  els.url.value = url.toString();
  setLoading(true);
  setStatus('Проверяем публичные страницы…');

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 22000);

  try {
    const response = await fetch(`${API_BASE}/check?url=${encodeURIComponent(url.toString())}`, {
      signal: controller.signal,
      headers: { Accept: 'application/json' }
    });

    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    if (!data || !Array.isArray(data.findings)) throw new Error('Некорректный ответ чекера');

    data.agency = agency;
    data.demo = false;
    renderReport(data);
    setStatus(`Проверено: ${data.pages || 1} ${plural(data.pages || 1, 'страница', 'страницы', 'страниц')}. Замечаний: ${data.findings.length}.`);
    showToast('Отчёт готов. Можно передавать клиенту.');
  } catch (error) {
    const reason = error.name === 'AbortError'
      ? 'Проверка заняла слишком много времени — показан демо-отчёт.'
      : 'Локальный чекер не отвечает — показан демо-отчёт.';
    fallbackReport(url.toString(), agency, reason);
  } finally {
    clearTimeout(timer);
    setLoading(false);
  }
}

function resetDemo() {
  const url = normalizeUrl(els.url.value)?.toString() || demoReport.url;
  const agency = els.agency.value.trim() || demoReport.agency;
  renderReport(demoFor(url, agency));
  setStatus('Демо-режим. Для реальной проверки запустите локальный чекер.');
  showToast('Показан демонстрационный отчёт.');
}

els.form.addEventListener('submit', runCheck);

els.demoBtn.addEventListener('click', resetDemo);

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
