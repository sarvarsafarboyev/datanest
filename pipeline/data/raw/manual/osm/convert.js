// Overpass JSON -> GeoJSON (no outside libraries)
const fs = require("fs");

function props(e) {
  return Object.assign({ "@id": e.type + "/" + e.id }, e.tags || {});
}

// Join way segments into closed rings
function buildRings(ways) {
  const segs = ways.map(w => w.map(p => [p.lon, p.lat]));
  const rings = [];
  const key = p => p[0] + "," + p[1];
  while (segs.length) {
    let ring = segs.shift();
    let guard = 0;
    while (key(ring[0]) !== key(ring[ring.length - 1]) && guard++ < 10000) {
      const end = key(ring[ring.length - 1]);
      const i = segs.findIndex(s => key(s[0]) === end || key(s[s.length - 1]) === end);
      if (i < 0) break;
      let s = segs.splice(i, 1)[0];
      if (key(s[0]) !== end) s = s.slice().reverse();
      ring = ring.concat(s.slice(1));
    }
    if (key(ring[0]) !== key(ring[ring.length - 1])) ring.push(ring[0]);
    if (ring.length >= 4) rings.push(ring);
  }
  return rings;
}

function pointInRing(pt, ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if ((yi > pt[1]) !== (yj > pt[1]) && pt[0] < ((xj - xi) * (pt[1] - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

function convert(raw) {
  const features = [];
  for (const e of raw.elements) {
    if (e.type === "node") {
      features.push({ type: "Feature", id: "node/" + e.id, properties: props(e), geometry: { type: "Point", coordinates: [e.lon, e.lat] } });
    } else if (e.center) {
      features.push({ type: "Feature", id: e.type + "/" + e.id, properties: props(e), geometry: { type: "Point", coordinates: [e.center.lon, e.center.lat] } });
    } else if (e.type === "way" && e.geometry) {
      const c = e.geometry.map(p => [p.lon, p.lat]);
      const closed = c.length > 3 && c[0][0] === c[c.length - 1][0] && c[0][1] === c[c.length - 1][1];
      features.push({ type: "Feature", id: "way/" + e.id, properties: props(e), geometry: closed ? { type: "Polygon", coordinates: [c] } : { type: "LineString", coordinates: c } });
    } else if (e.type === "relation" && e.members) {
      const ways = r => e.members.filter(m => m.type === "way" && m.geometry && (m.role || "outer") === r).map(m => m.geometry);
      const outers = buildRings(ways("outer"));
      const inners = buildRings(ways("inner"));
      if (!outers.length) continue;
      const polys = outers.map(o => [o]);
      for (const inn of inners) {
        const p = polys.find(poly => pointInRing(inn[0], poly[0]));
        if (p) p.push(inn);
      }
      const geometry = polys.length === 1 ? { type: "Polygon", coordinates: polys[0] } : { type: "MultiPolygon", coordinates: polys };
      features.push({ type: "Feature", id: "relation/" + e.id, properties: props(e), geometry });
    }
  }
  return { type: "FeatureCollection", features };
}

const [, , input, output] = process.argv;
const geo = convert(JSON.parse(fs.readFileSync(input, "utf8")));
fs.writeFileSync(output, JSON.stringify(geo));
console.log(output + ": " + geo.features.length + " features");
