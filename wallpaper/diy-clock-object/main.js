/* A desktop wallpaper that draws the time as a JavaScript object, and adds an
   `indoor` block with the readings of the DIY ESP32 clock. Plain ES2017. */
(function () {
  'use strict';

  var THEMES = {
    'jb-dark':   { bg: '#1e1f22', fg: '#bcbec4', kw: '#cf8e6d', num: '#2aacb8', str: '#6aab73', key: '#bcbec4', punct: '#bcbec4', cmt: '#7a7e85' },
    'dracula':   { bg: '#282a36', fg: '#f8f8f2', kw: '#ff79c6', num: '#bd93f9', str: '#f1fa8c', key: '#8be9fd', punct: '#f8f8f2', cmt: '#6272a4' },
    'one-dark':  { bg: '#282c34', fg: '#abb2bf', kw: '#c678dd', num: '#d19a66', str: '#98c379', key: '#e06c75', punct: '#abb2bf', cmt: '#5c6370' },
    'mocha':     { bg: '#1e1e2e', fg: '#cdd6f4', kw: '#cba6f7', num: '#fab387', str: '#a6e3a1', key: '#89b4fa', punct: '#9399b2', cmt: '#6c7086' },
    'synthwave': { bg: '#262335', fg: '#ffffff', kw: '#fede5d', num: '#f97e72', str: '#ff8b39', key: '#36f9f6', punct: '#ffffff', cmt: '#848bbd' },
    'terminal':  { bg: '#0b0f0b', fg: '#8fd68f', kw: '#c8ff6a', num: '#6affb0', str: '#e6ff9a', key: '#8fd68f', punct: '#5f9f5f', cmt: '#3f6f3f' },
    'light':     { bg: '#ffffff', fg: '#080808', kw: '#0033b3', num: '#1750eb', str: '#067d17', key: '#871094', punct: '#080808', cmt: '#8c8c8c' }
  };
  var MONTHS = {
    en: ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'],
    uk: ['січень', 'лютий', 'березень', 'квітень', 'травень', 'червень', 'липень', 'серпень', 'вересень', 'жовтень', 'листопад', 'грудень']
  };
  var WEEKDAYS = {
    en: ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'],
    uk: ['неділя', 'понеділок', 'вівторок', 'середа', 'четвер', "п'ятниця", 'субота']
  };
  var FAMILIES = {
    'default': '"JetBrains Mono", Consolas, "Liberation Mono", "DejaVu Sans Mono", monospace',
    'consolas': 'Consolas, "Liberation Mono", monospace',
    'courier': '"Courier New", "Liberation Mono", monospace',
    'jetbrains': '"JetBrains Mono", monospace',
    'hack': '"Hack NFM", Hack, monospace',
    'iosevka': 'Iosevka, monospace'
  };

  var settings = {
    theme: 'jb-dark', fontSize: 48, family: 'default', language: 'en',
    use12h: false, leadingZero: false, useConst: false, comments: true, caret: true,
    posX: 'center', posY: 'center',
    feedUrl: 'http://diyclock.local/api/public', feedEvery: 10,
    show: { hour: true, minute: true, second: true, period: true, day: true, weekday: false, month: true,
            year: true, timezone: false, unix: false, indoor: true, temperature: true, humidity: true,
            pressure: true, brightness: false }
  };
  var feed = { state: 'wait', data: null };
  var timer = null;

  // ?theme=dracula&lang=uk&feed=... also work in an ordinary browser (for testing)
  (function readQuery() {
    var q = {};
    location.search.replace(/^\?/, '').split('&').forEach(function (pair) {
      var kv = pair.split('=');
      if (kv[0]) { q[kv[0]] = decodeURIComponent(kv.slice(1).join('=')); }
    });
    if (q.theme && THEMES[q.theme]) { settings.theme = q.theme; }
    if (q.lang && MONTHS[q.lang]) { settings.language = q.lang; }
    if (q.feed !== undefined) { settings.feedUrl = q.feed; }
  })();

  // ---------------------------------------------------------------- drawing
  function span(cls, text) { return { cls: cls, text: text }; }
  function pad(n) { return (n < 10 ? '0' : '') + n; }

  function numberOrString(value, wide) {
    if (settings.leadingZero && wide) { return span('str', '"' + pad(value) + '"'); }
    return span('num', String(value));
  }

  function timeEntries(now) {
    var s = settings, sh = s.show, e = [];
    var hours = now.getHours();
    if (sh.hour) { e.push({ key: 'hour', value: numberOrString(s.use12h ? (hours % 12 || 12) : hours, true) }); }
    if (sh.minute) { e.push({ key: 'minute', value: numberOrString(now.getMinutes(), true) }); }
    if (sh.second) { e.push({ key: 'second', value: numberOrString(now.getSeconds(), true) }); }
    if (sh.period && s.use12h) { e.push({ key: 'period', value: span('str', '"' + (hours < 12 ? 'AM' : 'PM') + '"') }); }
    if (sh.day) { e.push({ key: 'day', value: numberOrString(now.getDate(), true) }); }
    if (sh.weekday) { e.push({ key: 'weekday', value: span('str', '"' + WEEKDAYS[s.language][now.getDay()] + '"') }); }
    if (sh.month) { e.push({ key: 'month', value: span('str', '"' + MONTHS[s.language][now.getMonth()] + '"') }); }
    if (sh.year) { e.push({ key: 'year', value: span('num', String(now.getFullYear())) }); }
    if (sh.timezone) {
      var zone = 'local';
      try { zone = Intl.DateTimeFormat().resolvedOptions().timeZone || zone; } catch (err) { /* old engine */ }
      e.push({ key: 'timezone', value: span('str', '"' + zone + '"') });
    }
    if (sh.unix) { e.push({ key: 'unix', value: span('num', String(Math.floor(now.getTime() / 1000))) }); }
    return e;
  }

  function indoorEntry() {
    var s = settings, sh = s.show;
    if (!sh.indoor) { return null; }
    var d = feed.data;
    if (feed.state !== 'online' || !d) {
      var note = feed.state === 'wait' ? 'connecting to the clock' : 'the clock is offline';
      return { key: 'indoor', value: span('kw', 'null'), comment: note };
    }
    var items = [];
    if (sh.temperature && typeof d.temperature === 'number') {
      items.push({ key: 'temperature', value: span('num', d.temperature.toFixed(1)), comment: '°C' });
    }
    if (sh.humidity && typeof d.humidity === 'number') {
      items.push({ key: 'humidity', value: span('num', String(Math.round(d.humidity))), comment: '%' });
    }
    if (sh.pressure && typeof d.pressure === 'number') {
      items.push({ key: 'pressure', value: span('num', String(Math.round(d.pressure))), comment: 'mmHg' });
    }
    if (sh.brightness && typeof d.brightness === 'number') {
      items.push({ key: 'brightness', value: span('num', String(d.brightness)), comment: 'level 0..6' });
    }
    if (!items.length) { return null; }
    return { key: 'indoor', children: items };
  }

  function lines() {
    var out = [];
    function add(indent, parts) { out.push({ indent: indent, parts: parts }); }
    function comment(text) { return settings.comments && text ? [span('punct', ' '), span('cmt', '// ' + text)] : []; }

    var entries = timeEntries(new Date());
    var indoor = indoorEntry();
    if (indoor) { entries.push(indoor); }

    add(0, [span('kw', settings.useConst ? 'const' : 'let'), span('id', ' clock '), span('punct', '= {')]);
    entries.forEach(function (entry, i) {
      var comma = i < entries.length - 1 ? ',' : '';
      if (entry.children) {
        add(1, [span('key', entry.key), span('punct', ': {')]);
        entry.children.forEach(function (child, k) {
          var c = k < entry.children.length - 1 ? ',' : '';
          add(2, [span('key', child.key), span('punct', ': '), child.value, span('punct', c)].concat(comment(child.comment)));
        });
        add(1, [span('punct', '}' + comma)]);
      } else {
        add(1, [span('key', entry.key), span('punct', ': '), entry.value, span('punct', comma)].concat(comment(entry.comment)));
      }
    });
    add(0, [span('punct', '};')]);
    return out;
  }

  function render() {
    var box = document.getElementById('code');
    while (box.firstChild) { box.removeChild(box.firstChild); }
    var all = lines();
    all.forEach(function (ln, index) {
      var row = document.createElement('div');
      row.className = 'line';
      var indent = '';
      for (var i = 0; i < ln.indent; i++) { indent += '    '; }
      row.appendChild(document.createTextNode(indent));
      ln.parts.forEach(function (p) {
        var el = document.createElement('span');
        el.className = p.cls;
        el.textContent = p.text;
        row.appendChild(el);
      });
      if (settings.caret && index === all.length - 1) {
        var caret = document.createElement('span');
        caret.className = 'caret';
        row.appendChild(caret);
      }
      box.appendChild(row);
    });
  }

  function applyStyle() {
    var t = THEMES[settings.theme] || THEMES['jb-dark'], root = document.documentElement.style;
    root.setProperty('--bg', t.bg); root.setProperty('--fg', t.fg); root.setProperty('--kw', t.kw);
    root.setProperty('--num', t.num); root.setProperty('--str', t.str); root.setProperty('--key', t.key);
    root.setProperty('--punct', t.punct); root.setProperty('--cmt', t.cmt); root.setProperty('--id', t.fg);
    root.setProperty('--size', settings.fontSize + 'px');
    root.setProperty('--family', FAMILIES[settings.family] || FAMILIES['default']);
    document.body.className = 'x-' + settings.posX + ' y-' + settings.posY;
  }

  // ------------------------------------------------------------------- data
  function poll() {
    if (!settings.feedUrl) { feed.state = 'off'; render(); return; }
    var controller = typeof AbortController === 'function' ? new AbortController() : null;
    var guard = setTimeout(function () { if (controller) { controller.abort(); } }, 4000);
    var options = { cache: 'no-store' };
    if (controller) { options.signal = controller.signal; }
    fetch(settings.feedUrl, options)
      .then(function (r) { return r.json(); })
      .then(function (d) { clearTimeout(guard); feed.data = d; feed.state = d && d.online ? 'online' : 'offline'; render(); })
      .catch(function () { clearTimeout(guard); feed.state = 'offline'; render(); });
  }

  function restartPolling() {
    if (timer) { clearInterval(timer); }
    poll();
    timer = setInterval(poll, Math.max(2, settings.feedEvery) * 1000);
  }

  // ---------------------------------------------- Wallpaper Engine settings
  window.wallpaperPropertyListener = {
    applyUserProperties: function (p) {
      function has(name) { return p[name] !== undefined && p[name] !== null; }
      var before = settings.feedUrl + '|' + settings.feedEvery;
      if (has('ui_theme')) { settings.theme = p.ui_theme.value; }
      if (has('ui_font_size')) { settings.fontSize = Number(p.ui_font_size.value) || 48; }
      if (has('ui_font_family')) { settings.family = p.ui_font_family.value; }
      if (has('ui_language')) { settings.language = p.ui_language.value; }
      if (has('ui_use_12h')) { settings.use12h = !!p.ui_use_12h.value; }
      if (has('ui_leading_zero')) { settings.leadingZero = !!p.ui_leading_zero.value; }
      if (has('ui_use_const')) { settings.useConst = !!p.ui_use_const.value; }
      if (has('ui_comments')) { settings.comments = !!p.ui_comments.value; }
      if (has('ui_caret')) { settings.caret = !!p.ui_caret.value; }
      if (has('ui_pos_x')) { settings.posX = p.ui_pos_x.value; }
      if (has('ui_pos_y')) { settings.posY = p.ui_pos_y.value; }
      if (has('ui_feed_url')) { settings.feedUrl = String(p.ui_feed_url.value || '').trim(); }
      if (has('ui_feed_every')) { settings.feedEvery = Number(p.ui_feed_every.value) || 10; }
      ['hour', 'minute', 'second', 'period', 'day', 'weekday', 'month', 'year', 'timezone', 'unix',
       'indoor', 'temperature', 'humidity', 'pressure', 'brightness'].forEach(function (name) {
        if (has('ui_show_' + name)) { settings.show[name] = !!p['ui_show_' + name].value; }
      });
      applyStyle();
      render();
      if (before !== settings.feedUrl + '|' + settings.feedEvery) { restartPolling(); }
    }
  };

  applyStyle();
  render();
  restartPolling();
  setInterval(render, 1000);
})();
