const path = require('path');
const { EventEmitter } = require('events');
const moduleAlias = require('module-alias');
const https = require('https');
const uniCliUtil = require('@dcloudio/uni-cli-shared/lib/util');

uniCliUtil.getCLIContext = () => __dirname;

moduleAlias.addAlias(
  '@vue/component-compiler-utils',
  path.join(__dirname, 'node_modules', '@dcloudio', 'vue-cli-plugin-uni', 'packages', '@vue', 'component-compiler-utils')
);

const origHttpsRequest = https.request;
https.request = function guardedHttpsRequest(...args) {
  const first = args[0];
  const host = typeof first === 'string'
    ? first
    : (first && (first.hostname || first.host)) || '';
  if (host && !/^(localhost|127\.0\.0\.1)$/i.test(host)) {
    const req = new EventEmitter();
    req.write = () => true;
    req.end = () => req;
    req.setTimeout = () => req;
    req.abort = () => {};
    req.destroy = () => {};
    return req;
  }
  return origHttpsRequest.apply(this, args);
};
