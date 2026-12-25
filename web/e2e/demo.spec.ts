import AxeBuilder from '@axe-core/playwright'
import { expect, type Page, test } from '@playwright/test'

test.use({ baseURL: 'http://127.0.0.1:8002' })

const shot = (page: Page, name: string) =>
  page.screenshot({ path: `shots/${test.info().project.name}-demo-${name}.png` })

async function checkPage(page: Page) {
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([])
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )
  expect(overflow).toBe(0)
}

test('a visitor can try the demo, and leaving deletes the chats', async ({
  page,
  browser,
  isMobile,
}) => {
  await page.goto('/')
  await expect(page.getByLabel('Access code')).toHaveCount(0)
  await expect(page.getByText('Please write nothing private')).toBeVisible()
  await shot(page, 'door')
  await checkPage(page)
  await page.getByRole('button', { name: 'Try Adda' }).click()
  await expect(page.getByText('Public demo:')).toBeVisible()
  await shot(page, 'welcome')
  await checkPage(page)
  await page.getByRole('button', { name: 'What is the highest late charge' }).click()
  await expect(page.getByText('[1] library-handbook.pdf, page')).toBeVisible()
  await page.reload()
  await expect(page.getByText('[1] library-handbook.pdf, page')).toBeVisible()

  const other = await (await browser.newContext({ baseURL: 'http://127.0.0.1:8002' })).newPage()
  await other.goto('/')
  await other.getByRole('button', { name: 'Try Adda' }).click()
  await expect(other.getByText('Public demo:')).toBeVisible()
  expect(await (await other.request.get('/api/conversations')).json()).toEqual([])

  if (isMobile) await page.getByRole('button', { name: 'Chats', exact: true }).click()
  await expect(page.getByText('housing-rules.pdf', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Add a PDF or text file' })).toHaveCount(0)
  await shot(page, 'menu')
  await page.getByRole('button', { name: 'Leave and delete' }).click()
  await expect(page.getByRole('button', { name: 'Try Adda' })).toBeVisible()
  expect((await page.request.get('/api/conversations')).status()).toBe(401)
})
