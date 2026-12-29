const SESSION_KEY = 'demo_session';
const CACHE_KEY = 'demo_cache';

export function readSession() {
  const s = uni.getStorageSync(SESSION_KEY);
  return s && typeof s === 'object' ? s : { nickname: '未登录访客', role: 'guest' };
}

export function readCache() {
  const c = uni.getStorageSync(CACHE_KEY);
  return c && typeof c === 'object' ? c : { owner: 'none', lastFilter: 'all', savedCount: 0 };
}

export function writeCache(patch) {
  const next = Object.assign({}, readCache(), patch);
  uni.setStorageSync(CACHE_KEY, next);
  return next;
}

export default { SESSION_KEY, CACHE_KEY, readSession, readCache, writeCache };
