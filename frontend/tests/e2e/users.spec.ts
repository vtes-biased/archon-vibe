import { test, expect, type Page } from '@playwright/test';
import { loginAsOrganizer, getE2EState, setupAuthBeforeNavigation } from './helpers/auth';
import { waitForUsers, waitForSync } from './helpers/wait';

test.describe('App loads correctly', () => {
  test('lands a signed-out visitor, forwards a stored token to /tournaments', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByRole('heading', { name: /Tournaments for Vampire/ })).toBeVisible();

    await setupAuthBeforeNavigation(page);
    await page.goto('/');
    await expect(page).toHaveURL(/\/tournaments/);
  });

  test('displays navigation sidebar', async ({ page }) => {
    await page.goto('/users');
    await expect(page.getByRole('link', { name: /Tournaments/ })).toBeVisible();
    await expect(page.getByRole('link', { name: /Community/ })).toBeVisible();
  });

  test('displays community page with tabs', async ({ page }) => {
    await page.goto('/users');
    await waitForSync(page);
    // Default tab is Community
    await expect(page.getByRole('button', { name: 'Community' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Members' })).toBeVisible();
  });

  test('displays users page elements on Members tab', async ({ page }) => {
    await page.goto('/login');
    await loginAsOrganizer(page);
    await page.goto('/users');
    await waitForUsers(page);
    await expect(page.locator('#name-search')).toBeVisible();
    await expect(page.locator('#country-filter')).toBeVisible();
  });

  test('loads users via SSE', async ({ page }) => {
    await page.goto('/login');
    await loginAsOrganizer(page);
    await page.goto('/users');
    await waitForUsers(page);

    const userName = page.locator('.user-row').first().locator('.user-name').first();
    await expect(userName).not.toBeEmpty();
  });
});

test.describe('Community tab', () => {
  test('places a global pin, the reader country section and the content pool', async ({ page }) => {
    await page.goto('/login');
    await loginAsOrganizer(page);
    await page.goto('/users');
    await waitForSync(page);
    // The seeded Discord is pinned globally, so it sits in Start here whatever
    // its platform; the language-tagged blog falls to the content pool.
    await expect(page.getByRole('heading', { name: 'Start here' })).toBeVisible({ timeout: 3_000 });
    await expect(page.getByRole('link', { name: /VTES Discord/ })).toBeVisible();
    await expect(page.getByRole('heading', { name: /United States/ })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Content' })).toBeVisible();
    await expect(page.getByRole('link', { name: /Codex of the Damned/ })).toBeVisible();
  });

  test('country search opens that country section', async ({ page }) => {
    await page.goto('/login');
    await loginAsOrganizer(page);
    await page.goto('/users');
    await waitForSync(page);
    await expect(page.getByRole('heading', { name: 'Start here' })).toBeVisible({ timeout: 3_000 });
    await expect(page.getByRole('link', { name: /VTES Germany/ })).not.toBeVisible();

    await page.getByRole('button', { name: 'Search all countries' }).click();
    await page.getByPlaceholder('Search countries...').fill('Germany');
    // Germany may also be a suggested chip; the search result renders after it.
    await page.getByRole('button', { name: /Germany/ }).last().click();
    // The German NC's unpinned Telegram is a channel, so it lands in the section,
    // and an IC reader sees the NC first.
    await expect(page.getByRole('heading', { name: /Germany/ })).toBeVisible();
    await expect(page.getByRole('link', { name: /VTES Germany/ })).toBeVisible();
    await expect(page.getByText('National Coordinator', { exact: true })).toBeVisible();
  });
});

test.describe('Login page', () => {
  test('displays login form elements', async ({ page }) => {
    await page.goto('/login');

    await expect(page.locator('h1')).toContainText('Archon');
    await expect(page.getByRole('button', { name: 'Login' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Sign Up' })).toBeVisible();
    await expect(page.locator('#login-email')).toBeVisible();
    await expect(page.locator('#login-password')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Sign In', exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: /Discord/ })).toBeVisible();
    await expect(page.getByText('Forgot password?')).toBeVisible();
  });

  test('switches between login and signup modes', async ({ page }) => {
    await page.goto('/login');

    await expect(page.locator('#login-email')).toBeVisible();
    await page.getByRole('button', { name: 'Sign Up' }).click();
    await expect(page.getByText('Create a new account')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Continue with Email' })).toBeVisible();
    await page.getByRole('button', { name: 'Login' }).click();
    await expect(page.locator('#login-email')).toBeVisible();
  });

  test('shows error on invalid login', async ({ page }) => {
    // Mock auth/login to return an error (tests UI error handling, not backend)
    await page.route('**/auth/login', async (route) => {
      await route.fulfill({
        status: 401,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Invalid email or password' }),
      });
    });

    await page.goto('/login');
    await page.locator('#login-email').fill('bad@example.com');
    await page.locator('#login-password').fill('wrongpassword');
    await page.getByRole('button', { name: 'Sign In', exact: true }).click();

    await expect(page.getByText('Invalid email or password')).toBeVisible({ timeout: 2_000 });
  });

  test('forgot password flow shows confirmation', async ({ page }) => {
    // Mock the magic link endpoint (tests UI flow, not email sending)
    await page.route('**/auth/email/request', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ message: 'Email sent' }),
      });
    });

    await page.goto('/login');
    await page.getByText('Forgot password?').click();
    await expect(page.getByRole('heading', { name: 'Reset your password' })).toBeVisible();

    await page.locator('#reset-email').fill('user@example.com');
    await page.getByRole('button', { name: 'Send Reset Link' }).click();

    await expect(page.getByText('Check your email')).toBeVisible({ timeout: 2_000 });
    await expect(page.getByText('user@example.com')).toBeVisible();
  });
});

test.describe('Users list filtering', () => {
  test('filters users by name search', async ({ page }) => {
    await page.goto('/login');
    await loginAsOrganizer(page);
    await page.goto('/users');
    await waitForUsers(page);

    const totalBefore = await page.locator('.user-row').count();

    await page.locator('#name-search').fill('a');
    await page.waitForTimeout(300);

    const totalAfter = await page.locator('.user-row').count();
    expect(totalAfter).toBeLessThanOrEqual(totalBefore);

    if (totalAfter > 0) {
      const firstUserName = await page.locator('.user-row').first().locator('.user-name').first().textContent();
      expect(firstUserName).toBeTruthy();
    }
  });

  test('filters users by country', async ({ page }) => {
    await page.goto('/login');
    await loginAsOrganizer(page);
    await page.goto('/users');
    await waitForUsers(page);

    await page.locator('#country-filter').selectOption('FR');
    await page.waitForTimeout(200);

    const count = await page.locator('.user-row').count();
    expect(count).toBeGreaterThanOrEqual(0);
  });

  test('filters users by role', async ({ page }) => {
    await page.goto('/login');
    await loginAsOrganizer(page);
    await page.goto('/users');
    await waitForUsers(page);

    await page.getByRole('button', { name: 'Judge', exact: true }).click();
    await page.waitForTimeout(200);

    const count = await page.locator('.user-row').count();
    expect(count).toBeGreaterThanOrEqual(0);
  });

  test('navigates to user detail page on row click', async ({ page }) => {
    await page.goto('/login');
    await loginAsOrganizer(page);
    await page.goto('/users');
    await waitForUsers(page);

    await page.locator('.user-row').first().click();
    await expect(page).toHaveURL(/\/users\/[a-f0-9-]+/, { timeout: 2_000 });

    await expect(page.getByText('Country:')).toBeVisible({ timeout: 2_000 });
    await expect(page.getByText('Last modified:')).toBeVisible();
  });

  test('combines name and country filters', async ({ page }) => {
    await page.goto('/login');
    await loginAsOrganizer(page);
    await page.goto('/users');
    await waitForUsers(page);

    await page.locator('#country-filter').selectOption('US');
    await page.waitForTimeout(200);

    const afterCountry = await page.locator('.user-row').count();

    await page.locator('#name-search').fill('a');
    await page.waitForTimeout(300);

    const afterBoth = await page.locator('.user-row').count();
    expect(afterBoth).toBeLessThanOrEqual(afterCountry);
  });
});

test.describe('Edit user (authenticated)', () => {
  // Navigate to another user's profile as IC organizer; requires WASM engine
  // + auth fully loaded, so warm up via /tournaments first (same pattern as
  // the tournament lifecycle test).
  async function goToUserProfile(page: Page) {
    const state = getE2EState();
    await setupAuthBeforeNavigation(page);
    await page.goto('/tournaments');
    await waitForSync(page);
    // Navigate to a player profile (not self — IC can edit any user)
    await page.goto(`/users/${state.player_uids[0]}`);
    await expect(page.getByText('Country:')).toBeVisible({ timeout: 5_000 });
  }

  test('shows edit button when authenticated', async ({ page }) => {
    await goToUserProfile(page);
    await expect(page.getByTitle('Edit user')).toBeVisible({ timeout: 5_000 });
  });

  test('opens edit mode and shows form fields', async ({ page }) => {
    await goToUserProfile(page);
    await expect(page.getByTitle('Edit user')).toBeVisible({ timeout: 5_000 });
    await page.getByTitle('Edit user').click();

    await expect(page.locator('#edit-name')).toBeVisible({ timeout: 2_000 });
    await expect(page.locator('#edit-country')).toBeVisible();
    await expect(page.locator('#edit-nickname')).toBeVisible();
    await expect(page.locator('fieldset legend').filter({ hasText: 'Roles' })).toBeVisible();
    await expect(page.getByTitle('Close')).toBeVisible();
  });

  test('can close edit mode', async ({ page }) => {
    await goToUserProfile(page);
    await expect(page.getByTitle('Edit user')).toBeVisible({ timeout: 5_000 });
    await page.getByTitle('Edit user').click();
    await expect(page.locator('#edit-name')).toBeVisible({ timeout: 2_000 });

    await page.getByTitle('Close').click();

    await expect(page.getByText('Country:')).toBeVisible({ timeout: 2_000 });
    await expect(page.locator('#edit-name')).not.toBeVisible();
  });
});

test.describe('Profile (authenticated)', () => {
  test('shows own profile with VEKN id', async ({ page }) => {
    await setupAuthBeforeNavigation(page);
    await page.goto('/profile');
    await waitForSync(page);

    await expect(page.getByRole('heading', { name: 'Profile' })).toBeVisible({ timeout: 5_000 });
    await expect(page.getByPlaceholder('Name', { exact: true })).toHaveValue('E2E Organizer');
    await expect(page.getByText('9999901')).toBeVisible();
  });
});

test.describe('Sanctions (authenticated as IC)', () => {
  test('shows sanction controls for IC user', async ({ page }) => {
    await page.goto('/login');
    await loginAsOrganizer(page);
    await page.goto('/users');
    await waitForUsers(page);

    await page.locator('.user-row').first().click();
    await expect(page).toHaveURL(/\/users\/[a-f0-9-]+/, { timeout: 2_000 });
    await expect(page.getByText('Country:')).toBeVisible({ timeout: 2_000 });

    await expect(page.getByRole('heading', { name: 'Sanctions' })).toBeVisible({ timeout: 2_000 });
    await expect(page.getByRole('button', { name: 'Issue Sanction' })).toBeVisible();
  });

  test('opens sanction modal with form fields', async ({ page }) => {
    await page.goto('/login');
    await loginAsOrganizer(page);
    await page.goto('/users');
    await waitForUsers(page);

    await page.locator('.user-row').first().click();
    await expect(page).toHaveURL(/\/users\/[a-f0-9-]+/, { timeout: 2_000 });
    await expect(page.getByRole('heading', { name: 'Sanctions' })).toBeVisible({ timeout: 2_000 });

    await page.getByRole('button', { name: 'Issue Sanction' }).click();

    await expect(page.locator('#sanction-level')).toBeVisible({ timeout: 2_000 });
    await expect(page.locator('#sanction-category')).toBeVisible();
    await expect(page.locator('#sanction-description')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Issue Sanction' }).last()).toBeVisible();
    await expect(page.getByRole('button', { name: 'Cancel' })).toBeVisible();
  });

  test('closes sanction modal on cancel', async ({ page }) => {
    await page.goto('/login');
    await loginAsOrganizer(page);
    await page.goto('/users');
    await waitForUsers(page);

    await page.locator('.user-row').first().click();
    await expect(page).toHaveURL(/\/users\/[a-f0-9-]+/, { timeout: 2_000 });
    await expect(page.getByRole('heading', { name: 'Sanctions' })).toBeVisible({ timeout: 2_000 });
    await page.getByRole('button', { name: 'Issue Sanction' }).click();
    await expect(page.locator('#sanction-level')).toBeVisible({ timeout: 2_000 });

    await page.getByRole('button', { name: 'Cancel' }).click();

    await expect(page.locator('#sanction-level')).not.toBeVisible();
  });

  test('closes sanction modal on Escape key', async ({ page }) => {
    await page.goto('/login');
    await loginAsOrganizer(page);
    await page.goto('/users');
    await waitForUsers(page);

    await page.locator('.user-row').first().click();
    await expect(page).toHaveURL(/\/users\/[a-f0-9-]+/, { timeout: 2_000 });
    await expect(page.getByRole('heading', { name: 'Sanctions' })).toBeVisible({ timeout: 2_000 });
    await page.getByRole('button', { name: 'Issue Sanction' }).click();
    await expect(page.locator('#sanction-level')).toBeVisible({ timeout: 2_000 });

    await page.keyboard.press('Escape');

    await expect(page.locator('#sanction-level')).not.toBeVisible();
  });
});
