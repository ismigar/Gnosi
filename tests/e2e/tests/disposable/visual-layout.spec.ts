import { expect, test, type BrowserContext, type Page } from '@playwright/test';
import { installDisposableNetwork, seedDisposableBrowser } from '../../support/disposable-web.ts';

async function openNote(context: BrowserContext, page: Page, links = '') {
  const note = {
    id: 'synthetic-page', title: 'La vida de les places', folder: '', metadata: { id: 'synthetic-page' },
    is_database: false, content: 'Notes de camp' + links,
  };
  await installDisposableNetwork(context, { sidebarTree: [note] });
  await seedDisposableBrowser(context);
  await context.route('**/api/**/pages', route => route.fulfill({ json: [note] }));
  await context.route('**/pages/synthetic-page', route => route.fulfill({ json: note }));
  await page.goto('/@synthetic/knowledge/page/synthetic-page');
  await expect(page.locator('.vault-page-body')).toContainText('Notes de camp', { timeout: 15_000 });
  const close = page.getByRole('button', { name: /close release notes|tanca les notes|cerrar las notas|fermer les notes/i });
  if (await close.count()) await close.click();
}

for (const theme of ['light', 'dark']) {
  test(`the Gnosi mark and primary actions keep their colors in the ${theme} theme`, async ({ context, page }) => {
    await context.addInitScript(value => localStorage.setItem('db-theme', value), theme);
    await openNote(context, page, '\n\n[Arxiu](/@synthetic/knowledge/page/other) i [Web](https://example.test/) i [[Mapa]]');
    const ink = theme === 'dark' ? 'rgb(147, 197, 253)' : 'rgb(0, 102, 255)';
    for (const label of ['Arxiu', 'Web', 'Mapa']) {
      const link = page.locator('.bn-inline-content').getByText(label, { exact: true }).first();
      const external = label === 'Web';
      const urlInk = theme === 'dark' ? 'rgb(94, 234, 212)' : 'rgb(0, 107, 96)';
      await expect(link).toHaveCSS('color', external ? urlInk : ink);
      expect(await link.evaluate(el => getComputedStyle(el, '::after').content.includes('↗'))).toBe(external);
      await expect(link).toHaveCSS('text-decoration-line', 'underline');
    }
    expect(await page.locator('html').evaluate(node => node.classList.contains('dark'))).toBe(theme === 'dark');
    await expect(page.locator('.app-sidebar__logo')).toHaveCSS('background-image',
      'linear-gradient(135deg, rgb(0, 102, 255), rgb(0, 212, 255))');
    await page.getByRole('button', { name: 'Configuració', exact: true }).first().click();
    const settings = page.locator('.settings-sidebar');
    await expect(page.getByRole('button', { name: 'Ús Personal', exact: true })).toHaveCSS('background-color', 'rgb(0, 102, 255)');
    await expect(settings.getByText('Perfil de l’assistent', { exact: true })).toBeVisible();
    await expect(settings.getByText('Dades del compte', { exact: true })).toBeVisible();
  });
}

