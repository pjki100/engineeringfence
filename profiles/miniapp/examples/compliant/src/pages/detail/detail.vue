<template>
  <view class="page">
    <text>{{ title }}</text>
  </view>
</template>
<script>
export default {
  data() {
    return {
      title: '详情'
    };
  },
  onLoad() {
    uni.getLocation({
      type: 'gcj02',
      success: () => {}
    });
    // #ifdef H5
    window.location.href = 'https://example.com';
    // #endif
    // #ifndef MP-WEIXIN
    document.title = 'detail';
    // #endif
  }
};
</script>
