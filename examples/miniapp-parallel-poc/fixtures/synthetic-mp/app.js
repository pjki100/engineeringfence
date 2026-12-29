App({
  globalData: {
    appName: '合成演示小程序'
  },
  onLaunch() {
    const session = wx.getStorageSync('demo_session');
    this.globalData.session = session && typeof session === 'object' ? session : null;
  }
});
