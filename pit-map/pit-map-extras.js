/* Offline satellite imagery (MBTiles) and GPS for the pit map. */
(function () {
  'use strict';

  const { map, addPitAt } = window.pitMap;
  const $ = id => document.getElementById(id);
  const LARGE_FILE_MB = 700;
  const GPS_ZOOM = 18;

  // ---- MBTiles (raster) ----
  let sqlPromise = null;
  let imageryLayer = null;
  let imageryDb = null;

  function loadSql() {
    if (!sqlPromise) {
      const bin = Uint8Array.from(atob(window.SQL_WASM_B64), c => c.charCodeAt(0));
      sqlPromise = window.initSqlJs({ wasmBinary: bin });
    }
    return sqlPromise;
  }

  function readMetadata(db) {
    const meta = {};
    const res = db.exec('SELECT name, value FROM metadata');
    if (res.length) res[0].values.forEach(([k, v]) => { meta[k] = v; });
    if (meta.minzoom === undefined || meta.maxzoom === undefined) {
      const z = db.exec('SELECT MIN(zoom_level), MAX(zoom_level) FROM tiles');
      if (z.length) [meta.minzoom, meta.maxzoom] = z[0].values[0];
    }
    return meta;
  }

  function mimeOf(bytes) {
    if (bytes[0] === 0x89 && bytes[1] === 0x50) return 'image/png';
    if (bytes[0] === 0xff && bytes[1] === 0xd8) return 'image/jpeg';
    if (bytes[0] === 0x52 && bytes[1] === 0x49) return 'image/webp';
    return 'application/octet-stream';
  }

  const MbTilesLayer = L.GridLayer.extend({
    initialize(db, options) {
      this._db = db;
      this._stmt = db.prepare('SELECT tile_data FROM tiles WHERE zoom_level=? AND tile_column=? AND tile_row=?');
      L.GridLayer.prototype.initialize.call(this, options);
    },
    createTile(coords, done) {
      const img = document.createElement('img');
      img.alt = '';
      const row = Math.pow(2, coords.z) - 1 - coords.y; // MBTiles uses TMS rows
      this._stmt.bind([coords.z, coords.x, row]);
      const found = this._stmt.step();
      const data = found ? this._stmt.get()[0] : null;
      this._stmt.reset();
      if (!data) {
        setTimeout(() => done(null, img), 0);
        return img;
      }
      const url = URL.createObjectURL(new Blob([data], { type: mimeOf(data) }));
      img.onload = () => { URL.revokeObjectURL(url); done(null, img); };
      img.onerror = () => { URL.revokeObjectURL(url); done(new Error('bad tile'), img); };
      img.src = url;
      return img;
    }
  });

  function closeImagery() {
    if (imageryLayer) map.removeLayer(imageryLayer);
    if (imageryDb) imageryDb.close();
    imageryLayer = null;
    imageryDb = null;
  }

  async function openMbTiles(file) {
    const sizeMb = file.size / 1048576;
    if (sizeMb > LARGE_FILE_MB && !confirm('الملف كبير (' + Math.round(sizeMb) + ' MB) وقد يبطئ الجهاز. متابعة؟')) return;
    const status = $('imageryStatus');
    status.textContent = 'جاري التحميل...';
    try {
      const [SQL, buf] = await Promise.all([loadSql(), file.arrayBuffer()]);
      closeImagery();
      imageryDb = new SQL.Database(new Uint8Array(buf));
      const meta = readMetadata(imageryDb);
      const minZoom = parseInt(meta.minzoom, 10) || 0;
      const maxNative = parseInt(meta.maxzoom, 10) || 18;
      imageryLayer = new MbTilesLayer(imageryDb, { minZoom: 0, maxZoom: 22, minNativeZoom: minZoom, maxNativeZoom: maxNative });
      imageryLayer.addTo(map).bringToBack();
      if (meta.bounds) {
        const [w, s, e, n] = String(meta.bounds).split(',').map(Number);
        if ([w, s, e, n].every(Number.isFinite)) map.fitBounds([[s, w], [n, e]]);
      }
      status.textContent = (meta.name || file.name) + ' | تكبير ' + minZoom + '–' + maxNative;
    } catch (err) {
      console.error('MBTiles load failed', err);
      closeImagery();
      status.textContent = 'فشل فتح الملف: ' + err.message;
    }
  }

  $('imageryFile').onchange = e => {
    const file = e.target.files[0];
    if (file) openMbTiles(file);
  };

  // ---- GPS ----
  let gpsMarker = null;
  let gpsCircle = null;
  let lastFix = null;

  map.on('locationfound', e => {
    lastFix = e;
    if (!gpsMarker) {
      gpsCircle = L.circle(e.latlng, { radius: e.accuracy, color: '#1e88e5', weight: 1, fillOpacity: 0.1, interactive: false }).addTo(map);
      gpsMarker = L.circleMarker(e.latlng, { radius: 8, color: '#fff', weight: 3, fillColor: '#1e88e5', fillOpacity: 1, interactive: false }).addTo(map);
      map.setView(e.latlng, Math.max(map.getZoom(), GPS_ZOOM));
    } else {
      gpsMarker.setLatLng(e.latlng);
      gpsCircle.setLatLng(e.latlng).setRadius(e.accuracy);
    }
    $('gpsStatus').textContent = 'الدقة: ±' + Math.round(e.accuracy) + ' م';
  });

  map.on('locationerror', e => {
    $('gpsStatus').textContent = 'تعذر تحديد الموقع: ' + e.message;
  });

  $('gpsBtn').onclick = () => {
    $('gpsStatus').textContent = 'جاري البحث عن GPS...';
    map.locate({ watch: true, enableHighAccuracy: true, setView: false, maximumAge: 5000 });
  };

  $('gpsAddBtn').onclick = () => {
    if (!lastFix) return alert('شغّل GPS أولاً وانتظر تحديد الموقع');
    const pit = addPitAt(lastFix.latlng);
    window.pitMap.openPopup(pit.num);
  };
})();
