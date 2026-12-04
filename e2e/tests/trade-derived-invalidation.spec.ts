import { expect, test, type Page } from '@playwright/test';
import { apiContext, createTradingAccount, deleteTradingAccount, login } from '../helpers/api';

const PNL_TEXT = /1[\s\u00a0\u202f]?234[,.]56/;
const DEPOSIT_TEXT = /500[,.]00/;

test.describe.configure({ mode: 'serial', timeout: 600_000 });

test('les pages dérivées des trades se rafraîchissent après une mutation du formulaire', async ({ page }) => {
  const api = await apiContext();
  await login(api);
  const name = `e2e-invalidation-${Date.now()}`;
  const accountId = await createTradingAccount(api, name);

  try {
    await page.goto('/#dashboard');
    await page.evaluate((id) => {
      localStorage.setItem('selectedTradingAccountId', String(id));
    }, accountId);
    await page.reload();
    await selectIsolatedAccount(page, name);

    await openHash(page, 'transactions');
    await page.getByRole('button', { name: 'Nouveau dépôt' }).click();
    await page.getByRole('heading', { name: 'Nouveau dépôt' }).waitFor();
    await page.locator('input[type="number"]').fill('500');
    await page.getByRole('button', { name: 'Confirmer' }).click();
    await expect(page.getByRole('heading', { name: 'Nouveau dépôt' })).toBeHidden();
    await expect(page.getByText(DEPOSIT_TEXT).first()).toBeVisible();

    await proveQueryPage(page, api, accountId, 'dashboard', 'create');
    await proveQueryPage(page, api, accountId, 'statistics', 'delete');
    await proveQueryPage(page, api, accountId, 'analytics', 'create');
    await proveQueryPage(page, api, accountId, 'behavior', 'delete');
    await proveQueryPage(page, api, accountId, 'strategies', 'create');

    await openHash(page, 'trades');
    await expect(page.locator('tr').getByText('E2E', { exact: true }).first()).toBeVisible();
    await openHash(page, 'calendar');
    await expect(page.getByText(PNL_TEXT).first()).toBeVisible();

    await deleteTrade(page);
    await openHash(page, 'trades');
    await expect(page.locator('tr').filter({ hasText: 'E2E' })).toHaveCount(0, { timeout: 15_000 });
    await openHash(page, 'calendar');
    await expect(page.getByText(PNL_TEXT)).toHaveCount(0);
  } finally {
    await deleteTradingAccount(api, accountId);
    await api.dispose();
  }
});

