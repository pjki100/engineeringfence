import { test, expect } from 'mp-headless-runtime/test';
import { createTimeline } from './_timeline.mjs';

const timeline = createTimeline('list-worker');

const SESSION_A = { nickname: '演示用户甲', role: 'list-worker' };
const CACHE_A = { owner: 'list-worker', lastFilter: 'all', savedCount: 0 };

const MOCK_ITEMS = {
  all: [
    { id: 'ITEM-001', title: '甲视角条目一', status: 'todo', statusLabel: '待处理' },
    { id: 'ITEM-002', title: '甲视角条目二', status: 'done', statusLabel: '已完成' }
  ],
  todo: [
    { id: 'ITEM-001', title: '甲视角条目一', status: 'todo', statusLabel: '待处理' }
  ],
  done: [
    { id: 'ITEM-002', title: '甲视角条目二', status: 'done', statusLabel: '已完成' }
  ]
};

test.describe('合成演示 · 列表筛选模块', () => {
  test('列表筛选、缓存与路由栈（worker=list）', {
    route: '/pages/list/list',
    storage: { demo_session: SESSION_A, demo_cache: CACHE_A },
    strictMocks: true,
    mocks: {
      request: [
        { urlRegex: '/api/items\\?filter=all', method: 'GET', response: { items: MOCK_ITEMS.all } },
        { urlRegex: '/api/items\\?filter=todo', method: 'GET', delay: 1200, response: { items: MOCK_ITEMS.todo } },
        { urlRegex: '/api/items\\?filter=done', method: 'GET', response: { items: MOCK_ITEMS.done } },
        {
          urlRegex: '/api/items/ITEM-001$',
          method: 'GET',
          response: {
            item: { id: 'ITEM-001', title: '甲视角条目一', status: 'todo', statusLabel: '待处理', note: '甲初始备注' }
          }
        },
        { urlRegex: '/api/items/ITEM-001/save$', method: 'POST', response: { ok: true } }
      ]
    }
  }, async ({ mp, page }) => {
    timeline.mark('test-start');
    try {
      await expect(page).toHaveRoute('/pages/list/list', { depth: 1 });
      await expect(page).toContainText('演示用户甲');
      await expect(page).toHaveStorage('demo_session', SESSION_A);
      await expect(page).toHaveStorage('demo_cache', CACHE_A);
      await expect(page).toHaveText('甲视角条目一');
      await expect(page).toHaveText('甲视角条目二');
      await expect(page).not.toContainText('乙视角条目一零一');

      timeline.mark('filter-tap');
      await page.locator('#filter-todo').tap();
      await expect(page).toHaveText('甲视角条目一');
      await expect(page).not.toContainText('甲视角条目二');
      await expect(page).toHaveStorage('demo_cache', { owner: 'list-worker', lastFilter: 'todo', savedCount: 0 });
      await expect(page).toHaveRequest('/api/items?filter=todo', { method: 'GET' });
      await page.screenshot('list-filtered');

      timeline.mark('detail-navigate');
      await page.locator('#item-ITEM-001').tap();
      await expect(page).toHaveRoute('/pages/detail/detail', { depth: 2, query: { id: 'ITEM-001' } });
      await expect(page).toHaveText('甲视角条目一');
      await expect(page.locator('#note-input')).toHaveValue('甲初始备注');
      await page.screenshot('list-detail');

      timeline.mark('back');
      await page.locator('#back-btn').tap();
      await expect(page).toHaveRoute('/pages/list/list', { depth: 1 });
      await expect(page).toHaveStorage('demo_session', SESSION_A);
      await expect(page).toHaveStorage('demo_cache', { owner: 'list-worker', lastFilter: 'todo', savedCount: 0 });
      await expect(page).not.toContainText('乙视角条目一零一');
      timeline.mark('test-end');
    } catch (err) {
      timeline.mark('test-error', { message: String(err?.message || err) });
      throw err;
    }
  });
});
