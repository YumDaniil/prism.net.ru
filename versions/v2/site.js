/* Prism Site v1 — native navigation, reduced-motion support, scroll visuals. */
(function () {
  'use strict';

  if (typeof window === 'undefined' || typeof document === 'undefined') return;

  var root = document.documentElement;
  if (!root) return;
  if (root.classList) root.classList.add('js');

  var menuToggle = document.getElementById('menu-toggle');
  var siteNav = document.getElementById('site-nav');
  var pageProgress = document.getElementById('page-progress');
  var prism = document.getElementById('scroll-prism');
  var beamPath = document.getElementById('beam-path');
  var revealItems = Array.prototype.slice.call(document.querySelectorAll('[data-reveal]'));
  var menuOpen = false;
  var frameRequest = null;
  var revealObserver = null;
  var beamLength = 0;
  var motionQuery = getMediaQuery('(prefers-reduced-motion: reduce)');
  var mobileQuery = getMediaQuery('(max-width: 680px)');
  var reducedMotion = Boolean(motionQuery && motionQuery.matches);

  function getMediaQuery(query) {
    if (typeof window.matchMedia !== 'function') return null;
    try {
      return window.matchMedia(query);
    } catch (error) {
      return null;
    }
  }

  function isMobileViewport() {
    return mobileQuery
      ? Boolean(mobileQuery.matches)
      : typeof window.innerWidth === 'number' && window.innerWidth <= 680;
  }

  function syncMenuVisibility() {
    if (!menuToggle || !siteNav) return;
    siteNav.hidden = isMobileViewport() && !menuOpen;
  }

  function setMenuOpen(open, restoreFocus) {
    if (!menuToggle || !siteNav) return;
    menuOpen = Boolean(open);
    menuToggle.setAttribute('aria-expanded', String(menuOpen));
    menuToggle.setAttribute('aria-label', menuOpen ? 'Закрыть меню' : 'Открыть меню');
    siteNav.classList.toggle('is-open', menuOpen);
    syncMenuVisibility();
    if (!menuOpen && restoreFocus && typeof menuToggle.focus === 'function') {
      menuToggle.focus();
    }
  }

  if (menuToggle && siteNav) {
    setMenuOpen(false, false);
    menuToggle.addEventListener('click', function () {
      setMenuOpen(!menuOpen, false);
    });

    siteNav.addEventListener('click', function (event) {
      var target = event.target;
      while (target && target !== siteNav) {
        if (target.tagName && target.tagName.toLowerCase() === 'a' && target.hasAttribute('href')) {
          setMenuOpen(false, false);
          return;
        }
        target = target.parentElement;
      }
    });

    document.addEventListener('keydown', function (event) {
      if ((event.key === 'Escape' || event.key === 'Esc') && menuOpen) {
        setMenuOpen(false, true);
      }
    });
  }

  function revealAll() {
    revealItems.forEach(function (item) {
      item.classList.add('is-visible');
    });
  }

  function setReducedMotionOverrides(enabled) {
    var targets = revealItems.slice();
    if (prism) targets.push(prism);
    if (pageProgress) targets.push(pageProgress);

    targets.forEach(function (element) {
      if (!element.style) return;
      if (enabled) {
        element.style.setProperty('transition', 'none', 'important');
        element.style.setProperty('animation', 'none', 'important');
      } else {
        element.style.removeProperty('transition');
        element.style.removeProperty('animation');
      }
    });
  }

  function setupRevealObserver() {
    if (revealObserver) {
      try {
        revealObserver.disconnect();
      } catch (error) {
        // Keep the fallback path available if an observer implementation fails.
      }
      revealObserver = null;
    }

    if (reducedMotion || typeof window.IntersectionObserver !== 'function') {
      revealAll();
      return;
    }

    try {
      revealObserver = new window.IntersectionObserver(function (entries, observer) {
        entries.forEach(function (entry) {
          if (!entry.isIntersecting) return;
          entry.target.classList.add('is-visible');
          observer.unobserve(entry.target);
        });
      }, { threshold: 0.12, rootMargin: '0px 0px -4% 0px' });

      revealItems.forEach(function (item) {
        if (!item.classList.contains('is-visible')) revealObserver.observe(item);
      });
    } catch (error) {
      if (revealObserver) {
        try {
          revealObserver.disconnect();
        } catch (disconnectError) {
          // Content is still made visible below.
        }
        revealObserver = null;
      }
      revealAll();
    }
  }

  function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value));
  }

  function readProgress() {
    var scrollingElement = document.scrollingElement || root;
    var body = document.body;
    var documentHeight = Math.max(
      scrollingElement ? scrollingElement.scrollHeight || 0 : 0,
      body ? body.scrollHeight || 0 : 0
    );
    var viewportHeight = window.innerHeight || root.clientHeight || 0;
    var maxScroll = Math.max(0, documentHeight - viewportHeight);
    var scrollTop = typeof window.scrollY === 'number'
      ? window.scrollY
      : (scrollingElement ? scrollingElement.scrollTop || 0 : 0);

    return {
      value: maxScroll > 1 ? clamp(scrollTop / maxScroll, 0, 1) : 0,
      canScroll: maxScroll > 1
    };
  }

  function setScrollVariable(name, value) {
    root.style.setProperty(name, value);
    if (prism && prism.style !== root.style) prism.style.setProperty(name, value);
  }

  function setPrismState(progress, canScroll) {
    if (!prism) return;

    if (reducedMotion || !canScroll) {
      setScrollVariable('--scroll-x', '0px');
      setScrollVariable('--scroll-y', '0px');
      setScrollVariable('--scroll-rotation', '-11deg');
      setScrollVariable('--scroll-scale', '1');
      setScrollVariable('--scroll-opacity', '1');
      return;
    }

    var phase = progress * Math.PI * 2;
    var x = Math.sin(phase * 1.5) * 46;
    var y = Math.cos(phase * 2) * 30 - progress * 38;
    var rotation = progress * 540 + Math.sin(phase * 2.5) * 24;
    var scale = 0.76 + 0.24 * (0.5 + 0.5 * Math.sin(phase * 3));
    var opacity = 0.42 + 0.58 * Math.sin(Math.PI * progress);

    setScrollVariable('--scroll-x', x.toFixed(2) + 'px');
    setScrollVariable('--scroll-y', y.toFixed(2) + 'px');
    setScrollVariable('--scroll-rotation', rotation.toFixed(2) + 'deg');
    setScrollVariable('--scroll-scale', scale.toFixed(3));
    setScrollVariable('--scroll-opacity', opacity.toFixed(3));
  }

  function setBeamState(progress, canScroll) {
    if (!beamPath) return;
    beamPath.style.setProperty('--beam-progress', String(progress));
    if (beamLength > 0) {
      beamPath.style.strokeDasharray = String(beamLength);
      beamPath.style.strokeDashoffset = reducedMotion || !canScroll
        ? '0'
        : String(beamLength * (1 - progress));
    }
  }

  function updateScrollState() {
    var state = reducedMotion
      ? { value: 0, canScroll: false }
      : readProgress();
    var progress = state.value;
    var value = progress.toFixed(4);

    root.style.setProperty('--page-progress', value);
    if (pageProgress) pageProgress.style.setProperty('--page-progress', value);
    setPrismState(progress, state.canScroll);
    setBeamState(progress, state.canScroll);
  }

  function requestFrame(callback) {
    if (typeof window.requestAnimationFrame === 'function') {
      return window.requestAnimationFrame(callback);
    }
    return window.setTimeout(callback, 16);
  }

  function scheduleScrollUpdate() {
    if (frameRequest !== null) return;
    frameRequest = requestFrame(function () {
      frameRequest = null;
      updateScrollState();
    });
  }

  function applyMotionPreference(nextReducedMotion) {
    reducedMotion = Boolean(nextReducedMotion);
    root.style.scrollBehavior = reducedMotion ? 'auto' : 'smooth';
    setReducedMotionOverrides(reducedMotion);
    setupRevealObserver();
    scheduleScrollUpdate();
  }

  if (beamPath && typeof beamPath.getTotalLength === 'function') {
    try {
      beamLength = beamPath.getTotalLength();
    } catch (error) {
      beamLength = 0;
    }
  }
  if (beamPath && beamPath.style) beamPath.style.animation = 'none';

  applyMotionPreference(reducedMotion);

  if (motionQuery) {
    if (typeof motionQuery.addEventListener === 'function') {
      motionQuery.addEventListener('change', function (event) {
        applyMotionPreference(event.matches);
      });
    } else if (typeof motionQuery.addListener === 'function') {
      motionQuery.addListener(function (event) {
        applyMotionPreference(event.matches);
      });
    }
  }

  window.addEventListener('scroll', scheduleScrollUpdate, { passive: true });
  window.addEventListener('resize', function () {
    syncMenuVisibility();
    scheduleScrollUpdate();
  }, { passive: true });
})();
