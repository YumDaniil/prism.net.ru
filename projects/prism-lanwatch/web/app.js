/* Prism LanWatch — веб-версия 2, логика интерфейса.
 *
 * ВАЖНО О ЧЕСТНОСТИ ДАННЫХ.
 * Браузерный JavaScript не умеет опрашивать локальную сеть (ARP, ICMP, mDNS):
 * для этого нужен доступ к сокетам и привилегии ОС. Поэтому весь список
 * устройств, статусы и отчёты здесь — ДЕМОНСТРАЦИОННЫЕ. Они генерируются
 * на клиенте и нигде не выдаются за реальные: в шапке и подвале стоит метка
 * «демо», метрики подписаны «демо-данные».
 *
 * ТОЧКА ПОДКЛЮЧЕНИЯ К БЭКЕНДУ.
 * Единственное место, которое нужно заменить на реальный сканер, —
 * функция scanNetwork() ниже. Она должна вернуть Promise с массивом устройств:
 *
 *   [{ ip: '192.168.1.10', name: 'MacBook Pro', mac: '00:1B:63:84:29:a1',
 *      vendor: 'Apple', online: true, lastSeen: '2026-11-27T10:42:00Z' }]
 *
 * Переключение между демо и бэкендом — флаг USE_BACKEND (см. ниже).
 * В интерфейсе он не показан: это настройка сборки/развёртывания.
 * Ниже готов пример запроса к POST /api/scan — раскомментируйте, когда
 * появится сервер.
 */

