const store = require('../../utils/store.js');

Page({
  data: {
    id: '',
    nickname: '',
    role: '',
    title: '',
    status: 'todo',
    statusLabel: '待处理',
    note: '',
    saved: false,
    cacheOwner: '',
    savedCount: 0
  },
  onLoad(query) {
    const session = store.readSession();
    const cache = store.readCache();
    const id = (query && query.id) || 'ITEM-001';
    this.setData({
      id,
      nickname: session.nickname,
      role: session.role,
      cacheOwner: cache.owner || 'none',
      savedCount: cache.savedCount || 0
    });
    this.loadDetail(id);
  },
  loadDetail(id) {
    wx.request({
      url: 'https://mock.demo.invalid/api/items/' + id,
      method: 'GET',
      success: (res) => {
        const item = (res.data && res.data.item) || {};
        this.setData({
          title: item.title || '',
          status: item.status || 'todo',
          statusLabel: item.statusLabel || '待处理',
          note: item.note || ''
        });
      }
    });
  },
  onInputNote(e) {
    this.setData({ note: e.detail.value });
  },
  onTapSave() {
    const payload = { id: this.data.id, note: this.data.note, status: this.data.status };
    wx.request({
      url: 'https://mock.demo.invalid/api/items/' + this.data.id + '/save',
      method: 'POST',
      data: payload,
      success: () => {
        const cache = store.writeCache({
          lastSavedId: this.data.id,
          savedCount: (store.readCache().savedCount || 0) + 1
        });
        this.setData({ saved: true, cacheOwner: cache.owner || 'none', savedCount: cache.savedCount });
        wx.showToast({ title: '已保存', icon: 'success' });
      }
    });
  },
  onTapBack() {
    wx.navigateBack({ delta: 1 });
  }
});
