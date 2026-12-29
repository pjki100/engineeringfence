<template>
  <view class="page">
    <view class="header">
      <text class="title">合成演示 · 详情与保存</text>
      <text class="session" id="session-badge">当前登录态：{{ nickname }}（{{ role }}）</text>
      <text class="cache" id="cache-owner">缓存归属：{{ cacheOwner }} · 已保存 {{ savedCount }} 次</text>
    </view>
    <view class="card">
      <text class="label">条目编号</text>
      <text class="value" id="detail-id">{{ id }}</text>
      <text class="label">标题</text>
      <text class="value" id="detail-title">{{ title }}</text>
      <text class="label">状态</text>
      <text class="value" id="detail-status">{{ statusLabel }}</text>
      <text class="label">备注</text>
      <input id="note-input" class="input" placeholder="输入备注" v-model="note" />
      <text id="note-count" class="note-count">字数：{{ noteCount }}</text>
      <button id="save-btn" class="primary" @tap="onTapSave">保存</button>
      <button id="back-btn" class="secondary" @tap="onTapBack">返回列表</button>
      <text v-if="saved" id="saved-flag" class="saved">已保存：{{ note }}</text>
    </view>
  </view>
</template>
<script>
import store from '../../utils/store.js';
export default {
  data() {
    return {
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
    };
  },
  computed: {
    noteCount() {
      return this.note.length;
    }
  },
  onLoad(query) {
    const session = store.readSession();
    const cache = store.readCache();
    const id = (query && query.id) || 'ITEM-001';
    this.id = id;
    this.nickname = session.nickname;
    this.role = session.role;
    this.cacheOwner = cache.owner || 'none';
    this.savedCount = cache.savedCount || 0;
    this.loadDetail(id);
  },
  methods: {
    loadDetail(id) {
      uni.request({
        url: 'https://mock.demo.invalid/api/items/' + id,
        method: 'GET',
        success: (res) => {
          const item = (res.data && res.data.item) || {};
          this.title = item.title || '';
          this.status = item.status || 'todo';
          this.statusLabel = item.statusLabel || '待处理';
          this.note = item.note || '';
        }
      });
    },
    onTapSave() {
      const payload = { id: this.id, note: this.note, status: this.status };
      uni.request({
        url: 'https://mock.demo.invalid/api/items/' + this.id + '/save',
        method: 'POST',
        data: payload,
        success: () => {
          const cache = store.writeCache({
            lastSavedId: this.id,
            savedCount: (store.readCache().savedCount || 0) + 1
          });
          this.saved = true;
          this.cacheOwner = cache.owner || 'none';
          this.savedCount = cache.savedCount;
          uni.showToast({ title: '已保存', icon: 'success' });
        }
      });
    },
    onTapBack() {
      uni.navigateBack({ delta: 1 });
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
.card { display: flex; flex-direction: column; padding: 24rpx; background: #ffffff; border-radius: 12rpx; }
.label { font-size: 24rpx; color: #6b7280; margin-top: 16rpx; }
.value { font-size: 30rpx; color: #111827; margin-top: 4rpx; }
.input { margin-top: 12rpx; padding: 16rpx; border: 2rpx solid #d1d5db; border-radius: 8rpx; background: #ffffff; }
.note-count { margin-top: 8rpx; font-size: 24rpx; color: #6b7280; }
.primary { margin-top: 24rpx; background: #2563eb; color: #ffffff; }
.secondary { margin-top: 16rpx; background: #e5e7eb; color: #111827; }
.saved { margin-top: 16rpx; color: #059669; font-size: 26rpx; }
</style>
