import { test, expect } from '@playwright/test'

test('live client sends Results and Settings requests to the expected routes', async ({ page }) => {
  const calls: { method: string; path: string; body: unknown }[] = []
  await page.route('**/config', async (route) => {
    await route.fulfill({ json: { current_cycle: 2027, flags: { enrollment_open: true, domain_selection_enabled: false } } })
  })
  await page.route('**/admin/**', async (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    const method = request.method()
    calls.push({ method, path, body: request.postDataJSON() })
    const json = path === '/admin/flags' && method === 'PUT'
      ? { current_cycle: 2027, enrollment_open: false, domain_selection_enabled: false, published_rounds: '1,2' }
      : path.endsWith('/apply-cutoff')
        ? { round_number: 1, subdomain: 'WEB', cutoff: 80, qualified: 1, disqualified: 2, skipped: 0 }
        : method === 'GET' ? [] : {}
    await route.fulfill({ json })
  })
  await page.goto('/')
  await page.evaluate(async () => {
    const modulePath = '/src/api.ts'
    const { createApi } = await import(modulePath)
    const api = createApi(async () => 'test-token')
    await api.results(1)
    await api.userResults(1, 'STU-1')
    await api.saveResult(1, 'APP-1', 'STU-1', 85)
    await api.applyCutoff(1, 'WEB', 80)
    const settings = await api.settings()
    if (settings.published_rounds !== null) throw new Error('Publication list should start unknown')
    const saved = await api.saveSettings({ enrollment_open: false })
    if (saved.published_rounds.join(',') !== '1,2') throw new Error('Published rounds were not parsed')
    const refreshed = await api.settings()
    if (refreshed.published_rounds?.join(',') !== '1,2') throw new Error('Saved publication list was lost')
    await api.saveSettings({ published_rounds: [2, 3] })
  })
  expect(calls).toEqual([
    { method: 'GET', path: '/admin/results/round/1', body: null },
    { method: 'GET', path: '/admin/results/round/1/user/STU-1', body: null },
    { method: 'POST', path: '/admin/results/round/1/application/APP-1', body: { user_id: 'STU-1', score: 85 } },
    { method: 'POST', path: '/admin/results/round/1/apply-cutoff', body: { subdomain: 'WEB', cutoff: 80 } },
    { method: 'PUT', path: '/admin/flags', body: { enrollment_open: false } },
    { method: 'PUT', path: '/admin/flags', body: { published_rounds: [2, 3] } },
  ])
})
