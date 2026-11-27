const COLOR_COUNT = 10;

function hashUrl(url) {
  let hash = 0;
  for (let i = 0; i < url.length; i++) {
    hash = (hash * 31 + url.charCodeAt(i)) >>> 0;
  }
  return hash;
}

// Fallback: hash-based color when no global map is available.
export function getSourceColorClass(url) {
  if (!url) return '';
  return `color-${(hashUrl(url) % COLOR_COUNT) + 1}`;
}

// Build a Map<url, { number, colorClass }> from an ordered sourceContentUrls array.
// number and colorClass are position-based so they stay consistent across components.
export function buildSourceUrlMap(sourceContentUrls = []) {
  const map = new Map();
  sourceContentUrls.forEach(({ url }, i) => {
    map.set(url, {
      number: i + 1,
      colorClass: `color-${(i % COLOR_COUNT) + 1}`,
    });
  });
  return map;
}

const SOURCE_HUE_COUNT = 8;
const SOURCE_HUE_SEED = 7;

// Protocol, `www.` and trailing slashes do not change which source a link is.
export function sourceKey(url) {
  return url.replace(/^https?:\/\/(www\.)?/, '').replace(/\/+$/, '');
}

// The same source gets the same hue on every page, whatever its position in the list.
export function sourceHue(url) {
  let hash = SOURCE_HUE_SEED;
  for (const char of sourceKey(url)) {
    hash = (hash * 31 + char.charCodeAt(0)) >>> 0;
  }
  return (hash % SOURCE_HUE_COUNT) * (360 / SOURCE_HUE_COUNT);
}
