// Service area (Punjab). Fetched once from /api/region; used to lock the map and check fields on the client.
let cache = null
export function getRegion() {
  cache ??= fetch('/api/region').then((r) => r.json())
  return cache
}

function inRing(lon, lat, ring) {
  let inside = false
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i]
    const [xj, yj] = ring[j]
    if ((yi > lat) !== (yj > lat) && lon < ((xj - xi) * (lat - yi)) / (yj - yi) + xi) inside = !inside
  }
  return inside
}

/** Point-in-polygon for a GeoJSON Polygon / MultiPolygon geometry (holes respected). */
export function contains(geometry, lon, lat) {
  const polys = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates
  return polys.some(([outer, ...holes]) => inRing(lon, lat, outer) && !holes.some((h) => inRing(lon, lat, h)))
}

/** Dark mask over everything outside the region (world polygon with the region as holes). */
export function maskFeature(geometry) {
  const polys = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates
  const world = [[-180, -85], [180, -85], [180, 85], [-180, 85], [-180, -85]]
  return { type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: [world, ...polys.map((p) => p[0])] } }
}
