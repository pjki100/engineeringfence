<script>
export default {
  onLaunch() {
    const session = uni.getStorageSync('demo_session');
    this.globalData = { session: session && typeof session === 'object' ? session : null };
  }
};
</script>
<style>
page {
  background: #f5f6f8;
  color: #1f2937;
  font-size: 28rpx;
}
</style>
