import AxeBuilder from '@axe-core/playwright'
import { expect, type Page, test } from '@playwright/test'

const shot = (page: Page, name: string) =>
  page.screenshot({ path: `shots/${test.info().project.name}-${name}.png` })

const noViolations = async (page: Page) =>
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([])

async function ask(page: Page, text: string) {
  await page.request.post('/api/login', { data: { code: 'e2e-access-code' } })
  await page.goto('/')
  await page.getByLabel('Your message').fill(text)
  await page.getByRole('button', { name: 'Send' }).click()
}

async function runProgram(page: Page, name: string) {
  test.setTimeout(90_000)
  await ask(page, name)
  await page.getByRole('button', { name: 'Run', exact: true }).click()
}
const slow = { timeout: 40_000 }

test('a remembered fact can be seen and forgotten', async ({ page, isMobile }) => {
  await ask(page, 'Please remember that I drink tea without sugar')
  await expect(page.getByText('Remembered: Drinks tea without sugar')).toBeVisible()
  await expect(page.getByText('I will remember that.')).toBeVisible()
  if (isMobile) await page.getByRole('button', { name: 'Chats', exact: true }).click()
  await page.getByText('Memory (1)').click()
  await expect(page.getByRole('button', { name: 'Forget Drinks tea' })).toBeVisible()
  if (isMobile) await page.waitForTimeout(300)
  await shot(page, 'memory')
  await noViolations(page)
  page.on('dialog', (dialog) => dialog.accept())
  await page.getByRole('button', { name: 'Forget Drinks tea' }).click()
  await expect(page.getByText('Memory (0)')).toBeVisible()
})

test('a Python program runs and shows its output', async ({ page }) => {
  await runProgram(page, 'python sum')
  await expect(page.getByLabel('Output')).toHaveText('Total 45', slow)
  await expect(page.getByText('Finished.')).toBeVisible()
  await shot(page, 'python')
  await noViolations(page)
})

test('an endless loop is stopped and the page keeps working', async ({ page }) => {
  await runProgram(page, 'python endless')
  await expect(page.getByText('Running')).toBeVisible(slow)
  const started = Date.now()
  await page.getByLabel('Your message').fill('still here')
  await expect(page.getByText('Stopped after 10 seconds.')).toBeVisible(slow)
  expect(Date.now() - started).toBeLessThan(15_000)
})

test('endless output is cut short', async ({ page }) => {
  await runProgram(page, 'python flood')
  await expect(page.getByLabel('Output')).toContainText('left out', slow)
  await page.getByRole('button', { name: 'Stop program' }).click()
  await expect(page.getByText('Stopped.', { exact: true })).toBeVisible()
})

test('a program cannot reach the network, the cookies or the chats', async ({ page }) => {
  test.setTimeout(90_000)
  await ask(page, 'python escape')
  const run = page.getByRole('button', { name: 'Run', exact: true })
  await expect(run).toBeVisible()
  await expect(page.getByRole('button', { name: 'Listen' })).toBeVisible()
  const asked: string[] = []
  page.context().on('request', (request) => asked.push(new URL(request.url()).pathname))
  await run.click()
  const output = page.getByLabel('Output')
  await expect(output).toContainText('finished', slow)
  await expect(output).not.toContainText('OPEN')
  expect(asked).toContain('/pyodide/pyodide.asm.wasm') // the worker's requests are seen here
  expect(asked.filter((path) => path.startsWith('/api/'))).toEqual([])
})

test('a mistake in a program is shown', async ({ page }) => {
  await runProgram(page, 'python mistake')
  await expect(page.getByLabel('Output')).toContainText('numpy', slow)
})
