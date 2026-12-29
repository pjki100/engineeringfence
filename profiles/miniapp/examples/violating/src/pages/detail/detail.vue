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
    uni.startLocationUpdateBackground({
      success: () => {}
    });
    document.getElementById('target');
    localStorage.setItem('k', 'v');
    eval('1 + 1');
    new Function('a', 'return a');
  }
};
</script>
