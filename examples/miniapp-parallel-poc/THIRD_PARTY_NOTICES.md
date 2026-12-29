# Third-Party Notices

This package contains only original synthetic source code, fixtures, specs, scripts, and documentation. It does **not** vendor `node_modules`, compiled `dist/` output, or any third-party source/binaries. Dependencies are installed locally from the public npm registry using the two lockfiles (`package-lock.json` and `uni-app/package-lock.json`) with `--ignore-scripts`.

## Runtime / test tooling (`package.json`)

| Package | Version | License | Notes |
|---|---|---|---|
| `mp-headless-runtime` | 1.6.0 | MIT | Headless mini-program test runtime; independent open-source project, not affiliated with Tencent/WeChat |
| `@mpcore/simulator` | 1.3.7 | MIT | Transitive dependency of `mp-headless-runtime` |
| `@mpcore/test` | 1.2.8 | MIT | Transitive dependency of `mp-headless-runtime` |
| `playwright-core` | 1.66.1 | Apache-2.0 | Launches the locally installed Chrome/Edge for `browser-visual`; browsers are not downloaded |
| `miniprogram-automator` | 0.13.0 | MIT | Transitive dependency; only used by `official-ide`/`hybrid` providers, not by this PoC |

## uni-app compilation tooling (`uni-app/package.json`)

| Package | Version | License |
|---|---|---|
| `@dcloudio/uni-app`, `@dcloudio/uni-mp-weixin`, `@dcloudio/vue-cli-plugin-uni`, `@dcloudio/uni-cli-shared`, `@dcloudio/uni-template-compiler`, `@dcloudio/webpack-uni-mp-loader`, `@dcloudio/webpack-uni-pages-loader`, `@dcloudio/uni-cli-i18n`, `@dcloudio/uni-i18n`, `@dcloudio/types` | 2.0.2-5030920261208001 / 3.4.8 | Apache-2.0 |
| `@vue/cli-service`, `@vue/cli-plugin-babel` | 4.5.19 | MIT |
| `vue`, `vue-template-compiler` | 2.6.14 | MIT |
| `core-js` | 3.38.1 | MIT |
| `regenerator-runtime` | 0.14.1 | MIT |
| `postcss-comment` | 2.0.0 | MIT |
| `cross-env` | 7.0.3 | MIT |
| `babel-plugin-import` | 1.13.8 | MIT |

## Transitive dependencies

Transitive dependencies are resolved and integrity-checked by npm from the lockfiles. Their licenses remain with their respective authors; inspect `node_modules` or the npm registry metadata after installation. `uni-app/dist/` (generated locally by the build) contains compiled third-party uni-app runtime code and is intentionally excluded from distribution; it is licensed under the upstream Apache-2.0/MIT terms of those packages.
