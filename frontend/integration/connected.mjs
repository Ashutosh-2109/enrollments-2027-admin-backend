// Run via check_portal.py. All writes must go to its disposable database.
import { chromium, expect } from '@playwright/test'
import { initializeApp } from 'firebase/app'
import { connectAuthEmulator, getAuth, GoogleAuthProvider, signInWithCredential, signOut } from 'firebase/auth'
import { createServer } from 'vite'

if (process.env.VITE_DATA_MODE !== 'local' || process.env.VITE_LOCAL_API_PORT !== '8001')
  throw new Error('Use check_portal.py to start the isolated API.')

const base = 'http://127.0.0.1:8001/'

async function localSignIn(sub, email) {
  const projectId = 'demo-enrollments-2027'
  const auth = getAuth(initializeApp({ apiKey: projectId, projectId }, sub))
  connectAuthEmulator(auth, 'http://127.0.0.1:9099', { disableWarnings: true })
  const fixture = JSON.stringify({ sub, email, email_verified: true })
  await signInWithCredential(auth, GoogleAuthProvider.credential(fixture))
  return auth
}

async function checkDetailRoutes() {
  // These convenience endpoints are available even where the UI uses list data.
  const auth = await localSignIn('local-admin', 'admin@example.com')
  try {
    for (const [path, expected] of [
      ['applications/subdomain/WEB', 'APP-104'],
      ['applications/user/STU-104', 'APP-126'],
      ['domain/TECH', 'Technical'],
      ['domain/TECH/subdomain/WEB', 'Web Development'],
      ['question/WEB-1?round=1&subdomain=WEB', '404'],
      ['round/1', 'closed'],
      ['user/STU-104', 'Aarav Mehta'],
    ]) {
      const response = await fetch(base + 'admin/' + path, {
        headers: { Authorization: 'Bearer ' + await auth.currentUser.getIdToken() },
        redirect: 'error',
      })
      expect(response.status, path).toBe(200)
      expect(await response.text(), path).toContain(expected)
    }
  } finally {
    await signOut(auth)
  }
}

async function studentRequest(auth, path, method = 'GET', body, status = 200) {
  const response = await fetch(base + path, {
    method, redirect: 'error', body: JSON.stringify(body),
    headers: {
      Authorization: 'Bearer ' + await auth.currentUser.getIdToken(),
      'Content-Type': 'application/json',
    },
  })
  expect(response.status, method + ' ' + path).toBe(status)
  if (status !== 204) return response.json()
}

async function checkStudentSelection(auth) {
  expect((await studentRequest(auth, 'health')).database).toBe('ok')
  expect((await studentRequest(auth, 'rounds/2/status')).status).toBe('active')
  const app = await studentRequest(auth, 'application', 'POST', { domain: 'DESIGN', subdomain: 'UIUX' }, 201)
  expect((await studentRequest(auth, 'application')).map(item => item.id)).toContain(app.id)
  await studentRequest(auth, 'application/' + app.id, 'DELETE', undefined, 204)
  expect((await studentRequest(auth, 'application')).map(item => item.id)).toEqual(['APP-112'])
}

async function checkPublication(auth, published) {
  const request = (...args) => studentRequest(auth, ...args)
  const path = 'applications/APP-112/rounds/'
  const result = await request(path + '1/result')
  const [first, second] = (await request('dashboard')).applications[0].rounds
  expect(result.published).toBe(published)
  expect(first.result).toEqual(result.result)
  if (!published) {
    expect(result.result).toBeNull()
    expect(second.state).toBe('locked')
    const denied = await request(path + '2/attempt', 'POST', undefined, 403)
    expect(denied.detail).toBe('previous_round_not_qualified')
    return
  }
  expect(result.result.status).toBe('qualified')
  expect(second.state).toBe('available')
  const attempt = await request(path + '2/attempt', 'POST')
  expect(attempt.questions['WEB-2'].type).toBe('subjective')
  for (const method of ['POST', 'PUT']) {
    const response = method === 'POST' ? 'First submission' : 'Revised submission'
    const saved = await request(path + '2/respond', method, { question_id: 'WEB-2', response })
    expect(saved.response).toBe(response)
  }
}

async function checkSetup() {
  // Executed inside the signed-in browser with the portal's own API client.
  const { subscribe } = await import('/src/firebase.ts')
  const api = await new Promise((resolve, reject) => {
    const stop = subscribe(session => {
      stop()
      if (session?.api) resolve(session.api)
      else reject(new Error('Failed to restore the admin session'))
    })
  })
  const domain = { code: 'EXTRA', name: 'Extra domain', desc: 'new' }
  const child = { code: 'ONE', name: 'Extra track', desc: 'new' }
  await api.saveDomain(domain, false)
  await api.saveDomain({ ...domain, desc: 'edited' }, true)
  await api.saveSubdomain('EXTRA', child, false)
  await api.saveSubdomain('EXTRA', { ...child, desc: 'edited' }, true)
  const stored = (await api.domains()).find(d => d.code === 'EXTRA')
  if (stored?.desc !== 'edited' || stored.subdomains[0]?.desc !== 'edited')
    throw new Error('Catalog update failed')

  await api.createRound(4)
  const question = {
    question: 'Describe your project', type: 'subjective', round: 4, subdomain: 'ONE',
    timed: false, time_seconds: null, options: null, correct: null,
  }
  await api.saveQuestion(question)
  const [created] = await api.questions(4, 'ONE')
  await api.saveQuestion({ ...question, question: 'Edited question' }, created.id)
  if ((await api.questions(4, 'ONE'))[0].question !== 'Edited question')
    throw new Error('Question edit failed')
  await api.deleteQuestion(created)
  await api.deleteRound(4)
  await api.deleteSubdomain('EXTRA', 'ONE')
  await api.deleteDomain('EXTRA')
  if ((await api.domains()).length !== 3 || (await api.rounds()).length !== 3)
    throw new Error('Catalog cleanup failed')

  await api.updateRound(2, 'closed')
  await api.updateRound(1, 'active')
  await api.resetQuiz('APP-125')
  await api.updateRound(1, 'closed')
  await api.updateRound(2, 'active')
  if ((await api.userResults(1, 'STU-104'))[0]?.applicant_name !== 'Aarav Mehta')
    throw new Error('Student results mismatch')
}

