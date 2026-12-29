const store = require('../../utils/store.js');

const FILTERS = [
  { key: 'all', label: '全部' },
  { key: 'todo', label: '待处理' },
  { key: 'done', label: '已完成' }
];

Page({
  data: {
    nickname: '',
    role: '',
    filters: FILTERS,
    activeFilter: 'all',
    items: [],
    loading: false,
    cacheOwner: ''
  },
  onLoad() {
    const session = store.readSession();
    const cache = store.readCache();
    this.setData({
      nickname: session.nickname,
      role: session.role,
      activeFilter: cache.lastFilter || 'all',
      cacheOwner: cache.owner || 'none'
    });
  },
  onShow() {
    this.loadItems(this.data.activeFilter);
  },
  loadItems(filter) {
    this.setData({ loading: true });
    wx.request({
      url: 'https://mock.demo.invalid/api/items?filter=' + filter,
      method: 'GET',
      success: (res) => {
        const items = (res.data && res.data.items) || [];
        this.setData({ items, loading: false });
      },
      fail: () => {
        this.setData({ loading: false });
      }
    });
  },
  onTapFilter(e) {
    const key = e.currentTarget.dataset.key;
    const cache = store.writeCache({ lastFilter: key });
    this.setData({ activeFilter: key, cacheOwner: cache.owner || 'none' });
    this.loadItems(key);
  },
  onTapItem(e) {
    const id = e.currentTarget.dataset.id;
    wx.navigateTo({ url: '/pages/detail/detail?id=' + id });
  }
});