async function proveQueryPage(
  page: Page,
  api: Awaited<ReturnType<typeof apiContext>>,
  accountId: number,
  hash: string,
  action: 'create' | 'delete',
) {
  await openHash(page, hash);
  const before = await readTotalTrades(page);
  if (action === 'create') {
    await createTrade(page);
  } else {
    await deleteTrade(page);
  }
  const summaryWait = hash === 'dashboard'
    ? page.waitForResponse(
      (response) => response.url().includes('/api/trades/dashboard-summary/')
        && response.url().includes(`trading_account=${accountId}`)
        && response.ok(),
    )
    : null;
  await openHash(page, hash);
  await expect.poll(async () => readTotalTradesNow(page), { timeout: 30_000 }).not.toBe(before);
  const after = await readTotalTrades(page);
  expect(after).not.toBe(before);

  if (hash !== 'dashboard' || !summaryWait) {
    return;
  }

  const summary = await (await summaryWait).json();
  const encoded = JSON.stringify(summary);
  if (action === 'create') {
    expect(encoded).toContain('1234.56');
    await expect(page.getByText(PNL_TEXT).first()).toBeVisible();
    await expect(page.getByText('Solde du Compte dans le Temps')).toBeVisible();
    await expect(page.locator('canvas').first()).toBeVisible();

    const witness = await api.get(`/api/trades/dashboard-summary/?trading_account=${accountId}`);
    expect(witness.ok()).toBeTruthy();
    expect(JSON.stringify(await witness.json())).toContain('1234.56');

    await page.getByRole('button', { name: /Cette année|Ce mois|Depuis le début|3 derniers mois|Aujourd'hui/ }).first().click();
    await page.getByRole('option', { name: 'Cette année', exact: true }).click();
    await expect(page.getByRole('button', { name: 'Cette année', exact: true }).first()).toBeVisible();
    await expect(page.getByText(PNL_TEXT).first()).toBeVisible();
  } else {
    expect(encoded).not.toContain('1234.56');
  }
}

async function selectIsolatedAccount(page: Page, name: string) {
  const trigger = page.getByRole('region', { name: 'Filtres du tableau de bord' }).getByRole('button').first();
  await expect(trigger).toBeVisible({ timeout: 30_000 });
  if ((await trigger.innerText()).includes(name)) {
    return;
  }
  await trigger.click();
  await page.getByRole('list').getByRole('button', { name, exact: true }).click();
  await expect(trigger).toContainText(name);
}

async function openHash(page: Page, hash: string) {
  const current = new URL(page.url()).hash.replace('#', '');
  if (current === hash) {
    await page.evaluate(() => {
      window.location.hash = 'journal';
    });
    await page.waitForTimeout(100);
  }
  await page.evaluate((next) => {
    window.location.hash = next;
  }, hash);
}

function totalTradesValue(page: Page) {
  const label = page.getByText('Total trades', { exact: true }).first();
  return label.locator('xpath=ancestor::div[contains(@class,"flex-col")][1]//span[contains(@class,"tabular-nums")]').first();
}

async function readTotalTradesNow(page: Page): Promise<number | null> {
  const value = totalTradesValue(page);
  const text = (await value.innerText().catch(() => '')).trim();
  return /^\d+$/.test(text) ? Number(text) : null;
}

async function readTotalTrades(page: Page): Promise<number> {
  const label = page.getByText('Total trades', { exact: true }).first();
  await expect(label).toBeVisible({ timeout: 30_000 });
  const value = totalTradesValue(page);
  await expect(value).toHaveText(/^\d+$/, { timeout: 30_000 });
  return Number((await value.innerText()).trim());
}

async function fillLabeled(page: Page, label: string, value: string) {
  const field = page.getByText(label, { exact: false }).first().locator('xpath=ancestor::div[1]');
  await field.locator('input').first().fill(value);
}

async function createTrade(page: Page) {
  await openHash(page, 'trades');
  await page.getByRole('button', { name: 'Créer un trade' }).click();
  await page.getByRole('heading', { name: 'Créer un trade manuellement' }).waitFor();
  await page.getByPlaceholder('ex: NQZ5, ESH5').fill('E2E');
  await fillLabeled(page, "Prix d'entrée", '100');
  await fillLabeled(page, 'Prix de sortie', '110');
  await fillLabeled(page, 'Taille (Quantité)', '1');
  await fillLabeled(page, 'Profit/Perte (PnL)', '1234.56');
  await page.keyboard.press('Tab');
  await page.getByRole('button', { name: 'Créer', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Créer un trade manuellement' })).toBeHidden();
}

async function deleteTrade(page: Page) {
  await openHash(page, 'trades');
  await expect(page.locator('tr').getByText('E2E', { exact: true }).first()).toBeVisible();
  const remove = page.locator('tr').filter({ hasText: 'E2E' }).getByTitle('Supprimer');
  await remove.scrollIntoViewIfNeeded();
  await remove.click();
  await page.getByRole('heading', { name: 'Supprimer le trade' }).waitFor();
  await page.getByRole('button', { name: 'Supprimer', exact: true }).last().click();
  await expect(page.getByRole('heading', { name: 'Supprimer le trade' })).toBeHidden();
  await expect(page.locator('tr').filter({ hasText: 'E2E' })).toHaveCount(0, { timeout: 15_000 });
}
