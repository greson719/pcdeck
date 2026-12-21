/**
 * PCDeck — Vercel Web Analytics Privacy & Owner Visit Exclusion
 * Bulletproof mechanism to prevent developer, creator, and owner visits from
 * skewing Vercel Web Analytics metrics.
 */
(function () {
  'use strict';

  var STORAGE_KEY = 'pcdeck_no_track';
  var VA_DISABLE_KEY = 'va-disable';

  // Helper: check cookie
  function getCookie(name) {
    try {
      var match = document.cookie.match(new RegExp('(^|;\\s*)(' + name + ')=([^;]*)'));
      return match ? decodeURIComponent(match[3]) : null;
    } catch (e) {
      return null;
    }
  }

  // Helper: set persistent cookie (10 years)
  function setCookie(name, val) {
    try {
      document.cookie = name + '=' + encodeURIComponent(val) + '; path=/; max-age=315360000; SameSite=Lax';
    } catch (e) {}
  }

  // Helper: remove cookie
  function removeCookie(name) {
    try {
      document.cookie = name + '=; path=/; max-age=0; SameSite=Lax';
    } catch (e) {}
  }

  // 1. Inspect URL parameters and Hash
  var params = null;
  try {
    params = new URLSearchParams(window.location.search);
  } catch (e) {}

  var hash = (window.location.hash || '').toLowerCase();

  var shouldDisable = false;
  var shouldEnable = false;

  if (params) {
    if (params.get('notrack') === '1' || 
        params.get('admin') === '1' || 
        params.get('dev') === '1' || 
        params.get('owner') === '1' || 
        params.get('ignore') === '1' || 
        params.get('me') === '1') {
      shouldDisable = true;
    } else if (params.get('track') === '1' || params.get('enable_analytics') === '1') {
      shouldEnable = true;
    }
  }

  if (hash === '#admin' || hash === '#notrack' || hash === '#dev' || hash === '#owner' || hash === '#ignore') {
    shouldDisable = true;
  }

  // On dedicated exclusion page (/ignore-my-visit/ or /admin/) automatically block
  if (window.location.pathname.indexOf('/ignore-my-visit') !== -1 || window.location.pathname.indexOf('/admin') !== -1) {
    shouldDisable = true;
  }

  if (shouldDisable) {
    try {
      localStorage.setItem(STORAGE_KEY, '1');
      localStorage.setItem(VA_DISABLE_KEY, '1');
      sessionStorage.setItem(STORAGE_KEY, '1');
    } catch (e) {}
    setCookie(STORAGE_KEY, '1');
    setCookie(VA_DISABLE_KEY, '1');
    showNotification('🛡️ PCDeck: Owner visit restriction ENABLED. Vercel will ignore visits from this device.');
  } else if (shouldEnable) {
    try {
      localStorage.removeItem(STORAGE_KEY);
      localStorage.removeItem(VA_DISABLE_KEY);
      sessionStorage.removeItem(STORAGE_KEY);
    } catch (e) {}
    removeCookie(STORAGE_KEY);
    removeCookie(VA_DISABLE_KEY);
    showNotification('PCDeck: Analytics re-enabled on this device.');
  }

  // 2. Determine if currently blocked across any storage layer
  var isBlocked = false;
  try {
    if (localStorage.getItem(STORAGE_KEY) === '1' || 
        localStorage.getItem(VA_DISABLE_KEY) === '1' || 
        sessionStorage.getItem(STORAGE_KEY) === '1') {
      isBlocked = true;
    }
  } catch (e) {}

  if (!isBlocked && (getCookie(STORAGE_KEY) === '1' || getCookie(VA_DISABLE_KEY) === '1')) {
    isBlocked = true;
    // Re-sync to localStorage
    try {
      localStorage.setItem(STORAGE_KEY, '1');
      localStorage.setItem(VA_DISABLE_KEY, '1');
    } catch (e) {}
  }

  // Localhost & private network bypass
  var hostname = (window.location.hostname || '').toLowerCase();
  if (hostname === 'localhost' || 
      hostname === '127.0.0.1' || 
      hostname.startsWith('192.168.') || 
      hostname.startsWith('10.') || 
      hostname.startsWith('172.16.')) {
    isBlocked = true;
  }

  // Helper: Automated Bot & Headless Scraper Detection
  function isBotEnvironment() {
    try {
      if (navigator.webdriver) return true;
      if (window._phantom || window.__nightmare || window.callPhantom) return true;
      if (window.outerWidth === 0 && window.outerHeight === 0) return true;
      var ua = (navigator.userAgent || '').toLowerCase();
      if (/headlesschrome|phantomjs|puppeteer|playwright|selenium|bytespider|semrushbot|ahrefsbot|mj12bot|dotbot|petalbot|dataforseo|screaming frog|seobility|crawler|spider/i.test(ua)) {
        return true;
      }
    } catch (e) {}
    return false;
  }

  var isBot = isBotEnvironment();
  if (isBot) {
    isBlocked = true;
  }

  // 3. Expose global toggle function for 1-click UI button
  window.togglePcdeckAnalytics = function () {
    var currentlyBlocked = false;
    try {
      currentlyBlocked = (localStorage.getItem(STORAGE_KEY) === '1' || getCookie(STORAGE_KEY) === '1');
    } catch (e) {}

    if (currentlyBlocked) {
      // Re-enable
      try {
        localStorage.removeItem(STORAGE_KEY);
        localStorage.removeItem(VA_DISABLE_KEY);
        sessionStorage.removeItem(STORAGE_KEY);
      } catch (e) {}
      removeCookie(STORAGE_KEY);
      removeCookie(VA_DISABLE_KEY);
      showNotification('PCDeck Analytics: Tracking RE-ENABLED for this device.');
      updateUI(false);
    } else {
      // Block
      try {
        localStorage.setItem(STORAGE_KEY, '1');
        localStorage.setItem(VA_DISABLE_KEY, '1');
        sessionStorage.setItem(STORAGE_KEY, '1');
      } catch (e) {}
      setCookie(STORAGE_KEY, '1');
      setCookie(VA_DISABLE_KEY, '1');
      showNotification('🛡️ PCDeck Analytics: Tracking BLOCKED for this device! Vercel will ignore your visits.');
      updateUI(true);
    }
  };

  // 4. Apply restriction or initialize Vercel Analytics
  if (isBlocked) {
    // Completely disable Vercel Analytics — nullify stub and queue
    window.va = function () {};
    window.vaq = [];
    if (isBot) {
      console.info('[PCDeck] Vercel Analytics: EXCLUDED (Automated Bot / Headless Scraper Detected)');
    } else {
      console.info('[PCDeck] Vercel Analytics: EXCLUDED (Owner / Dev Visit Restriction Active)');
    }
  } else {
    // Initialize Vercel Analytics stub with beforeSend safeguard
    window.va = window.va || function () { (window.vaq = window.vaq || []).push(arguments); };
    window.va('beforeSend', function (event) {
      // Final sanity check before dispatch
      try {
        if (localStorage.getItem(STORAGE_KEY) === '1' || getCookie(STORAGE_KEY) === '1' || isBotEnvironment()) {
          return null; // Drop event completely
        }
      } catch (e) {}
      return event;
    });

    var s = document.createElement('script');
    s.defer = true;
    s.src = '/_vercel/insights/script.js';
    document.head.appendChild(s);

    // Cookieless Umami Cloud analytics for UTM campaign attribution (ep04/ep05) and free custom events
    var u = document.createElement('script');
    u.defer = true;
    u.src = 'https://cloud.umami.is/script.js';
    u.setAttribute('data-website-id', '22be537a-f895-4a22-a8d2-19681104541a');
    u.setAttribute('data-domains', 'getpcdeck.com');
    u.setAttribute('data-do-not-track', 'true');
    document.head.appendChild(u);

    function _vaEvent(name, data) {
      try {
        if (typeof window.va === 'function') {
          window.va('event', data ? { name: name, data: data } : { name: name });
        }
      } catch (e) {}
      try {
        if (window.umami && typeof window.umami.track === 'function') {
          if (data) window.umami.track(name, data);
          else window.umami.track(name);
        }
      } catch (e) {}
    }

    // Automated Custom Event Tracking for Downloads, Mobile Bridge, and Guide Navigation
    document.addEventListener('click', function (e) {
      if (isBlocked || !e.isTrusted) return;
      var el = e.target.closest('a, button');
      if (!el || typeof window.va !== 'function') return;
      var href = (el.getAttribute('href') || '').toLowerCase();
      var text = (el.textContent || '').trim().toLowerCase();
      var pagePath = window.location.pathname;
      var loc = el.id || (el.closest('section') && el.closest('section').id) || (el.closest('header') ? 'header' : (el.closest('footer') ? 'footer' : 'body'));

      // Microsoft Store & MSIX Direct Web Installer (Primary Windows Channel)
      if (href.indexOf('get.microsoft.com') !== -1 || 
          href.indexOf('apps.microsoft.com') !== -1 || 
          href.indexOf('9p4bk16lbgls') !== -1 || 
          href.indexOf('ms-windows-store:') !== -1 || 
          text.indexOf('ms store') !== -1 || 
          text.indexOf('microsoft store') !== -1) {
        _vaEvent('cta_ms_store_click', { page: pagePath, location: loc });
        _vaEvent('download_windows_msstore');
        _vaEvent('download_windows');
      // Standalone Portable .exe (Secondary Windows Channel)
      } else if (href.indexOf('pcdeck.exe') !== -1 || 
                 href.indexOf('/download/windows') !== -1 || 
                 text.indexOf('download for windows') !== -1 || 
                 text.indexOf('download pcdeck.exe') !== -1 || 
                 text.indexOf('standalone .exe') !== -1) {
        _vaEvent('cta_direct_exe_click', { page: pagePath });
        _vaEvent('download_windows_exe');
        _vaEvent('download_windows');
      // Android APK Direct Download
      } else if (href.indexOf('pcdeck.apk') !== -1 || 
                 href.indexOf('/download/android') !== -1 || 
                 text.indexOf('download apk') !== -1 || 
                 text.indexOf('download pcdeck.apk') !== -1) {
        _vaEvent('cta_apk_download_click', { page: pagePath });
        _vaEvent('download_android');
      // Linux 1-Line Installer / Script
      } else if (href.indexOf('run_linux.sh') !== -1 || 
                 href.indexOf('install.sh') !== -1 || 
                 href.indexOf('/download/linux') !== -1 || 
                 href.indexOf('/linux-install') !== -1 || 
                 text.indexOf('linux setup') !== -1 ||
                 text.indexOf('curl') !== -1 ||
                 el.id === 'dl-linux' ||
                 el.id === 'btn-copy-linux') {
        _vaEvent('cta_linux_copy_click', { page: pagePath });
        _vaEvent('download_linux');
      // Pro Lifetime Checkout
      } else if (href.indexOf('dodopayments.com') !== -1 || 
                 text.indexOf('unlock pro') !== -1 || 
                 text.indexOf('get lifetime pro') !== -1 ||
                 (href.indexOf('/pricing') !== -1 && text.indexOf('pro') !== -1)) {
        _vaEvent('cta_pro_checkout_click', { page: pagePath, plan: 'pro_lifetime' });
      // Web Remote / Zero-Install Browser Launch
      } else if (href.indexOf('/connect') !== -1 || 
                 href.indexOf('/browser-pc-remote') !== -1 || 
                 text.indexOf('web remote') !== -1) {
        _vaEvent('open_web_remote');
      // Mobile Bridge: Email Link to PC or Copy Link
      } else if (href.indexOf('mailto:') !== -1 && (href.indexOf('pcdeck') !== -1 || href.indexOf('download') !== -1)) {
        _vaEvent('mobile_bridge_email');
      } else if (text.indexOf('copy link') !== -1 || text.indexOf('copied') !== -1) {
        _vaEvent('mobile_bridge_copy');
      // Guide Documentation Reading
      } else if (el.classList.contains('guide-card') || el.closest('.guide-card')) {
        var card = el.closest('.guide-card') || el;
        var guidePath = card.getAttribute('href') || '';
        _vaEvent('guide_click', { path: guidePath });
      }
    }, true);
  }

  // Helper: Visual Toast Notification
  function showNotification(msg) {
    function inject() {
      if (!document.body) return;
      var toast = document.getElementById('pcdeck-analytics-toast');
      if (!toast) {
        toast = document.createElement('div');
        toast.id = 'pcdeck-analytics-toast';
        toast.style.cssText = 'position:fixed;top:20px;left:50%;transform:translateX(-50%);background:#12161c;color:#ffffff;border:1.5px solid #00f0ff;box-shadow:0 8px 30px rgba(0,0,0,0.5);padding:12px 22px;border-radius:999px;font-family:system-ui,-apple-system,sans-serif;font-size:13.5px;font-weight:600;z-index:999999;transition:opacity 0.3s ease, transform 0.3s ease;pointer-events:none;text-align:center;max-width:90vw;';
        document.body.appendChild(toast);
      }
      toast.textContent = msg;
      toast.style.opacity = '1';
      toast.style.transform = 'translateX(-50%) translateY(0)';
      clearTimeout(toast._timer);
      toast._timer = setTimeout(function () {
        toast.style.opacity = '0';
        toast.style.transform = 'translateX(-50%) translateY(-10px)';
      }, 4500);
    }

    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', inject);
    } else {
      inject();
    }
  }

  // Helper: Update badge text in footer if element exists
  function updateUI(blocked) {
    var btn = document.getElementById('btn-analytics-toggle');
    if (btn) {
      if (blocked) {
        btn.innerHTML = '🛡️ Analytics: <strong style="color:#10b981;">Blocked for You</strong>';
        btn.title = 'Your visits are currently IGNORED by Vercel Analytics. Click to re-enable.';
      } else {
        btn.innerHTML = '🛡️ Analytics: <span style="color:#64748b;">Active</span> (Click to Block)';
        btn.title = 'Your visits are being tracked. Click to block tracking on this device.';
      }
    }
  }

  // Bind to DOM ready for UI button
  var isOwnerBlocked = isBlocked && !isBot;
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () { updateUI(isOwnerBlocked); });
  } else {
    updateUI(isOwnerBlocked);
  }
})();