async function checkPortal(page, student) {
  const errors = []
  page.setDefaultTimeout(10000)
  page.on('pageerror', error => errors.push(error.message))
  page.on('response', response => {
    if (response.status() >= 400) errors.push([new URL(response.url()).pathname, response.status()])
  })
  // Prevent accidental access to the regular development server.
  await page.route('http://127.0.0.1:8000/**', route => route.abort())
  const go = path => page.goto('http://localhost:8082' + path)
  const button = name => page.getByRole('button', { name, exact: true })
  const dialog = page.getByRole('dialog')
  const rows = page.locator('.people-row:not(.people-label)')

  await go('/')
  await button('Sign in as local admin').click()
  await expect(page.locator('.account-stat strong')).toHaveText(['6', '1'])
  await page.evaluate(checkSetup)
  await checkStudentSelection(student)
  await checkPublication(student, false)

  await go('/candidates')
  await page.getByLabel('Search').fill('Aarav')
  await expect(rows).toHaveCount(1)
  await button('Profile').click()
  await expect(dialog).toContainText('Aarav Mehta')
  await page.getByText('APP-104', { exact: true }).click()
  await button('Accepted').click()
  await button('Confirm decision').click()
  await expect(button('Accepted')).toBeDisabled()
  await go('/candidates/applications')
  await page.getByLabel('Decision').selectOption('accepted')
  await expect(rows).toHaveCount(1)
  await expect(rows).toContainText('Accepted')

  await go('/candidates/evaluation?round=1')
  await page.getByLabel('Scoring').selectOption('false')
  await expect(rows).toHaveCount(1)
  await button('Review').click()
  await dialog.getByLabel('Score', { exact: true }).fill('0')
  await button('Save score').click()
  await expect(dialog).toHaveCount(0)
  await go('/results')
  await expect(page.locator('tr').filter({ hasText: 'APP-126' }).locator('.result-score')).toHaveText('0')
  for (const subdomain of ['WEB', 'CC', 'AIML']) {
    await button('Apply cutoff').click()
    await dialog.getByLabel('Subdomain').selectOption(subdomain)
    await dialog.getByLabel('Cutoff score').fill('65')
    await dialog.getByRole('button', { name: 'Apply cutoff' }).click()
    await expect(dialog).toHaveCount(0)
    await expect(page.locator('.cutoff-summary')).toBeVisible()
  }
  for (const checked of [true, false]) {
    await go('/settings')
    await page.getByLabel('Publish Round 01').setChecked(checked)
    await button('Save settings').click()
    await button('Confirm changes').click()
    await expect(page.getByRole('status')).toContainText('Settings saved')
    await page.reload()
    await expect(page.getByLabel('Publish Round 01')).toBeChecked({ checked })
    await checkPublication(student, checked)
    await go('/results')
    if (checked) {
      await expect(page.getByText('Round 01 results are published.', { exact: false })).toBeVisible()
      await expect(button('Apply cutoff')).toBeDisabled()
      await expect(button('Edit score').first()).toBeDisabled()
    } else {
      await expect(button('Apply cutoff')).toBeEnabled()
      await expect(button('Edit score').first()).toBeEnabled()
    }
  }

  await go('/candidates/users')
  await button('Add student').click()
  await dialog.getByLabel('Full name').fill('Test Candidate')
  await dialog.getByLabel('Email').fill('sample@example.com')
  await dialog.getByLabel('Registration number').fill('25BCE8976')
  await dialog.getByLabel('Mobile number').fill('9876543210')
  await dialog.getByRole('button', { name: 'Add student' }).click()
  await button('Edit profile').click()
  await page.getByLabel('Full name').fill('Updated Candidate')
  await button('Save profile').click()
  await expect(page.locator('dialog.modal')).toHaveCount(0)
  await expect(page.locator('.drawer')).toContainText('Updated Candidate')
  await button('Delete student').click()
  await button('Delete').click()
  await expect(dialog).toHaveCount(0)
  await go('/profile')
  await button('Log out of this session').click()
  await expect(button('Sign in as local admin')).toBeVisible()
  expect(errors).toEqual([])
}

await checkDetailRoutes()
const student = await localSignIn('local-student-112', 'student112@example.com')
const vite = await createServer({ server: { host: 'localhost', port: 8082, strictPort: true } })
let browser
try {
  await vite.listen()
  browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || 'chrome' })
  await checkPortal(await browser.newPage({ viewport: { width: 1280, height: 890 } }), student)
} finally {
  await signOut(student)
  await browser?.close()
  await vite.close()
}
