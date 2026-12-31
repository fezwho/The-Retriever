export interface Stop {
  lat: number;
  lng: number;
}

/** Straight-line distance over the globe, in kilometres. */
// The haversine formula is accurate enough for a progress bar.
export function distance(a: Stop, b: Stop): number {
  const rad = (d: number) => (d * Math.PI) / 180;
  const h =
    Math.sin(rad(b.lat - a.lat) / 2) ** 2 +
    Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(rad(b.lng - a.lng) / 2) ** 2;
  return 2 * EARTH_RADIUS_KM * Math.asin(Math.sqrt(h));
}

const EARTH_RADIUS_KM = 6371;
