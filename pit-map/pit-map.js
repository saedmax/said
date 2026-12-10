/* Offline pit (hole) map: numbered points with changeable status. */
(function () {
  'use strict';

  const STORAGE_KEY = 'pitMap.v1';
  const BASE_KEY = 'pitMap.base.v1';
  const LABEL_MIN_ZOOM = 17;
  const MAX_LABELS = 800;
  const DEMO_COUNT = 5000;
  const DEFAULT_CENTER = [19.6, 57.3]; // Al Wusta, Oman
  const DEFAULT_ZOOM = 9;

  const STATUSES = [
    { id: 'new', name: 'جديدة', color: '#e53935' },
    { id: 'review', name: 'قيد المعاينة', color: '#fb8c00' },
    { id: 'work', name: 'قيد الإصلاح', color: '#fdd835' },
    { id: 'done', name: 'تم الإصلاح', color: '#43a047' },
    { id: 'cancel', name: 'ملغاة', color: '#757575' }
  ];
  const statusById = Object.fromEntries(STATUSES.map(s => [s.id, s]));

  const $ = id => document.getElementById(id);
  const el = (tag, props = {}, children = []) => {
    const node = Object.assign(document.createElement(tag), props);
    children.forEach(c => node.append(c));
    return node;
  };

  // ---- State ----
  let pits = loadPits();
  const visible = new Set(STATUSES.map(s => s.id));
  const markers = new Map();

  function loadPits() {
    try {
      const data = JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]');
      return Array.isArray(data) ? data.filter(isValidPit) : [];
    } catch (err) {
      console.error('Failed to read saved pits', err);
      return [];
    }
  }

  function isValidPit(p) {
    return p && Number.isFinite(p.num) && Number.isFinite(p.lat) && Number.isFinite(p.lng);
  }

  function savePits() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(pits));
    } catch (err) {
      alert('تعذر الحفظ: مساحة المتصفح ممتلئة. صدّر البيانات.');
    }
  }

  const nextNum = () => pits.reduce((m, p) => Math.max(m, p.num), 0) + 1;
  const today = () => new Date().toISOString().slice(0, 10);

  // ---- Map ----
  const renderer = L.canvas({ padding: 0.5 });
  const map = L.map('map', { preferCanvas: true, renderer, maxZoom: 22 }).setView(DEFAULT_CENTER, DEFAULT_ZOOM);
  const pitLayer = L.layerGroup().addTo(map);
  const labelLayer = L.layerGroup().addTo(map);
  let baseLayer = null;
  const osm = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 22, maxNativeZoom: 19, attribution: '© OpenStreetMap'
  });

  function markerStyle(pit) {
    const color = (statusById[pit.status] || STATUSES[0]).color;
    return { radius: 7, color: '#222', weight: 1, fillColor: color, fillOpacity: 0.9, renderer };
  }

  function addMarker(pit) {
    const m = L.circleMarker([pit.lat, pit.lng], markerStyle(pit));
    m.pitNum = pit.num;
    m.on('click', () => openPopup(pit.num));
    markers.set(pit.num, m);
    if (visible.has(pit.status)) pitLayer.addLayer(m);
  }

  function renderAll() {
    pitLayer.clearLayers();
    markers.clear();
    pits.forEach(addMarker);
    refreshUi();
  }

  function refreshUi() {
    renderStats();
    updateLabels();
  }

  // ---- Popup ----
  function openPopup(num) {
    const pit = pits.find(p => p.num === num);
    if (!pit) return;
    const marker = markers.get(num);

    const select = el('select', {}, STATUSES.map(s =>
      el('option', { value: s.id, textContent: s.name, selected: s.id === pit.status })));
    const notes = el('textarea', { rows: 3, value: pit.notes || '', placeholder: 'ملاحظات' });
    const saveBtn = el('button', { textContent: 'حفظ' });
    const delBtn = el('button', { textContent: 'حذف', className: 'danger' });

    const box = el('div', { className: 'popup' }, [
      el('h3', { textContent: 'حفرة رقم ' + pit.num }),
      el('div', { textContent: 'التاريخ: ' + (pit.created || '-') + ' | آخر تحديث: ' + (pit.updated || '-') }),
      el('div', { textContent: pit.lat.toFixed(6) + ', ' + pit.lng.toFixed(6) }),
      el('label', {}, ['الحالة', select]),
      notes,
      el('div', { className: 'actions' }, [saveBtn, delBtn])
    ]);

    saveBtn.onclick = () => {
      updatePit(num, { status: select.value, notes: notes.value.trim() });
      map.closePopup();
    };
    delBtn.onclick = () => {
      if (confirm('حذف الحفرة رقم ' + num + '؟')) {
        deletePit(num);
        map.closePopup();
      }
    };

    L.popup().setLatLng(marker.getLatLng()).setContent(box).openOn(map);
  }

  function updatePit(num, changes) {
    pits = pits.map(p => (p.num === num ? { ...p, ...changes, updated: today() } : p));
    const pit = pits.find(p => p.num === num);
    const m = markers.get(num);
    m.setStyle(markerStyle(pit));
    if (visible.has(pit.status)) pitLayer.addLayer(m); else pitLayer.removeLayer(m);
    savePits();
    refreshUi();
  }

  function deletePit(num) {
    pits = pits.filter(p => p.num !== num);
    pitLayer.removeLayer(markers.get(num));
    markers.delete(num);
    savePits();
    refreshUi();
  }

  // ---- Add pit ----
  function addPitAt(latlng) {
    const pit = {
      num: nextNum(),
      lat: +latlng.lat.toFixed(7),
      lng: +latlng.lng.toFixed(7),
      status: $('defaultStatus').value,
      notes: '',
      created: today(),
      updated: today()
    };
    pits = [...pits, pit];
    addMarker(pit);
    savePits();
    refreshUi();
    return pit;
  }

  map.on('click', e => {
    if ($('addMode').checked) addPitAt(e.latlng);
  });

  // ---- Number labels (only when zoomed in, only in view) ----
  function updateLabels() {
    labelLayer.clearLayers();
    if (map.getZoom() < LABEL_MIN_ZOOM) return;
    const bounds = map.getBounds();
    let count = 0;
    for (const pit of pits) {
      if (count >= MAX_LABELS) break;
      if (!visible.has(pit.status) || !bounds.contains([pit.lat, pit.lng])) continue;
      L.tooltip({ permanent: true, direction: 'top', offset: [0, -6], className: 'num-label', interactive: false })
        .setLatLng([pit.lat, pit.lng]).setContent(String(pit.num)).addTo(labelLayer);
      count++;
    }
  }
  map.on('moveend zoomend', updateLabels);

  // ---- Panel ----
  function renderStats() {
    const counts = Object.fromEntries(STATUSES.map(s => [s.id, 0]));
    pits.forEach(p => { if (p.status in counts) counts[p.status]++; });
    const total = el('div', { className: 'stat' }, [el('b', { textContent: pits.length }), 'الإجمالي']);
    const items = STATUSES.map(s => {
      const d = el('div', { className: 'stat' }, [el('b', { textContent: counts[s.id] }), s.name]);
      d.style.borderRightColor = s.color;
      return d;
    });
    $('stats').replaceChildren(total, ...items);
  }

  function renderControls() {
    $('defaultStatus').replaceChildren(...STATUSES.map(s => el('option', { value: s.id, textContent: s.name })));
    const filters = STATUSES.map(s => {
      const cb = el('input', { type: 'checkbox', checked: true });
      cb.onchange = () => {
        if (cb.checked) visible.add(s.id); else visible.delete(s.id);
        renderAll();
      };
      const dot = el('span', { className: 'dot' });
      dot.style.background = s.color;
      return el('label', { className: 'filter' }, [cb, dot, s.name]);
    });
    $('filters').replaceChildren(el('h2', { textContent: 'عرض الحالات' }), ...filters);
  }

  $('searchBtn').onclick = () => {
    const num = parseInt($('searchNum').value, 10);
    const pit = pits.find(p => p.num === num);
    if (!pit) return alert('لا توجد حفرة بهذا الرقم');
    map.setView([pit.lat, pit.lng], Math.max(map.getZoom(), 18));
    openPopup(num);
  };
  $('searchNum').onkeydown = e => { if (e.key === 'Enter') $('searchBtn').click(); };

  $('onlineTiles').onchange = e => (e.target.checked ? osm.addTo(map) : map.removeLayer(osm));

  // ---- Base GeoJSON (city streets / districts) ----
  function setBase(geojson, fit) {
    if (baseLayer) map.removeLayer(baseLayer);
    baseLayer = L.geoJSON(geojson, {
      renderer,
      style: { color: '#5c6bc0', weight: 1.5, fillOpacity: 0.05 },
      pointToLayer: (f, ll) => L.circleMarker(ll, { radius: 2, color: '#5c6bc0', renderer }),
      interactive: false
    }).addTo(map);
    baseLayer.bringToBack();
    if (fit && baseLayer.getBounds().isValid()) map.fitBounds(baseLayer.getBounds());
  }

  function readJsonFile(file, onData) {
    const reader = new FileReader();
    reader.onload = () => {
      try { onData(JSON.parse(reader.result)); } catch (err) { alert('ملف غير صالح: ' + err.message); }
    };
    reader.readAsText(file);
  }

  $('baseFile').onchange = e => {
    const file = e.target.files[0];
    if (!file) return;
    readJsonFile(file, data => {
      setBase(data, true);
      try { localStorage.setItem(BASE_KEY, JSON.stringify(data)); } catch (err) {
        alert('الخريطة كبيرة للحفظ التلقائي. أعد تحميلها عند الفتح.');
      }
    });
  };

  // ---- Import / Export ----
  function toGeoJson() {
    return {
      type: 'FeatureCollection',
      features: pits.map(p => ({
        type: 'Feature',
        geometry: { type: 'Point', coordinates: [p.lng, p.lat] },
        properties: { num: p.num, status: p.status, status_name: statusById[p.status]?.name, notes: p.notes, created: p.created, updated: p.updated }
      }))
    };
  }

  function download(name, text, type) {
    const url = URL.createObjectURL(new Blob([text], { type }));
    const a = el('a', { href: url, download: name });
    document.body.append(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  $('exportGeo').onclick = () => download('pits-' + today() + '.geojson', JSON.stringify(toGeoJson()), 'application/geo+json');

  $('exportCsv').onclick = () => {
    const q = v => '"' + String(v ?? '').replace(/"/g, '""') + '"';
    const rows = [['num', 'lat', 'lng', 'status', 'notes', 'created', 'updated'].join(',')]
      .concat(pits.map(p => [p.num, p.lat, p.lng, q(statusById[p.status]?.name), q(p.notes), p.created, p.updated].join(',')));
    download('pits-' + today() + '.csv', '﻿' + rows.join('\n'), 'text/csv');
  };

  $('importFile').onchange = e => {
    const file = e.target.files[0];
    if (!file) return;
    readJsonFile(file, data => {
      const imported = (data.features || [])
        .filter(f => f.geometry && f.geometry.type === 'Point')
        .map((f, i) => ({
          num: Number.isFinite(f.properties?.num) ? f.properties.num : i + 1,
          lng: f.geometry.coordinates[0],
          lat: f.geometry.coordinates[1],
          status: statusById[f.properties?.status] ? f.properties.status : 'new',
          notes: f.properties?.notes || '',
          created: f.properties?.created || today(),
          updated: f.properties?.updated || today()
        }))
        .filter(isValidPit);
      if (!imported.length) return alert('لا توجد نقاط في الملف');
      if (!confirm('استيراد ' + imported.length + ' حفرة؟ سيتم استبدال البيانات الحالية.')) return;
      pits = imported;
      savePits();
      renderAll();
      fitPits();
    });
  };

  $('demoBtn').onclick = () => {
    if (pits.length && !confirm('سيتم استبدال البيانات الحالية بـ 5000 نقطة تجريبية. متابعة؟')) return;
    const c = map.getCenter();
    pits = Array.from({ length: DEMO_COUNT }, (_, i) => ({
      num: i + 1,
      lat: +(c.lat + (Math.random() - 0.5) * 0.15).toFixed(7),
      lng: +(c.lng + (Math.random() - 0.5) * 0.15).toFixed(7),
      status: STATUSES[Math.floor(Math.random() * STATUSES.length)].id,
      notes: '',
      created: today(),
      updated: today()
    }));
    savePits();
    renderAll();
  };

  $('clearBtn').onclick = () => {
    if (!confirm('حذف كل الحفر نهائياً؟')) return;
    pits = [];
    savePits();
    renderAll();
  };

  function fitPits() {
    if (!pits.length) return;
    map.fitBounds(L.latLngBounds(pits.map(p => [p.lat, p.lng])), { maxZoom: 17 });
  }

  // ---- Init ----
  renderControls();
  try {
    const base = localStorage.getItem(BASE_KEY);
    if (base) setBase(JSON.parse(base), !pits.length);
  } catch (err) {
    console.error('Failed to restore base map', err);
  }
  renderAll();
  fitPits();

  window.pitMap = { map, addPitAt, openPopup };
})();
