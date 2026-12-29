const SESSION_KEY = 'demo_session';
const CACHE_KEY = 'demo_cache';

function readSession() {
  const s = wx.getStorageSync(SESSION_KEY);
  return s && typeof s === 'object' ? s : { nickname: '未登录访客', role: 'guest' };
}

function readCache() {
  const c = wx.getStorageSync(CACHE_KEY);
  return c && typeof c === 'object' ? c : { owner: 'none', lastFilter: 'all', savedCount: 0 };
}

function writeCache(patch) {
  const next = Object.assign({}, readCache(), patch);
  wx.setStorageSync(CACHE_KEY, next);
  return next;
}

module.exports = { SESSION_KEY, CACHE_KEY, readSession, readCache, writeCache };
