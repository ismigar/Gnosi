import { expect, test } from '@playwright/test';
import { installDisposableNetwork, seedDisposableBrowser } from '../../support/disposable-web.ts';

test.beforeEach(async ({ context }) => {
  await installDisposableNetwork(context);
  await seedDisposableBrowser(context);
});

test('sidebar icons show an unclipped tooltip on hover and keyboard focus', async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1280, height: 600 });
  await page.goto('/@synthetic/knowledge/page/synthetic-page', { waitUntil: 'domcontentloaded' });
  await expect(page.locator('.vault-shell__main')).toBeVisible({ timeout: 15_000 });
  const release = page.getByRole('button', { name: /close release notes|tanca les notes/i });
  if (await release.count()) await release.click();

  const sidebar = page.getByRole('navigation', { name: 'Navegació principal', exact: true });
  const graph = sidebar.getByRole('link', { name: 'Graf', exact: true });
  const tooltip = page.getByRole('tooltip');
  const pageOptions = page.getByRole('button', { name: 'Opcions de pàgina', exact: true });
  await expect(pageOptions).toBeVisible();
  await pageOptions.focus();
  await expect(tooltip).toHaveText('Opcions de pàgina');
  await graph.hover();
  await expect(pageOptions).toBeFocused();
  await expect(tooltip).toHaveText('Graf Ctrl 2');
  await expect(tooltip).toBeInViewport({ ratio: 1 });
  const sidebarBox = await sidebar.boundingBox();
  const tooltipBox = await tooltip.boundingBox();
  if (!sidebarBox || !tooltipBox) throw new Error('Missing sidebar or tooltip bounds.');
  expect(tooltipBox.x).toBeGreaterThan(sidebarBox.x + sidebarBox.width);
  await page.screenshot({ path: testInfo.outputPath('sidebar-tooltip.png') });

  await page.mouse.move(900, 590);
  await expect(tooltip).toHaveCount(0);
  await sidebar.getByRole('link', { name: 'El meu Coneixement', exact: true }).focus();
  await page.keyboard.press('Tab');
  await expect(graph).toBeFocused();
  await expect(tooltip).toHaveText('Graf Ctrl 2');
  await page.keyboard.press('Escape');
  await expect(tooltip).toHaveCount(0);

  await page.setViewportSize({ width: 1280, height: 420 });
  await graph.hover();
  await expect(tooltip).toHaveText('Graf Ctrl 2');
  const rail = sidebar.getByLabel('Aplicacions fixades', { exact: true });
  const initialScroll = await rail.evaluate(node => node.scrollTop);
  for (let step = 0; step < 4; step += 1) await page.keyboard.press('Tab');
  await expect(sidebar.getByRole('link', { name: 'Lector', exact: true })).toBeFocused();
  await expect.poll(() => rail.evaluate(node => node.scrollTop)).toBeGreaterThan(initialScroll);
  await expect(tooltip).toHaveText('Lector Ctrl 6');
});

for (const width of [1280, 390]) {
  test(`quick-access tooltips fit next to the panel at ${width}px`, async ({ context, page }) => {
    await context.route('**/api/vault/plugins', route => route.fulfill({
      json: { settings: { 'app-sidebar': { pinnedRoutes: ['/vault'] } } },
    }));
    await page.setViewportSize({ width, height: 600 });
    await page.goto('/@synthetic/knowledge', { waitUntil: 'domcontentloaded' });
    await expect(page.locator('.vault-shell__main')).toBeVisible({ timeout: 15_000 });
    const release = page.getByRole('button', { name: /close release notes|tanca les notes/i });
    if (await release.count()) await release.click();

    if (width === 390) await page.getByRole('button', { name: 'Mostra o amaga la navegació', exact: true }).click();
    const launcher = page.getByRole('button', { name: 'Més aplicacions', exact: true });
    await launcher.click();
    const panel = page.getByRole('menu', { name: 'Accés ràpid', exact: true });
    const graph = panel.getByRole('menuitem', { name: 'Graf', exact: true });
    await graph.hover();
    const tooltip = page.getByRole('tooltip');
    await expect(tooltip).toHaveText('Graf');
    await expect(tooltip).toBeInViewport({ ratio: 1 });
    const panelBox = await panel.boundingBox();
    const tooltipBox = await tooltip.boundingBox();
    if (!panelBox || !tooltipBox) throw new Error('Missing quick-access panel or tooltip bounds.');
    expect(tooltipBox.x).toBeGreaterThan(panelBox.x + panelBox.width);

    if (width === 1280) {
      await page.mouse.move(900, 400);
      await graph.focus();
      await expect(tooltip).toHaveText('Graf');
      await page.keyboard.press('Escape');
      await expect(panel).toHaveCount(0);
      await expect(launcher).toBeFocused();
      await expect(tooltip).toHaveCount(0);
    }
  });
}
