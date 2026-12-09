/* Prism Site v14 — project cards and app downloads. */
(function () {
  'use strict';

  if (typeof window === 'undefined' || typeof document === 'undefined') return;

  var projects = {
      compare: {
        index: '01',
        kind: 'ИНСТРУМЕНТ',
        status: 'Доступен',
        title: 'Prism Site Compare',
        description: 'Сравнивайте снимки экранов и веб-страницу — рядом, в наложении или переключаясь между ними.',
        features: ['Снимки экрана', 'Веб-страницы', 'Три режима сравнения'],
        url: 'https://prism.net.ru/projects/prism-site-compare/',
        downloads: {
          macOS: 'https://prism.net.ru/projects/prism-site-compare/downloads/Prism-Site-Compare-macOS-2.0.zip',
          Windows: 'https://prism.net.ru/projects/prism-site-compare/downloads/Prism-Site-Compare-Windows-2.0.zip'
        }
      },
      exif: {
        index: '02',
        kind: 'ИНСТРУМЕНТ',
        status: 'Доступен',
        title: 'Prism Photo EXIF',
        description: 'Смотрите EXIF, GPS и служебные данные фотографии. Убирайте лишнее перед публикацией — оригинал остаётся нетронутым.',
        features: ['Просмотр EXIF и GPS', 'Очистка JPEG и PNG', 'Локально, без загрузки'],
        url: 'https://prism.net.ru/projects/prism-photo-exif/',
        downloads: {
          macOS: 'https://prism.net.ru/projects/prism-photo-exif/downloads/Prism-Photo-EXIF-macOS-1.0.zip',
          Windows: 'https://prism.net.ru/projects/prism-photo-exif/downloads/Prism-Photo-EXIF-Windows-1.0.zip'
        }
      },
      renew: {
        index: '03',
        kind: 'ТРЕКЕР',
        status: 'Доступен',
        title: 'Prism Renew',
        description: 'Локальный трекер подписок: автопродления, разовые оплаты, периоды оплаты и реальная сумма списаний.',
        features: ['Автопродление', 'Периоды оплаты', 'Приложения macOS и Windows'],
        url: 'https://prism.net.ru/projects/prism-renew/',
        downloads: {
          macOS: 'https://prism.net.ru/projects/prism-renew/downloads/Prism-Renew-macOS-1.1.zip',
          Windows: 'https://prism.net.ru/projects/prism-renew/downloads/Prism-Renew-Windows-1.1.zip'
        }
      },
      tidy: {
        index: '04',
        kind: 'ФАЙЛЫ',
        status: 'Beta',
        title: 'Prism Tidy',
        description: 'Разложите завалы файлов по папкам. Prism Tidy предлагает план и ждёт подтверждения — ничего не удаляется автоматически.',
        features: ['Порядок в «Загрузках»', 'Предложения по папкам', 'Только после подтверждения'],
        url: 'https://prism.net.ru/projects/prism-tidy/',
        downloads: {
          macOS: 'https://prism.net.ru/projects/prism-tidy/downloads/Prism-Tidy-macOS-2.0.zip',
          Windows: 'https://prism.net.ru/projects/prism-tidy/downloads/Prism-Tidy-Windows-2.0.zip'
        }
      },
      preflight: {
        index: '05',
        kind: 'ПРОВЕРКА',
        status: 'Прототип',
        title: 'Prism Preflight',
        description: 'Предсдачная проверка сайта до 20 страниц: битые ссылки, SSL, security-заголовки, мобильный скриншот, вес страниц. Отчёт с брендом агентства.',
        features: ['Обход до 20 страниц', 'SSL, security-заголовки, битые ссылки', 'Мобильный скриншот 390×844, вес страницы', 'Сравнение отчётов, экспорт JSON / CSV / PDF', 'Режим «Вид клиента»'],
        url: 'https://prism.net.ru/projects/prism-preflight/',
        downloads: {
          macOS: 'https://prism.net.ru/projects/prism-preflight/downloads/Prism-Preflight-macOS-0.4.zip',
          Windows: 'https://prism.net.ru/projects/prism-preflight/downloads/Prism-Preflight-Windows-0.4.zip',
          web: 'https://prism.net.ru/projects/prism-preflight/'
        }
      },
      lanwatch: {
        index: '06',
        kind: 'СЕТЬ',
        status: 'Доступен',
        title: 'Prism LanWatch',
        description: 'Следите за устройствами в локальной сети. Prism LanWatch замечает новое подключение и сразу присылает системное уведомление — на macOS, на Windows или в браузере.',
        features: ['Уведомления о новых устройствах', 'История подключений и отчёты', 'macOS, Windows и веб-версия'],
        url: 'https://prism.net.ru/projects/prism-lanwatch/',
        downloads: {
          macOS: 'https://prism.net.ru/projects/prism-lanwatch/downloads/Prism-LanWatch-macOS-2.0.zip',
          Windows: 'https://prism.net.ru/projects/prism-lanwatch/downloads/Prism-LanWatch-Windows-2.0.zip',
          web: 'https://prism.net.ru/projects/prism-lanwatch/web/'
        }
      },
      timeline: {
        index: '07',
        kind: 'ВРЕМЯ',
        status: 'Доступен',
        title: 'Prism Timeline',
        description: 'Приложение живёт в строке меню и в фоне записывает, сколько длился день с включённым экраном и какое приложение было открыто. День выглядит как карта по часам, неделя собирается в отдельный экран.',
        features: ['Дорожки по часам и линия «сейчас»', 'Неделя: ритм, переключения, самое частое', 'macOS и Windows, данные только локально', 'Без разрешений и без облака'],
        url: 'https://prism.net.ru/projects/prism-timeline/',
        downloads: {
          macOS: 'https://prism.net.ru/projects/prism-timeline/downloads/Prism-Timeline-macOS-1.0.zip',
          Windows: 'https://prism.net.ru/projects/prism-timeline/downloads/Prism-Timeline-Windows-1.0.zip'
        }
      },
      facet: {
        index: '08',
        kind: 'ПЛАГИН',
        status: 'Доступен',
        title: 'Prism Facet',
        description: 'Грань Prism для Hermes Agent. Дописывает модели короткую подсказку — сначала решить, выиграет ли ответ от таблицы, графика или плана, и не рисовать ради рисования. В историю переписки эта строка не попадает.',
        features: [
          'Ставится одной фразой в чате Hermes',
          'Ничего не рисует сам и не меняет системный промпт',
          'Открытый код на GitHub, лицензия MIT',
          'Нужен Hermes Agent 0.22.5 или новее'
        ],
        url: 'https://github.com/YumDaniil/prism-facet',
        install: {
          chat: 'Установи плагин YumDaniil/prism-facet',
          shell: 'git clone https://github.com/YumDaniil/prism-facet.git "$HOME/.hermes/plugins/prism-facet"\nhermes plugins enable prism-facet',
          foot: 'Потом перезапустите Hermes. Нужен Hermes Agent 0.22.5 или новее. Код открыт, лицензия MIT.'
        }
      },
      xnote: {
        index: '09',
        kind: 'КАРТЫ',
        status: 'Доступен',
        title: 'Prism XNote',
        description: 'Интеллект-карты для macOS. Темы и подтемы создаются с клавиатуры, одна карта может иметь несколько листов, шесть цветовых гамм меняют линии и фон. Каждая карта — обычный файл .xnote на диске: темы, заметки и картинки внутри одного файла.',
        features: [
          'Темы с клавиатуры: Enter, Tab, стрелки',
          'Несколько листов на одну карту',
          'Поиск, заметки, папки, корзина на 30 дней',
          'Шесть цветовых гамм: линии и фон',
          'Только macOS, без аккаунта и облака'
        ],
        url: 'https://prism.net.ru/projects/prism-xnote/',
        downloads: {
          macOS: 'https://github.com/YumDaniil/prism.net.ru/releases/download/xnote-2.14/Prism-XNote-macOS-2.14.zip'
        }
      }
    };

  var modal = document.getElementById('project-modal');
  var panel = modal ? modal.querySelector('.project-modal__panel') : null;
  var closeButton = modal ? modal.querySelector('.project-modal__close') : null;
  var title = document.getElementById('project-modal-title');
  var description = document.getElementById('project-modal-description');
  var features = document.getElementById('project-modal-features');
  var index = document.getElementById('project-modal-index');
  var kind = document.getElementById('project-modal-kind');
  var status = document.getElementById('project-modal-status');
  var siteLink = document.getElementById('project-modal-site');
  var demoButton = document.getElementById('project-modal-demo');
  var menu = document.getElementById('project-download-menu');
  var note = document.getElementById('project-modal-note');
  var installBlock = document.getElementById('project-modal-install');
  var installCode = document.getElementById('project-modal-install-code');
  var installShell = document.getElementById('project-modal-install-shell');
  var installFoot = document.querySelector('.project-modal__install-foot');
  var installCopy = document.getElementById('project-modal-install-copy');
  var installCopyShell = document.getElementById('project-modal-install-copy-shell');
  var siteLabel = document.getElementById('project-modal-site-label');
  var demoLabel = document.getElementById('project-modal-demo-label');
  var downloadBlock = demoButton ? demoButton.closest('.project-modal__download') : null;
  var openButtons = Array.prototype.slice.call(document.querySelectorAll('[data-project-open]'));
  var lastTrigger = null;
  var currentProject = null;
  var menuOpen = false;
  var closeTimer = null;

  if (!modal || !panel || !title || !description || !features || !siteLink || !demoButton || !menu || !note) return;

  function focusableElements() {
    return Array.prototype.slice.call(panel.querySelectorAll(
      'a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])'
    )).filter(function (element) {
      return element.offsetWidth > 0 || element.offsetHeight > 0;
    });
  }

  function setOpenState(open) {
    modal.classList.toggle('is-open', open);
    modal.setAttribute('aria-hidden', String(!open));
    document.body.classList.toggle('project-modal-open', open);
    if (closeTimer !== null) {
      window.clearTimeout(closeTimer);
      closeTimer = null;
    }
    if (open) {
      modal.hidden = false;
      window.requestAnimationFrame(function () {
        modal.classList.add('is-open');
        if (closeButton) closeButton.focus({ preventScroll: true });
      });
    } else {
      modal.classList.remove('is-open');
      closeTimer = window.setTimeout(function () {
        modal.hidden = true;
        closeTimer = null;
      }, 260);
    }
  }

  function openMenu() {
    if (menuOpen) return;
    if (currentProject && currentProject.install) return;
    var anyDownload = false;
    Array.prototype.forEach.call(menu.querySelectorAll('[data-platform]'), function (choice) {
      if (!choice.hidden) anyDownload = true;
    });
    if (!anyDownload) return;
    menuOpen = true;
    menu.hidden = false;
    demoButton.setAttribute('aria-expanded', 'true');
    var first = menu.querySelector('[role="menuitem"]:not([hidden])');
    if (first) first.focus({ preventScroll: true });
  }

  function closeMenu(restoreFocus) {
    if (!menuOpen) return;
    menuOpen = false;
    menu.hidden = true;
    demoButton.setAttribute('aria-expanded', 'false');
    if (restoreFocus) demoButton.focus({ preventScroll: true });
  }

  function openProject(key, trigger) {
    var project = projects[key];
    if (!project) return;
    lastTrigger = trigger || null;
    currentProject = project;
    index.textContent = project.index;
    kind.textContent = project.kind;
    status.textContent = project.status;
    title.textContent = project.title;
    description.textContent = project.description;
    features.textContent = '';
    project.features.forEach(function (feature) {
      var item = document.createElement('li');
      item.textContent = feature;
      features.appendChild(item);
    });
    siteLink.href = project.url;
    siteLink.setAttribute('aria-label', 'Открыть сайт проекта ' + project.title);
    var isPlugin = Boolean(project.install);
    if (siteLabel) siteLabel.textContent = isPlugin ? 'Исходный код на GitHub' : 'Открыть сайт проекта';
    if (demoLabel) demoLabel.textContent = isPlugin ? 'Как установить' : 'Скачать приложение';
    if (installBlock) installBlock.hidden = !isPlugin;
    if (isPlugin) {
      if (installCode) installCode.textContent = project.install.chat;
      if (installShell) installShell.textContent = project.install.shell;
      if (installFoot) installFoot.textContent = project.install.foot;
    }
    var hasDownloads = Boolean(project.downloads);
    Array.prototype.forEach.call(menu.querySelectorAll('[data-platform]'), function (choice) {
      var platform = choice.getAttribute('data-platform');
      choice.hidden = !project.downloads || !project.downloads[platform];
    });
    if (downloadBlock) downloadBlock.hidden = !hasDownloads;
    demoButton.disabled = false;
    demoButton.setAttribute('aria-expanded', 'false');
    if (isPlugin) {
      note.textContent = 'Скопируйте строку и вставьте в чат Hermes.';
    } else {
      note.textContent = hasDownloads
        ? 'Выберите систему — начнётся скачивание архива.'
        : 'Приложения для macOS и Windows в разработке.';
    }
    closeMenu(false);
    openButtons.forEach(function (button) {
      button.setAttribute('aria-expanded', String(button === trigger));
    });
    setOpenState(true);
  }

  function closeProject() {
    closeMenu(false);
    setOpenState(false);
    openButtons.forEach(function (button) {
      button.setAttribute('aria-expanded', 'false');
    });
    if (lastTrigger && typeof lastTrigger.focus === 'function') {
      lastTrigger.focus({ preventScroll: true });
    }
  }

  openButtons.forEach(function (button) {
    button.addEventListener('click', function () {
      openProject(button.getAttribute('data-project-open'), button);
    });
  });

  Array.prototype.forEach.call(modal.querySelectorAll('[data-project-close]'), function (element) {
    element.addEventListener('click', closeProject);
  });

  if (closeButton) closeButton.addEventListener('click', closeProject);

  demoButton.addEventListener('click', function () {
    if (menuOpen) closeMenu(true);
    else openMenu();
  });

  menu.addEventListener('click', function (event) {
    var choice = event.target.closest('[data-platform]');
    if (!choice) return;
    var platform = choice.getAttribute('data-platform');
    var project = currentProject;
    var url = project && project.downloads ? project.downloads[platform] : null;
    if (!url) return;
    if (platform === 'web') {
      note.textContent = 'Открытие веб-версии…';
      closeMenu(false);
      window.open(url, '_blank', 'noopener,noreferrer');
      demoButton.focus({ preventScroll: true });
      return;
    }
    note.textContent = 'Скачивание для ' + platform + ' начинается…';
    closeMenu(false);
    var fileName = url.split('/').pop().split('?')[0] || (currentProject.title + '-' + platform + '.zip');
    var link = document.createElement('a');
    link.href = url;
    link.download = fileName;
    link.rel = 'noopener';
    document.body.appendChild(link);
    link.click();
    link.remove();
    demoButton.focus({ preventScroll: true });
  });

  function copyText(text, button) {
    if (!text) return;
    var done = function () {
      if (button) {
        var was = button.textContent;
        button.textContent = 'Скопировано';
        window.setTimeout(function () { button.textContent = was; }, 1600);
      }
      note.textContent = 'Строка скопирована — вставьте её в чат Hermes.';
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, function () { fallbackCopy(text, done); });
      return;
    }
    fallbackCopy(text, done);
  }

  function fallbackCopy(text, done) {
    var area = document.createElement('textarea');
    area.value = text;
    area.setAttribute('readonly', '');
    area.style.position = 'fixed';
    area.style.opacity = '0';
    document.body.appendChild(area);
    area.select();
    try { document.execCommand('copy'); done(); } catch (_) {}
    area.remove();
  }

  if (installCopy) {
    installCopy.addEventListener('click', function () {
      copyText(installCode ? installCode.textContent : '', installCopy);
    });
  }

  if (installCopyShell) {
    installCopyShell.addEventListener('click', function () {
      copyText(installShell ? installShell.textContent : '', installCopyShell);
    });
  }

  document.addEventListener('pointerdown', function (event) {
    if (menuOpen && !menu.contains(event.target) && !demoButton.contains(event.target)) {
      closeMenu(false);
    }
  });

  document.addEventListener('keydown', function (event) {
    if (modal.hidden) return;

    if (event.key === 'Escape' || event.key === 'Esc') {
      if (menuOpen) {
        event.preventDefault();
        closeMenu(true);
      } else {
        event.preventDefault();
        closeProject();
      }
      return;
    }

    if (event.key !== 'Tab') return;
    var focusable = focusableElements();
    if (!focusable.length) return;
    var first = focusable[0];
    var last = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });

  menu.addEventListener('keydown', function (event) {
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
    var items = Array.prototype.slice.call(menu.querySelectorAll('[role="menuitem"]'));
    if (!items.length) return;
    event.preventDefault();
    var current = items.indexOf(document.activeElement);
    var next = event.key === 'ArrowDown'
      ? (current + 1) % items.length
      : (current - 1 + items.length) % items.length;
    items[next].focus();
  });
})();