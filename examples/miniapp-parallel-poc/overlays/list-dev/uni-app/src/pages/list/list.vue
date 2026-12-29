<template>
  <view class="page">
    <view class="header">
      <text class="title">合成演示 · 列表筛选</text>
      <text class="session" id="session-badge">当前登录态：{{ nickname }}（{{ role }}）</text>
      <text class="cache" id="cache-owner">缓存归属：{{ cacheOwner }}</text>
    </view>
    <view class="filters">
      <view v-for="f in filters" :key="f.key" class="filter" :class="{ active: activeFilter === f.key }" :id="'filter-' + f.key" :data-key="f.key" @tap="onTapFilter(f.key)">{{ f.label }}</view>
    </view>
    <view class="summary">
      <text class="result-count" id="result-count">筛选结果：{{ items.length }} 条</text>
    </view>
    <view class="list">
      <view v-for="item in items" :key="item.id" class="item" :id="'item-' + item.id" :data-id="item.id" @tap="onTapItem(item.id)">
        <text class="item-title">{{ item.title }}</text>
        <text class="item-status">{{ item.statusLabel }}</text>
      </view>
      <view v-if="!loading && items.length === 0" class="empty">暂无数据</view>
    </view>
  </view>
</template>
<script>
import store from '../../utils/store.js';
export default {
  data() {
    return {
      nickname: '',
      role: '',
      filters: [
        { key: 'all', label: '全部' },
        { key: 'todo', label: '待处理' },
        { key: 'done', label: '已完成' }
      ],
      activeFilter: 'all',
      items: [],
      loading: false,
      cacheOwner: ''
    };
  },
  onLoad() {
    const session = store.readSession();
    const cache = store.readCache();
    this.nickname = session.nickname;
    this.role = session.role;
    this.activeFilter = cache.lastFilter || 'all';
    this.cacheOwner = cache.owner || 'none';
  },
  onShow() {
    this.loadItems(this.activeFilter);
  },
  methods: {
    loadItems(filter) {
      this.loading = true;
      uni.request({
        url: 'https://mock.demo.invalid/api/items?filter=' + filter,
        method: 'GET',
        success: (res) => {
          const items = (res.data && res.data.items) || [];
          this.items = items;
          this.loading = false;
        },
        fail: () => {
          this.loading = false;
        }
      });
    },
    onTapFilter(key) {
      const cache = store.writeCache({ lastFilter: key });
      this.activeFilter = key;
      this.cacheOwner = cache.owner || 'none';
      this.loadItems(key);
    },
    onTapItem(id) {
      uni.navigateTo({ url: '/pages/detail/detail?id=' + id });
    }
  }
};
</script>
<style>
.page { padding: 24rpx; }
.header { display: flex; flex-direction: column; margin-bottom: 24rpx; }
.title { font-size: 36rpx; font-weight: 600; margin-bottom: 12rpx; }
.session { font-size: 26rpx; color: #2563eb; margin-bottom: 8rpx; }
.cache { font-size: 24rpx; color: #6b7280; }
.filters { display: flex; flex-direction: row; margin-bottom: 24rpx; }
.filter { flex: 1; text-align: center; padding: 16rpx 0; margin-right: 12rpx; border-radius: 12rpx; background: #ffffff; color: #374151; border: 2rpx solid #d1d5db; }
.filter.active { background: #2563eb; color: #ffffff; border-color: #2563eb; }
.summary { margin-bottom: 16rpx; }
.result-count { font-size: 26rpx; color: #374151; }
.list { display: flex; flex-direction: column; }
.item { display: flex; flex-direction: row; justify-content: space-between; align-items: center; padding: 24rpx; margin-bottom: 16rpx; background: #ffffff; border-radius: 12rpx; }
.item-title { font-size: 30rpx; color: #111827; }
.item-status { font-size: 24rpx; color: #059669; }
.empty { text-align: center; color: #9ca3af; padding: 40rpx 0; }
</style>
