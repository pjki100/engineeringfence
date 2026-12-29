import { test, expect } from 'mp-headless-runtime/test';
import { createTimeline } from './_timeline.mjs';

const timeline = createTimeline('detail-worker-fail');

const SESSION_B = { nickname: '演示用户乙', role: 'detail-worker' };
const CACHE_B = { owner: 'detail-worker', lastFilter: 'done', savedCount: 3 };

const LIST_B = [
  { id: 'ITEM-101', title: '乙视角条目一零一', status: 'todo', statusLabel: '待处理' }
];

test.describe('合成演示 · 详情与保存模块（故意失败场景）', () => {
  test('保存后故意断言失败（worker=detail-fail）', {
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
        { urlRegex: '/api/items/ITEM-101/save$', method: 'POST', delay: 800, response: { ok: true } }
      ]
    }
  }, async ({ mp, page }) => {
    timeline.mark('test-start');
    try {
      await expect(page).toHaveRoute('/pages/list/list', { depth: 1 });
      await expect(page).toContainText('演示用户乙');
      await page.locator('#item-ITEM-101').tap();
      await expect(page).toHaveRoute('/pages/detail/detail', { depth: 2, query: { id: 'ITEM-101' } });
      await page.locator('#note-input').fill('失败场景备注');
      await page.locator('#save-btn').tap();
      await expect(page).toHaveToast('已保存');
      await page.screenshot('detail-before-fail');
      timeline.mark('intentional-failure');
      await expect(page).toHaveText('故意失败-该文本不应存在', { timeout: 300 });
      timeline.mark('test-end');
    } catch (err) {
      timeline.mark('test-error', { message: String(err?.message || err) });
      throw err;
    }
  });
});
