import fs from 'node:fs';
import path from 'node:path';
import { test, expect } from 'mp-headless-runtime/test';
import { createTimeline } from './_timeline.mjs';

const timeline = createTimeline('detail-worker');

const SESSION_B = { nickname: '演示用户乙', role: 'detail-worker' };
const CACHE_B = { owner: 'detail-worker', lastFilter: 'done', savedCount: 3 };

const LIST_B = [
  { id: 'ITEM-101', title: '乙视角条目一零一', status: 'todo', statusLabel: '待处理' }
];

test.describe('合成演示 · 详情与保存模块', () => {
  test('详情加载、备注保存与路由栈（worker=detail）', {
    route: '/pages/list/list',
    storage: { demo_session: SESSION_B, demo_cache: CACHE_B },
    strictMocks: true,
    mocks: {
      request: [
        { urlRegex: '/api/items\\?filter=all', method: 'GET', response: { items: LIST_B } },
        { urlRegex: '/api/items\\?filter=todo', method: 'GET', response: { items: LIST_B } },
        { urlRegex: '/api/items\\?filter=done', method: 'GET', response: { items: LIST_B } },
        {
          urlRegex: '/api/items/ITEM-101$',
          method: 'GET',
          response: {
            item: { id: 'ITEM-101', title: '乙视角条目一零一', status: 'todo', statusLabel: '待处理', note: '乙初始备注' }
          }
        },
        { urlRegex: '/api/items/ITEM-101/save$', method: 'POST', delay: 1500, response: { ok: true } }
      ]
    }
  }, async ({ mp, page }) => {
    timeline.mark('test-start');
    try {
      await expect(page).toHaveRoute('/pages/list/list', { depth: 1 });
      await expect(page).toContainText('演示用户乙');
      await expect(page).toHaveText('乙视角条目一零一');
      await expect(page).not.toContainText('甲视角条目一');
      await expect(page).toHaveStorage('demo_session', SESSION_B);
      await expect(page).toHaveStorage('demo_cache', CACHE_B);

      timeline.mark('detail-navigate');
      await page.locator('#item-ITEM-101').tap();
      await expect(page).toHaveRoute('/pages/detail/detail', { depth: 2, query: { id: 'ITEM-101' } });
      await expect(page).toHaveText('乙视角条目一零一');
      await expect(page.locator('#note-input')).toHaveValue('乙初始备注');

      timeline.mark('note-fill');
      await page.locator('#note-input').fill('已核验备注');
      await expect(page.locator('#note-input')).toHaveValue('已核验备注');

      timeline.mark('save-tap');
      await page.locator('#save-btn').tap();
      await expect(page).toHaveToast('已保存');
      await expect(page).toHaveRequest('/api/items/ITEM-101/save', {
        method: 'POST',
        bodyContains: { note: '已核验备注' }
      });
      await expect(page).toHaveStorage('demo_cache', {
        owner: 'detail-worker',
        lastFilter: 'done',
        savedCount: 4,
        lastSavedId: 'ITEM-101'
      });
      await expect(page).toHaveText('已保存：已核验备注');
      await page.screenshot('detail-saved');

      timeline.mark('back');
      await page.locator('#back-btn').tap();
      await expect(page).toHaveRoute('/pages/list/list', { depth: 1 });
      await expect(page).toHaveStorage('demo_session', SESSION_B);
      await expect(page).not.toContainText('甲视角条目一');
      await page.screenshot('list-after-back');
      timeline.mark('test-end');
    } catch (err) {
      timeline.mark('test-error', { message: String(err?.message || err) });
      throw err;
    }
  });
});

const NOTE_COUNT_LONG = '已核验备注补充说明';
const NOTE_COUNT_FINAL = '已核验备注';

function resolveArtifactDir() {
  const idx = process.argv.indexOf('--artifact');
  return idx >= 0 && process.argv[idx + 1] ? path.resolve(process.argv[idx + 1]) : '';
}

function isUniAppArtifact() {
  const dir = resolveArtifactDir();
  if (!dir) return true;
  return fs.existsSync(path.join(dir, 'common', 'vendor.js')) || fs.existsSync(path.join(dir, 'project.config.json'));
}

const supplementaryTest = isUniAppArtifact() ? test : test.skip;

supplementaryTest('备注字数反馈随输入更新且保存后保持正确（uni-app 补充用例）', {
  route: '/pages/list/list',
  storage: { demo_session: SESSION_B, demo_cache: CACHE_B },
  strictMocks: true,
  mocks: {
    request: [
      { urlRegex: '/api/items\\?filter=all', method: 'GET', response: { items: LIST_B } },
      { urlRegex: '/api/items\\?filter=todo', method: 'GET', response: { items: LIST_B } },
      { urlRegex: '/api/items\\?filter=done', method: 'GET', response: { items: LIST_B } },
      {
        urlRegex: '/api/items/ITEM-101$',
        method: 'GET',
        response: {
          item: { id: 'ITEM-101', title: '乙视角条目一零一', status: 'todo', statusLabel: '待处理', note: '乙初始备注' }
        }
      },
      { urlRegex: '/api/items/ITEM-101/save$', method: 'POST', delay: 1500, response: { ok: true } }
    ]
  }
}, async ({ mp, page }) => {
  timeline.mark('note-count-test-start');
  try {
    await expect(page).toHaveRoute('/pages/list/list', { depth: 1 });
    await page.locator('#item-ITEM-101').tap();
    await expect(page).toHaveRoute('/pages/detail/detail', { depth: 2, query: { id: 'ITEM-101' } });
    await expect(page.locator('#note-input')).toHaveValue('乙初始备注');
    await expect(page.locator('#note-count')).toBeVisible();
    await expect(page.locator('#note-count')).toHaveText(/^字数：5$/);

    await page.locator('#note-input').fill(NOTE_COUNT_LONG);
    await expect(page.locator('#note-input')).toHaveValue(NOTE_COUNT_LONG);
    await expect(page.locator('#note-count')).toHaveText(/^字数：9$/);
    await page.screenshot('detail-note-count-long');

    await page.locator('#note-input').fill('');
    await expect(page.locator('#note-input')).toHaveValue('');
    await expect(page.locator('#note-count')).toHaveText(/^字数：0$/);

    await page.locator('#note-input').fill(NOTE_COUNT_FINAL);
    await expect(page.locator('#note-input')).toHaveValue(NOTE_COUNT_FINAL);
    await expect(page.locator('#note-count')).toHaveText(/^字数：5$/);

    await page.locator('#save-btn').tap();
    await expect(page).toHaveToast('已保存');
    await expect(page).toHaveRequest('/api/items/ITEM-101/save', {
      method: 'POST',
      bodyContains: { note: NOTE_COUNT_FINAL }
    });
    await expect(page).toHaveText('已保存：已核验备注');
    await expect(page.locator('#note-count')).toBeVisible();
    await expect(page.locator('#note-count')).toHaveText(/^字数：5$/);
    await page.screenshot('detail-note-count-saved');
    timeline.mark('note-count-test-end');
  } catch (err) {
    timeline.mark('note-count-test-error', { message: String(err?.message || err) });
    throw err;
  }
});
