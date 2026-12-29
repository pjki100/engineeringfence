<template>
  <view class="page">
    <demo-button text="demo" />
    <view v-for="item in list" :key="item.id" class="row">{{ item.name }}</view>
    <!-- // wx.request({ url: 'http://legacy.example.com' }) -->
  </view>
</template>
<script>
import { getUser } from '@/api/user';

export default {
  data() {
    return {
      list: [{ id: 1, name: 'A' }]
    };
  },
  onLoad() {
    getUser(1).then(() => {});
  },
  methods: {
    goDetail() {
      uni.navigateTo({ url: '/pages/detail/detail' });
    }
  }
};
</script>
<style>
.page {
  padding: 24rpx;
}
</style>