test('the note title can use the space occupied by its actions on hover and keyboard focus', async ({ context, page }) => {
  await openNote(context, page);
  const row = page.locator('[data-vault-page-id="synthetic-page"]');
  if (!await row.isVisible()) await page.locator('.vault-sidebar').getByText(/^wiki$/i).click();
  const title = row.getByText('La vida de les places', { exact: true });
  const actions = row.locator('.vault-page-row__actions');
  await page.mouse.move(900, 600);
  await expect(title).toBeVisible();
  expect(await title.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  for (const method of ['hover', 'focus']) {
    if (method === 'hover') await row.hover();
    else {
      await page.mouse.move(900, 600);
      await actions.locator('button').first().focus();
    }
    await expect(actions).toHaveCSS('opacity', '1');
    const titleBox = await title.boundingBox();
    const box = await actions.boundingBox();
    expect(titleBox!.x + titleBox!.width).toBeLessThanOrEqual(box!.x);
    expect(box!.width).toBeGreaterThanOrEqual(48);
  }
  await page.keyboard.press('Tab');
  await expect(actions.locator('button').nth(1)).toBeFocused();
});

test('docking the assistant reserves space, including after resizing or minimizing', async ({ context, page }) => {
  await page.setViewportSize({ width: 1360, height: 850 });
  await page.route('**/api/vault/plugins', route => route.fulfill({
    json: { disabled: [], enabled_builtin: ['ai-platform'], enabled_third_party: [], settings: {} },
  }));
  await openNote(context, page);
  await page.locator('.gnosi-floating-dock-toggle').click();
  await page.locator('.premium-chat-trigger').click();
  await page.getByRole('button', { name: 'Acobla l’assistent al costat' }).click();
  const pane = page.locator('.gnosi-docked-chat');
  const content = page.locator('.gnosi-app-content');
  await expect(pane).toBeVisible();
  const area = await content.boundingBox();
  expect(area!.x + area!.width).toBeLessThanOrEqual((await pane.boundingBox())!.x);
  await page.setViewportSize({ width: 850, height: 850 });
  await expect(pane).toHaveCount(0);
  await expect(page.locator('.gnosi-floating-panel--chat')).toBeVisible();
  await page.setViewportSize({ width: 1360, height: 850 });
  await pane.getByRole('button', { name: 'Minimitza el xat' }).click();
  await expect(pane).toHaveCount(0);
  expect((await content.boundingBox())!.width).toBeGreaterThan(area!.width);
});

test.describe('phone note', () => {
  test.use({ isMobile: true, hasTouch: true, viewport: { width: 390, height: 844 } });
  for (const width of [320, 390]) {
    test(`a new tab is directly reachable and distinct from note search at ${width}px`, async ({ context, page }) => {
      await page.setViewportSize({ width, height: 844 });
      await openNote(context, page);
      const plus = page.locator('.vault-document-tabs--in-header > button[aria-expanded]');
      await expect(plus).toBeInViewport({ ratio: 1 });
      const rect = await plus.boundingBox();
      expect(rect!.width).toBeGreaterThanOrEqual(44);
      expect(rect!.height).toBeGreaterThanOrEqual(44);
      await plus.tap({ position: { x: 40, y: 22 } });
      await expect(page.getByPlaceholder('Cerca pàgines i taules...')).toBeVisible();
      await page.keyboard.press('Escape');
      await page.getByRole('button', { name: 'Cerca ràpida', exact: true }).tap();
      await expect(page.getByPlaceholder(/^Cerca a les notes/)).toBeVisible();
    });
  }

  test('the highlighted quick-open result uses a readable accent in dark mode', async ({ context, page }) => {
    await context.addInitScript(() => localStorage.setItem('db-theme', 'dark'));
    await openNote(context, page);
    await page.locator('.vault-document-tabs--in-header > button[aria-expanded]').tap();
    const popover = page.locator('[data-vault-quick-open]');
    const input = popover.getByPlaceholder('Cerca pàgines i taules...');
    await input.fill('La vida de les places');
    await expect(popover.getByText('La vida de les places', { exact: true })).toHaveCSS('color', 'rgb(147, 197, 253)');
  });

  test('the viewport is unscaled and both page actions have separate touch targets', async ({ context, page }) => {
    await openNote(context, page);
    expect(await page.evaluate(() => [window.innerWidth, document.documentElement.scrollWidth, visualViewport?.scale])).toEqual([390, 390, 1]);
    const actions = page.locator('.vault-page-cover-action');
    await expect(actions).toHaveCount(2);
    const boxes = await actions.evaluateAll(nodes => nodes.map(node => node.getBoundingClientRect().toJSON()));
    for (const box of boxes) {
      expect(box.width).toBeGreaterThanOrEqual(44);
      expect(box.height).toBeGreaterThanOrEqual(44);
    }
    expect(boxes[0].right).toBeLessThanOrEqual(boxes[1].left);
    await page.getByRole('button', { name: 'Opcions de pàgina', exact: true }).tap();
    const menu = page.getByRole('menu', { name: 'Opcions de pàgina' });
    await expect(menu.getByText('Afegir icona', { exact: true })).toBeVisible();
    await expect(menu.getByText('Afegir portada', { exact: true })).toBeVisible();
    await page.keyboard.press('Escape');
    await page.getByRole('button', { name: 'Enllaços i mencions', exact: false }).tap();
    await expect(page.locator('.vault-page-summary-grid')).toHaveAttribute('data-expanded', 'true');
    await page.getByRole('button', { name: 'Mostrar barra lateral' }).tap();
    const row = page.locator('[data-vault-page-id="synthetic-page"]');
    if (!await row.isVisible()) await page.locator('.vault-sidebar').getByText(/^wiki$/i).tap();
    const title = row.getByText('La vida de les places', { exact: true });
    await expect(title).toBeVisible();
    expect(await title.evaluate(el => el.scrollWidth <= el.clientWidth && el.scrollHeight <= el.clientHeight)).toBe(true);
  });
});

async function openTable(context: BrowserContext, page: Page, enableSubitems = false) {
  await installDisposableNetwork(context);
  await seedDisposableBrowser(context);
  const rows = ['Mercat', 'Tallers'].map((title, index) => ({
    id: 'r' + index, title, table_id: 'events', folder: '', content: '',
    metadata: { table_id: 'events', place: 'Ateneu', day: 'Dijous' },
  }));
  await context.route('**/api/vault/registry', route => route.fulfill({ json: {
    databases: [],
    tables: [{ id: 'events', name: 'Activitats', properties: [
      { id: 'place', name: 'Lloc', type: 'text' }, { id: 'day', name: 'Dia', type: 'text' },
    ] }],
    views: [{ id: 'main', table_id: 'events', type: 'table', name: 'Activitats', is_main: true, enableSubitems, columnWidths: { title: 560 } }],
  } }));
  await context.route('**/api/vault/pages/by-table/events**', route => route.fulfill({
    json: new URL(route.request().url()).pathname.endsWith('/events')
      ? rows : { table_id: 'events', pages: rows, raw_count: 2, visible_count: 2, templates: [] },
  }));
  await page.goto('/@synthetic/knowledge/table/events');
  const grid = page.locator('[data-vault-table-scroll]');
  const title = grid.locator('td[data-title-cell]').nth(1);
  await expect(title).toBeVisible({ timeout: 15_000 });
  const close = page.getByRole('button', { name: /close release notes|tanca les notes|cerrar las notas|fermer les notes/i });
  if (await close.count()) await close.click();
  return { grid, title };
}

test('creating a subitem uses the same primary fill as other solid actions', async ({ context, page }) => {
  await openTable(context, page, true);
  await expect(page.locator('.vault-new-split').first()).toHaveCSS('background-color', 'rgb(0, 102, 255)');
  await page.getByRole('button', { name: /Afegir subitem/i }).first().click();
  await expect(page.getByRole('button', { name: 'Crear', exact: true })).toHaveCSS('background-color', 'rgb(0, 102, 255)');
});

test('a saved wide title does not cover the active field when the table narrows', async ({ context, page }) => {
  await page.setViewportSize({ width: 650, height: 844 });
  const { grid, title } = await openTable(context, page);
  await title.click();
  const savedWidth = (await title.boundingBox())!.width;
  expect(savedWidth).toBeGreaterThanOrEqual(560);
  for (const direction of ['ArrowRight', 'ArrowRight', 'ArrowLeft']) {
    await page.keyboard.press(direction);
    const cell = grid.locator('td[data-active-cell="true"]');
    await expect(cell).not.toHaveAttribute('data-grid-field', 'title');
    const box = await cell.boundingBox();
    const gutter = await grid.locator('th.vault-table-row-gutter').boundingBox();
    expect(box!.x).toBeGreaterThanOrEqual(gutter!.x + gutter!.width - 1);
    expect(box!.x + box!.width).toBeLessThanOrEqual(651);
  }
  await page.keyboard.press('ArrowLeft');
  await expect(title).toHaveAttribute('data-active-cell', 'true');
  await page.setViewportSize({ width: 1360, height: 844 });
  await expect(title).toHaveCSS('position', 'sticky');
  expect((await title.boundingBox())!.width).toBeGreaterThanOrEqual(savedWidth);
});

test('a scheduled post remains readable on a narrow phone and a wide calendar', async ({ context, page }) => {
  await installDisposableNetwork(context);
  await seedDisposableBrowser(context);
  await context.addInitScript(() => localStorage.setItem('db-theme', 'light'));
  await page.route('**/api/vault/plugins', route => route.fulfill({
    json: { disabled: [], enabled_builtin: ['social-publishing'], enabled_third_party: [], settings: {} },
  }));
  const content = 'Taller de fotografia. Retrobarem racons del barri.';
  await page.route('**/api/social/scheduled*', route => route.fulfill({
    json: [{ id: 'pending', content, scheduled_time: new Date().toISOString(), networks: ['mastodon'], status: 'scheduled' }],
  }));
  await page.setViewportSize({ width: 320, height: 790 });
  await page.goto('/@synthetic/social');
  const close = page.getByRole('button', { name: /close release notes|tanca les notes/i });
  const calendar = page.getByRole('button', { name: 'Calendari', exact: true }).first();
  await expect(calendar).toBeVisible();
  if (await close.count()) await close.click();
  await calendar.click();
  const post = page.getByText(content, { exact: true });
  await expect(post).toBeVisible();
  await expect(post).toHaveCSS('color', 'rgb(17, 24, 39)');
  expect((await post.boundingBox())!.width).toBeGreaterThan(180);
  await page.setViewportSize({ width: 1360, height: 850 });
  await expect(post).toBeInViewport();
  expect(await post.evaluate(el => el.clientHeight >= el.scrollHeight && el.clientWidth >= el.scrollWidth)).toBe(true);
});

test('a lone title takes the spare space without crowding the row actions', async ({ context, page }) => {
  await page.setViewportSize({ width: 1224, height: 838 });
  await page.route('**/api/vault/registry', route => route.fulfill({ json: {
    databases: [],
    tables: [{ id: 'events', name: 'Activitats', properties: [{ id: 'place', name: 'Lloc', type: 'text' }] }],
    views: [{ id: 'main', table_id: 'events', type: 'table', name: 'Activitats', is_main: true, visibleProperties: ['title'] }],
  } }));
  const { grid, title } = await openTable(context, page);
  await expect(grid.locator('thead th')).toHaveCount(2);
  const gutter = grid.locator('td.vault-table-row-gutter').filter({ has: page.getByRole('checkbox') }).first();
  expect((await gutter.boundingBox())!.width).toBeLessThanOrEqual(113);
  expect((await title.boundingBox())!.width).toBeGreaterThan(500);
  await page.setViewportSize({ width: 768, height: 844 });
  await gutter.hover();
  const select = gutter.locator('label');
  const open = gutter.getByRole('button', { name: 'Obre', exact: true });
  for (const control of [select, open]) {
    await expect(control).toBeVisible();
    const box = await control.boundingBox();
    expect(Math.min(box!.width, box!.height)).toBeGreaterThanOrEqual(24);
  }
  await select.click({ position: { x: 2, y: 2 } });
  await expect(gutter.getByRole('checkbox')).toBeChecked();
});