(function () {
  'use strict';

  /* ─── Настройки ─────────────────────────────────────── */

  // Скрытый переключатель: false — демо-данные, true — запрос к /api/scan.
  var USE_BACKEND = false;
  var API_ENDPOINT = '/api/scan';

  var DEMO_SCAN_MS = 1800;       // имитация длительности сканирования
  var HISTORY_LIMIT = 30;        // сколько отчётов хранить в истории
  var DEVICE_POOL = 26;          // размер «сети» в демо-режиме
  var STORE_KEY = 'prism-lanwatch-v3';

  /* ─── Уведомления: границы честности ────────────────── */
  // Браузер показывает уведомление из Notification API только пока страница
  // открыта. Серверного Web Push (HTTPS + VAPID-ключи + service worker)
  // здесь нет, поэтому при закрытой вкладке уведомлений не будет — и это
  // прямо сказано в интерфейсе и README. Разрешение запрашивается только
  // по нажатию кнопки: автозапрос при загрузке браузеры блокируют.
  var NOTIFY_TAG = 'prism-lanwatch-report';   // фиксированный tag: новое уведомление заменяет предыдущее

  /* ─── Состояние ─────────────────────────────────────── */

  var state = {
    running: false,
    scanning: false,
    intervalMin: 5,
    devices: [],        // текущий снимок сети
    knownMacs: {},      // MAC, встречавшиеся за сеанс
    newThisSession: 0,
    lostCount: 0,
    lastScanAt: null,
    scanCount: 0,
    nextReportAt: null,
    history: [],        // [{ id, at, online, offline, isNew, lost, total, text }]
    selectedReportId: null,
    filter: 'all',
    query: '',
    lastScanDuration: 0
  };

  var prevMacs = {};   // MAC, которые были онлайн в предыдущем скане

  /* ─── Ссылки на DOM ─────────────────────────────────── */

  function $(id) { return document.getElementById(id); }

  var els = {
    startBtn: $('startBtn'),
    stopBtn: $('stopBtn'),
    intervalInput: $('intervalInput'),
    pills: Array.prototype.slice.call(document.querySelectorAll('.pill')),
    nextReport: $('nextReport'),
    scanProgress: $('scanProgress'),
    linkState: $('linkState'),
    linkStateText: $('linkStateText'),
    modeLabel: $('modeLabel'),

    mOnline: $('mOnline'),
    mOnlineSub: $('mOnlineSub'),
    mNew: $('mNew'),
    mNewSub: $('mNewSub'),
    mLost: $('mLost'),
    mLostSub: $('mLostSub'),
    mLast: $('mLast'),
    mLastSub: $('mLastSub'),

    devSummary: $('devSummary'),
    searchInput: $('searchInput'),
    segs: Array.prototype.slice.call(document.querySelectorAll('.seg')),
    deviceBody: $('deviceBody'),
    deviceCards: $('deviceCards'),
    emptyState: $('emptyState'),

    histList: $('histList'),
    histSub: $('histSub'),
    clearHistory: $('clearHistory'),
    reportText: $('reportText'),
    repTime: $('repTime'),

    footClock: $('footClock'),

    notifyPanel: $('notifyPanel'),
    notifyStatus: $('notifyStatus'),
    notifyAsk: $('notifyAsk'),
    notifyNote: $('notifyNote'),
    notifyDeniedHint: $('notifyDeniedHint')
  };

  /* ─── Утилиты ───────────────────────────────────────── */

  function randInt(min, max) {
    return Math.floor(Math.random() * (max - min + 1)) + min;
  }

  function pick(list) {
    return list[randInt(0, list.length - 1)];
  }

  function pad2(n) {
    return String(n).padStart(2, '0');
  }

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function formatClock(date) {
    return pad2(date.getHours()) + ':' + pad2(date.getMinutes()) + ':' + pad2(date.getSeconds());
  }

  function formatStamp(iso) {
    var d = new Date(iso);
    return pad2(d.getDate()) + '.' + pad2(d.getMonth() + 1) + '.' + d.getFullYear() +
      ', ' + pad2(d.getHours()) + ':' + pad2(d.getMinutes());
  }

  function formatShort(iso) {
    var d = new Date(iso);
    return pad2(d.getHours()) + ':' + pad2(d.getMinutes()) + ':' + pad2(d.getSeconds());
  }

  function formatAgo(iso) {
    var sec = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
    if (sec < 10) return 'только что';
    if (sec < 60) return sec + ' сек назад';
    var min = Math.round(sec / 60);
    if (min < 60) return min + ' мин назад';
    var hours = Math.round(min / 60);
    if (hours < 24) return hours + ' ч назад';
    return Math.round(hours / 24) + ' дн назад';
  }

  function savedStore() {
    try {
      return JSON.parse(localStorage.getItem(STORE_KEY) || '{}') || {};
    } catch (e) {
      return {};
    }
  }

  function saveStore() {
    try {
      localStorage.setItem(STORE_KEY, JSON.stringify({
        intervalMin: state.intervalMin
      }));
    } catch (e) {
      /* хранилище недоступно — работаем без сохранения настроек */
    }
  }

  /* ─── Уведомления браузера ──────────────────────────── */

  /**
   * Русское склонение: plural(1,'устройство','устройства','устройств') → 'устройство'.
   * 0 → 'устройств', 1 → 'устройство', 2..4 → 'устройства',
   * 11..14 → 'устройств', 21 → 'устройство', 22 → 'устройства'.
   */
  function plural(n, one, few, many) {
    var num = Math.abs(Math.trunc(Number(n) || 0)) % 100;
    var last = num % 10;
    if (num >= 11 && num <= 14) return many;
    if (last === 1) return one;
    if (last >= 2 && last <= 4) return few;
    return many;
  }

  function devicesWord(n) { return plural(n, 'устройство', 'устройства', 'устройств'); }

  function notificationsSupported() {
    return typeof window !== 'undefined' && 'Notification' in window;
  }

  // 'unsupported' | 'notDetermined' | 'granted' | 'denied'
  function notificationPermission() {
    if (!notificationsSupported()) return 'unsupported';
    var p = window.Notification.permission;
    if (p === 'granted' || p === 'denied') return p;
    return 'notDetermined';
  }

  /**
   * Запрос разрешения. Вызывать ТОЛЬКО из обработчика действия пользователя
   * (клик по кнопке или «Начать сканирование»); при загрузке не вызывать.
   */
  function requestPermission() {
    if (!notificationsSupported()) return Promise.resolve('unsupported');

    var current = notificationPermission();
    if (current === 'granted' || current === 'denied' || current === 'unsupported') {
      return Promise.resolve(current);
    }

    var result;
    try {
      result = window.Notification.requestPermission();
    } catch (e) {
      // Старые браузеры принимают колбэк
      return new Promise(function (resolve) {
        try {
          window.Notification.requestPermission(function (p) {
            resolve(p || notificationPermission());
          });
        } catch (err) {
          resolve('unsupported');
        }
      });
    }

    // Новые браузеры возвращают Promise, самые старые — колбэк (undefined)
    if (result && typeof result.then === 'function') {
      return result.then(function (p) {
        return p || notificationPermission();
      }).catch(function () {
        return notificationPermission();
      });
    }

    return new Promise(function (resolve) {
      // Колбэк мог не сработать — просто перечитываем permission
      window.setTimeout(function () { resolve(notificationPermission()); }, 300);
    });
  }

  /**
   * Тело уведомления: «В сети: N устройств · новых нет» / «· 1 новое» /
   * «· новых: K» / «· пропало M».
   */
  function buildNotifyBody(data) {
    var online = Math.max(0, Math.trunc(Number(data.online) || 0));
    var newDevices = Math.max(0, Math.trunc(Number(data.newDevices) || 0));
    var lost = Math.max(0, Math.trunc(Number(data.lost) || 0));

    var body = 'В сети: ' + online + ' ' + devicesWord(online);
    if (newDevices <= 0) {
      body += ' · новых нет';
    } else if (newDevices === 1) {
      body += ' · 1 новое';
    } else {
      body += ' · новых: ' + newDevices;
    }
    if (lost > 0) {
      body += ' · пропало ' + lost;
    }
    return body;
  }

  /**
   * Показывает уведомление об отчёте. Только для автоматических отчётов
   * (auto === true) и только при разрешении granted. Никогда не бросает
   * исключение: при denied / unsupported просто возвращает false.
   */
  function notifyReport(data) {
    var opts = data || {};
    if (opts.auto !== true) return false;
    if (!notificationsSupported()) return false;
    if (notificationPermission() !== 'granted') return false;
    if (document.visibilityState === 'hidden' && !state.running) return false;

    try {
      var note = new window.Notification('Prism LanWatch · отчёт', {
        body: buildNotifyBody(opts),
        icon: 'icon.svg',
        tag: NOTIFY_TAG
      });

      note.onclick = function () {
        try {
          window.focus();
          note.close();
        } catch (e) { /* закрытая вкладка — нечего фокусировать */ }
      };

      // Скрываем через 12 секунд, чтобы не копились на экране
      window.setTimeout(function () {
        try { note.close(); } catch (e) { /* уже закрыто */ }
      }, 12000);

      return true;
    } catch (e) {
      // Некоторые браузеры бросают исключение вместо null
      return false;
    }
  }

  function notificationStatusText() {
    switch (notificationPermission()) {
      case 'granted': return 'разрешены';
      case 'denied': return 'запрещены';
      case 'unsupported': return 'не поддерживаются браузером';
      default: return 'не запрошены';
    }
  }

  function renderNotifications() {
    var perm = notificationPermission();
    var granted = perm === 'granted';
    var canAsk = perm === 'notDetermined' || perm === 'denied';

    if (!els.notifyPanel) return;

    els.notifyStatus.textContent = notificationStatusText();
    els.notifyPanel.dataset.permission = perm;
    els.notifyStatus.className = 'notify-status' +
      (granted ? ' is-granted' : perm === 'denied' ? ' is-denied' : '');

    els.notifyAsk.hidden = !canAsk;
    els.notifyNote.hidden = !granted;
    els.notifyDeniedHint.hidden = perm !== 'denied';

    if (canAsk) {
      els.notifyAsk.textContent = perm === 'denied'
        ? 'Запросить снова'
        : 'Разрешить уведомления';
    }
  }

  /* ─── Демо-сеть ─────────────────────────────────────── */
  // Фиксированный «пул» устройств домашней сети. MAC и IP стабильны,
  // чтобы при повторных сканах устройство узнавалось и статус «новое»
  // имел смысл.

  var VENDORS = [
    { vendor: 'Apple', prefix: '00:1B:63', names: ['MacBook Pro', 'iPhone 15', 'iPad Air', 'Apple TV'] },
    { vendor: 'Samsung', prefix: '3C:5A:B4', names: ['Galaxy S24', 'Smart TV', 'Galaxy Tab'] },
    { vendor: 'Google', prefix: 'D8:FB:5A', names: ['Pixel 8', 'Nest Hub', 'Chromecast'] },
    { vendor: 'Xiaomi', prefix: 'B0:E2:35', names: ['Redmi Note 13', 'TV Stick', 'Mi Robot Vacuum'] },
    { vendor: 'Raspberry Pi', prefix: 'B8:27:EB', names: ['Raspberry Pi 4', 'Домашний сервер'] },
    { vendor: 'TP-Link', prefix: 'AC:84:C6', names: ['Archer AX55', 'Умная розетка'] },
    { vendor: 'Intel', prefix: '00:1A:11', names: ['Рабочая станция', 'Мини-ПК'] },
    { vendor: 'Espressif', prefix: 'D4:3D:7E', names: ['Датчик протечки', 'ESP32-модуль'] },
    { vendor: 'Synology', prefix: '00:11:32', names: ['NAS DiskStation'] },
    { vendor: 'HP', prefix: '9C:B6:54', names: ['Принтер LaserJet'] }
  ];

  var demoNetwork = null;

  function buildDemoNetwork() {
    var network = [];
    var usedIps = {};
    var order = ['192.168.1.'];
    var i;

    for (i = 0; i < DEVICE_POOL; i += 1) {
      var v = VENDORS[i % VENDORS.length];
      var ip;
      do {
        ip = order[0] + randInt(2, 254);
      } while (usedIps[ip]);
      usedIps[ip] = true;

      network.push({
        ip: ip,
        name: pick(v.names),
        mac: (v.prefix + ':' + [randInt(0, 255), randInt(0, 255), randInt(0, 255)]
          .map(function (b) { return pad2(b.toString(16)); }).join(':')).toUpperCase(),
        vendor: v.vendor,
        onlineLikely: Math.random() > 0.18
      });
    }

    network.sort(compareIp);
    return network;
  }

  function compareIp(a, b) {
    var pa = a.ip.split('.').map(Number);
    var pb = b.ip.split('.').map(Number);
    for (var i = 0; i < 4; i += 1) {
      if (pa[i] !== pb[i]) return pa[i] - pb[i];
    }
    return 0;
  }

  /* ─── ТОЧКА ПОДКЛЮЧЕНИЯ К БЭКЕНДУ ───────────────────── */

  /**
   * Возвращает Promise<Array<device>>.
   * Сейчас — демонстрационные данные. Для реального сканирования
   * нужно переключить USE_BACKEND на true и поднять сервер,
   * принимающий POST /api/scan.
   */
  function scanNetwork() {
    if (USE_BACKEND) {
      // ── Реальный бэкенд ─────────────────────────────────
      // Ожидаемый ответ: { devices: [{ ip, name, mac, vendor, online, lastSeen }] }
      return fetch(API_ENDPOINT, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ subnet: null, intervalMin: state.intervalMin })
      }).then(function (res) {
        if (!res.ok) {
          throw new Error('Сервер вернул код ' + res.status);
        }
        return res.json();
      }).then(function (data) {
        var list = (data && data.devices) || [];
        return list.map(function (d) {
          return {
            ip: String(d.ip || ''),
            name: String(d.name || 'Без имени'),
            mac: String(d.mac || '').toLowerCase(),
            vendor: String(d.vendor || ''),
            online: d.online !== false,
            lastSeen: d.lastSeen || new Date().toISOString()
          };
        });
      });
      // ── Конец блока бэкенда ────────────────────────────
    }

    // ── Демо-данные ─────────────────────────────────────
    if (!demoNetwork) demoNetwork = buildDemoNetwork();

    return new Promise(function (resolve) {
      window.setTimeout(function () {
        var now = Date.now();
        var list = [];

        demoNetwork.forEach(function (base) {
          var wasOnline = !!prevMacs[base.mac];
          var online;
          if (wasOnline) {
            online = Math.random() > 0.06;          // обычно остаётся онлайн
          } else {
            online = base.onlineLikely && Math.random() > 0.35;
          }

          // Иногда «появляется» устройство, которого не было в пуле
          if (!online) return;

          var seenAgo = online ? randInt(0, 90) : randInt(120, 3600);
          list.push({
            ip: base.ip,
            name: base.name,
            mac: base.mac,
            vendor: base.vendor,
            online: online,
            lastSeen: new Date(now - (wasOnline ? randInt(0, 40) : seenAgo) * 1000).toISOString()
          });
        });

        // Офлайн-устройства из прошлых сканов остаются в списке, но тусклые
        Object.keys(prevMacs).forEach(function (mac) {
          var exists = list.some(function (d) { return d.mac === mac; });
          if (exists) return;
          list.push({
            ip: prevMacs[mac].ip,
            name: prevMacs[mac].name,
            mac: mac,
            vendor: prevMacs[mac].vendor,
            online: false,
            lastSeen: prevMacs[mac].lastSeen
          });
        });

        list.sort(compareIp);
        resolve(list);
      }, DEMO_SCAN_MS);
    });
  }

  /* ─── Обработка результата скана ────────────────────── */

  function applyScan(rawDevices) {
    var nowIso = new Date().toISOString();
    var prevOnline = {};
    Object.keys(prevMacs).forEach(function (mac) { prevOnline[mac] = true; });

    var devices = rawDevices.map(function (d) {
      var isNew = !!d.online && !state.knownMacs[d.mac];
      if (d.online) state.knownMacs[d.mac] = true;
      return {
        ip: d.ip,
        name: d.name,
        mac: d.mac,
        vendor: d.vendor,
        online: !!d.online,
        isNew: isNew,
        lastSeen: d.lastSeen
      };
    });

    var lost = 0;
    var nextPrev = {};
    devices.forEach(function (d) {
      if (d.online) {
        nextPrev[d.mac] = d;
      } else if (prevOnline[d.mac]) {
        lost += 1;
      }
    });

    state.newThisSession = devices.filter(function (d) { return d.isNew; }).length;
    state.lostCount = lost;
    state.devices = devices;
    prevMacs = nextPrev;
    state.lastScanAt = nowIso;
    state.scanCount += 1;

    var online = devices.filter(function (d) { return d.online; });
    var offline = devices.length - online.length;

    addHistory({
      at: nowIso,
      online: online.length,
      offline: offline,
      isNew: state.newThisSession,
      lost: lost,
      total: devices.length,
      text: buildReportText(devices, nowIso, lost)
    });
  }

  function buildReportText(devices, atIso, lost) {
    var online = devices.filter(function (d) { return d.online; });
    var offline = devices.filter(function (d) { return !d.online; });
    var badge = USE_BACKEND ? '' : ' (демо-данные)';
    var lines = [];

    lines.push('ОТЧЁТ НАБЛЮДЕНИЯ' + badge);
    lines.push('Время:      ' + formatStamp(atIso));
    lines.push('Сеть:       192.168.1.0/24');
    lines.push('');
    lines.push('Онлайн:     ' + online.length);
    lines.push('Офлайн:     ' + offline.length);
    lines.push('Новых:      ' + state.newThisSession);
    lines.push('Пропало:    ' + lost);
    lines.push('');
    lines.push('УСТРОЙСТВА');
    lines.push('────────────────────────────────────────────────');

    devices.forEach(function (d) {
      var ip = (d.ip + '             ').slice(0, 15);
      var mark = d.online ? '●' : '○';
      lines.push(mark + ' ' + ip + '  ' + d.mac + '  ' + d.name);
    });

    if (devices.length === 0) {
      lines.push('Устройства не обнаружены.');
    }

    lines.push('────────────────────────────────────────────────');
    if (!USE_BACKEND) {
      lines.push('Демонстрационные данные: реальное сканирование');
      lines.push('выполняется на сервере через ' + API_ENDPOINT + '.');
    }

    return lines.join('\n');
  }

  function addHistory(entry) {
    entry.id = 'r' + Date.now() + '-' + state.scanCount;
    state.history.unshift(entry);
    if (state.history.length > HISTORY_LIMIT) {
      state.history.length = HISTORY_LIMIT;
    }
    state.selectedReportId = entry.id;
  }

  /* ─── Отрисовка ─────────────────────────────────────── */

  function renderMetrics() {
    var online = state.devices.filter(function (d) { return d.online; }).length;
    var hasData = state.lastScanAt !== null;

    els.mOnline.textContent = hasData ? online : '—';
    els.mOnline.className = 'metric-value' + (hasData ? ' tone-teal' : '');

    els.mNew.textContent = hasData ? state.newThisSession : '—';
    els.mNew.className = 'metric-value' + (state.newThisSession > 0 ? ' tone-accent' : '');

    els.mLost.textContent = hasData ? state.lostCount : '—';

    els.mLast.textContent = hasData ? formatClock(new Date(state.lastScanAt)) : '—';

    els.mOnlineSub.textContent = hasData
      ? 'из ' + state.devices.length + ' в списке'
      : 'ожидание первого скана';

    els.mNewSub.textContent = hasData
      ? (state.scanCount > 1 ? 'сканов: ' + state.scanCount : 'первый скан сеанса')
      : 'появятся после скана';

    els.mLostSub.textContent = hasData
      ? (state.lostCount > 0 ? 'перестали отвечать' : 'все на связи')
      : 'устройства без ответа';

    els.mLastSub.textContent = hasData
      ? 'длительность ' + Math.round(state.lastScanDuration / 100) / 10 + ' с'
      : 'сканов пока нет';
  }

  function renderDevices() {
    var query = state.query.trim().toLowerCase();
    var filter = state.filter;

    var list = state.devices.filter(function (d) {
      var statusOk =
        filter === 'all' ||
        (filter === 'online' && d.online) ||
        (filter === 'offline' && !d.online) ||
        (filter === 'new' && d.isNew);
      if (!statusOk) return false;
      if (!query) return true;
      return (
        d.name.toLowerCase().indexOf(query) !== -1 ||
        d.ip.indexOf(query) !== -1 ||
        d.mac.indexOf(query) !== -1 ||
        d.vendor.toLowerCase().indexOf(query) !== -1
      );
    });

    // Таблица
    if (state.devices.length === 0) {
      els.deviceBody.innerHTML =
        '<tr class="placeholder-row"><td colspan="5">Здесь появится список устройств.</td></tr>';
    } else if (list.length === 0) {
      els.deviceBody.innerHTML =
        '<tr class="placeholder-row"><td colspan="5">По этому фильтру устройств нет.</td></tr>';
    } else {
      els.deviceBody.innerHTML = list.map(rowMarkup).join('');
    }

    // Карточки для узких экранов
    els.deviceCards.innerHTML = list.map(cardMarkup).join('');

    els.emptyState.hidden = !(state.devices.length > 0 && list.length === 0);

    // Сводка
    var online = state.devices.filter(function (d) { return d.online; }).length;
    if (state.devices.length === 0) {
      els.devSummary.textContent = 'Список пуст — начните сканирование.';
    } else {
      var shown = list.length === state.devices.length
        ? 'Всего ' + state.devices.length
        : 'Показано ' + list.length + ' из ' + state.devices.length;
      els.devSummary.textContent = shown + ' · онлайн ' + online;
    }
  }

  function statusMarkup(d) {
    if (d.isNew) return '<span class="status status--new">Новое</span>';
    if (d.online) return '<span class="status status--online">Онлайн</span>';
    return '<span class="status status--offline">Офлайн</span>';
  }

  function glyphMarkup(d) {
    var cls = 'dev-glyph';
    if (d.isNew) cls += ' is-new';
    else if (d.online) cls += ' is-online';
    return '<span class="' + cls + '" aria-hidden="true">' + escapeHtml(initials(d.name)) + '</span>';
  }

  function initials(name) {
    var parts = String(name).replace(/[^\wа-яёА-ЯЁ\s-]/g, ' ').trim().split(/\s+/);
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0].charAt(0) + parts[1].charAt(0)).toUpperCase();
  }

  function rowMarkup(d) {
    return '<tr>' +
      '<td><div class="dev-name">' + glyphMarkup(d) +
        '<div class="dev-title"><strong>' + escapeHtml(d.name) + '</strong>' +
        '<span class="dev-vendor">' + escapeHtml(d.vendor || 'устройство') + '</span></div>' +
      '</div></td>' +
      '<td><span class="mono">' + escapeHtml(d.ip) + '</span></td>' +
      '<td><span class="mono">' + escapeHtml(d.mac) + '</span></td>' +
      '<td>' + statusMarkup(d) + '</td>' +
      '<td class="cell-seen"><span class="seen-time">' + escapeHtml(formatStamp(d.lastSeen)) + '</span>' +
      '<span class="seen-ago">' + escapeHtml(formatAgo(d.lastSeen)) + '</span></td>' +
    '</tr>';
  }

  function cardMarkup(d) {
    return '<li class="dev-card">' +
      '<div class="dev-card-top"><div class="dev-name">' + glyphMarkup(d) +
        '<div class="dev-title"><strong>' + escapeHtml(d.name) + '</strong>' +
        '<span class="dev-vendor">' + escapeHtml(d.vendor || 'устройство') + '</span></div>' +
      '</div>' + statusMarkup(d) + '</div>' +
      '<div class="dev-card-grid">' +
        '<div><span>IP</span><b>' + escapeHtml(d.ip) + '</b></div>' +
        '<div><span>MAC</span><b>' + escapeHtml(d.mac) + '</b></div>' +
        '<div><span>Активность</span><b>' + escapeHtml(formatShort(d.lastSeen)) + '</b></div>' +
        '<div><span>Давно</span><b>' + escapeHtml(formatAgo(d.lastSeen)) + '</b></div>' +
      '</div>' +
    '</li>';
  }

  function renderHistory() {
    if (state.history.length === 0) {
      els.histList.innerHTML = '<li class="hist-empty">Пока ни одного отчёта.</li>';
      els.histSub.textContent = 'Отчёты формируются по интервалу.';
      els.reportText.textContent = 'Отчёта пока нет. Запустите сканирование, и здесь появится сводка.';
      els.repTime.textContent = 'Время не указано.';
      return;
    }

    els.histList.innerHTML = state.history.map(function (h) {
      var current = h.id === state.selectedReportId ? ' is-current' : '';
      return '<li class="hist-item' + current + '" data-id="' + escapeHtml(h.id) + '" tabindex="0" role="button">' +
        '<span class="hist-mark" aria-hidden="true"></span>' +
        '<span class="hist-time">' + escapeHtml(formatShort(h.at)) + '</span>' +
        '<span class="hist-meta">' + h.online + ' онлайн · ' + h.isNew + ' новых</span>' +
      '</li>';
    }).join('');

    els.histSub.textContent = 'Всего отчётов: ' + state.history.length +
      (USE_BACKEND ? '' : ' · демо');

    var selected = state.history.filter(function (h) { return h.id === state.selectedReportId; })[0] ||
      state.history[0];

    els.reportText.textContent = selected.text;
    els.repTime.textContent = 'Сформирован ' + formatStamp(selected.at) +
      ' · ' + (selected.total || 0) + ' в списке';
  }

  function renderLinkState() {
    var text;
    var mode;

    if (state.scanning) {
      els.linkState.dataset.state = 'scan';
      text = 'Сканирование подсети…';
    } else if (state.running) {
      els.linkState.dataset.state = 'live';
      if (state.nextReportAt) {
        var left = Math.max(0, Math.round((state.nextReportAt - Date.now()) / 1000));
        text = 'Наблюдение · отчёт через ' + formatCountdown(left);
      } else {
        text = 'Наблюдение идёт';
      }
    } else if (state.lastScanAt) {
      els.linkState.dataset.state = 'stopped';
      text = 'Наблюдение остановлено';
    } else {
      els.linkState.dataset.state = 'idle';
      text = 'Наблюдение не запущено';
    }

    els.linkStateText.textContent = text;

    mode = USE_BACKEND ? 'подключён к серверу' : 'демонстрация';
    els.modeLabel.textContent = mode + (USE_BACKEND ? '' : ' · без сканирования сети');

    els.startBtn.disabled = state.running || state.scanning;
    els.stopBtn.disabled = !state.running && !state.scanning;
    els.scanProgress.classList.toggle('is-on', state.scanning);
  }

  function formatCountdown(sec) {
    var m = Math.floor(sec / 60);
    var s = sec % 60;
    return pad2(m) + ':' + pad2(s);
  }

  function renderNextReport() {
    if (!state.running) {
      els.nextReport.textContent = 'наблюдение остановлено';
      return;
    }
    if (state.scanning) {
      els.nextReport.textContent = 'идёт скан';
      return;
    }
    if (!state.nextReportAt) {
      els.nextReport.textContent = '—';
      return;
    }
    var left = Math.max(0, Math.round((state.nextReportAt - Date.now()) / 1000));
    els.nextReport.textContent = 'через ' + formatCountdown(left) + ' · каждые ' + state.intervalMin + ' мин';
  }

  function renderAll() {
    renderMetrics();
    renderDevices();
    renderHistory();
    renderLinkState();
    renderNextReport();
    renderNotifications();
  }

  /* ─── Цикл сканирования ─────────────────────────────── */

  var timerId = null;
  var tickId = null;
  var inflight = null;

  function startWatching() {
    if (state.running) return;
    state.running = true;
    state.intervalMin = readInterval();
    scheduleNow();
    startTicker();
    renderLinkState();
    renderNextReport();
  }

  function stopWatching() {
    state.running = false;
    state.nextReportAt = null;
    clearTimeout(timerId);
    timerId = null;
    stopTicker();
    renderLinkState();
    renderNextReport();
  }

  function scheduleNow() {
    clearTimeout(timerId);
    if (!state.running) return;
    timerId = setTimeout(function () {
      runScan({ auto: false });
    }, 0);
  }

  function scheduleNext() {
    clearTimeout(timerId);
    if (!state.running) {
      state.nextReportAt = null;
      return;
    }
    state.nextReportAt = Date.now() + state.intervalMin * 60 * 1000;
    timerId = setTimeout(function () {
      // Сработал таймер интервала — это автоматический отчёт
      runScan({ auto: true });
    }, state.intervalMin * 60 * 1000);
  }

  var scanSequence = 0;

  function runScan(options) {
    if (state.scanning) return;
    var isAuto = !!(options && options.auto);
    state.scanning = true;
    state.nextReportAt = null;
    clearTimeout(timerId);
    timerId = null;
    renderLinkState();
    renderNextReport();

    var started = Date.now();
    inflight = scanNetwork()
      .then(function (devices) {
        state.lastScanDuration = Date.now() - started;
        applyScan(devices);
        state.scanning = false;
        inflight = null;
        scanSequence += 1;
        renderAll();
        scheduleNext();

        // Уведомление — только для автоматических отчётов по интервалу.
        // Первый скан после «Начать сканирование» идёт по кнопке (auto: false),
        // поэтому здесь не уведомляет; сканы по таймеру — auto: true.
        if (isAuto) {
          notifyReport({
            online: state.devices.filter(function (d) { return d.online; }).length,
            newDevices: state.newThisSession,
            lost: state.lostCount,
            auto: true
          });
          renderNotifications();
        }
      })
      .catch(function (err) {
        state.scanning = false;
        inflight = null;
        els.histSub.textContent = 'Ошибка сканирования: ' + (err && err.message ? err.message : 'неизвестная');
        renderLinkState();
        scheduleNext();
      });
  }

  function startTicker() {
    if (tickId) return;
    tickId = setInterval(function () {
      renderNextReport();
      if (state.running && !state.scanning) renderLinkState();
      els.footClock.textContent = formatStamp(new Date().toISOString());
    }, 1000);
  }

  function stopTicker() {
    if (state.running) return; // тикер продолжает обновлять часы
  }

  /* ─── Интервал ──────────────────────────────────────── */

  function readInterval() {
    var val = parseInt(els.intervalInput.value, 10);
    if (isNaN(val)) val = 5;
    val = Math.min(240, Math.max(1, val));
    els.intervalInput.value = String(val);
    state.intervalMin = val;
    syncPills(val);
    saveStore();
    return val;
  }

  function syncPills(val) {
    els.pills.forEach(function (p) {
      p.classList.toggle('is-active', Number(p.dataset.interval) === val);
    });
  }

  function setIntervalValue(val) {
    els.intervalInput.value = String(val);
    readInterval();
    if (state.running) {
      if (!state.scanning) scheduleNext();
      renderNextReport();
    }
  }

  /* ─── Обработчики ───────────────────────────────────── */

  function bindEvents() {
    els.startBtn.addEventListener('click', function () {
      // Жест пользователя: если разрешение ещё не запрошено, предлагаем его
      // один раз — здесь, в обработчике клика, а не при загрузке страницы.
      if (notificationPermission() === 'notDetermined') {
        requestPermission().then(function () {
          renderNotifications();
        });
      }
      startWatching();
    });

    els.stopBtn.addEventListener('click', function () {
      stopWatching();
    });

    els.intervalInput.addEventListener('change', function () {
      readInterval();
      if (state.running && !state.scanning) scheduleNext();
      renderNextReport();
    });
    els.intervalInput.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') {
        e.preventDefault();
        readInterval();
        if (state.running && !state.scanning) scheduleNext();
        renderNextReport();
      }
    });

    els.pills.forEach(function (p) {
      p.addEventListener('click', function () {
        setIntervalValue(Number(p.dataset.interval));
      });
    });

    els.searchInput.addEventListener('input', function () {
      state.query = els.searchInput.value;
      renderDevices();
    });

    els.segs.forEach(function (s) {
      s.addEventListener('click', function () {
        state.filter = s.dataset.filter;
        els.segs.forEach(function (o) { o.classList.toggle('is-active', o === s); });
        renderDevices();
      });
    });

    els.histList.addEventListener('click', function (e) {
      var item = e.target.closest('.hist-item');
      if (!item) return;
      state.selectedReportId = item.dataset.id;
      renderHistory();
    });

    els.histList.addEventListener('keydown', function (e) {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      var item = e.target.closest('.hist-item');
      if (!item) return;
      e.preventDefault();
      state.selectedReportId = item.dataset.id;
      renderHistory();
    });

    els.clearHistory.addEventListener('click', function () {
      state.history = [];
      state.selectedReportId = null;
      renderHistory();
    });

    if (els.notifyAsk) {
      els.notifyAsk.addEventListener('click', function () {
        // Единственное место, где разрешение запрашивается по кнопке.
        requestPermission().then(function () {
          renderNotifications();
        });
      });
    }

    // Обновление «столько-то назад» раз в 30 секунд
    setInterval(function () {
      if (state.devices.length) renderDevices();
    }, 30000);

    // При возврате на вкладку — свежие отсчёты времени
    document.addEventListener('visibilitychange', function () {
      if (!document.hidden) renderAll();
    });
  }

  /* ─── Запуск ────────────────────────────────────────── */

  function init() {
    var saved = savedStore();
    if (saved.intervalMin) {
      state.intervalMin = Math.min(240, Math.max(1, Number(saved.intervalMin) || 5));
    }
    els.intervalInput.value = String(state.intervalMin);
    syncPills(state.intervalMin);

    bindEvents();
    els.footClock.textContent = formatStamp(new Date().toISOString());
    startTicker();
    renderAll();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
