const BASE_URL = 'https://api.example.com';

export function request(options = {}) {
  return new Promise((resolve, reject) => {
    uni.request({
      url: BASE_URL + (options.url || ''),
      method: options.method || 'GET',
      data: options.data || {},
      header: { 'content-type': 'application/json', ...(options.header || {}) },
      timeout: 10000,
      success: (res) => resolve(res.data),
      fail: (err) => reject(err)
    });
  });
}
