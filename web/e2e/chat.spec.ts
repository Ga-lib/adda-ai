import AxeBuilder from '@axe-core/playwright'
import { expect, type Page, test } from '@playwright/test'

const CODE = 'e2e-access-code'
const QUESTION = 'বৃষ্টির দিনে কী রান্না করা যায়?'

const shot = (page: Page, name: string) =>
  page.screenshot({ path: `shots/${test.info().project.name}-${name}.png` })

async function openChat(page: Page) {
  await page.request.post('/api/login', { data: { code: CODE } })
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'কী নিয়ে আড্ডা হবে?' })).toBeVisible()
}

async function send(page: Page, text: string) {
  await page.getByLabel('Your message').fill(text)
  await page.getByRole('button', { name: 'Send' }).click()
}

async function checkPage(page: Page) {
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([])
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )
  expect(overflow).toBe(0)
}

test('the access code opens Adda and logging out closes it', async ({ page, isMobile }) => {
  await page.goto('/')
  const code = page.getByLabel('Access code')
  await code.fill('wrong-code')
  await page.getByRole('button', { name: 'Open Adda' }).click()
  await expect(page.getByRole('alert')).toContainText('not right')
  await shot(page, 'login')
  await checkPage(page)

  await code.fill(CODE)
  await page.getByRole('button', { name: 'Open Adda' }).click()
  await expect(page.getByLabel('Your message')).toBeVisible()
  if (isMobile) await page.getByRole('button', { name: 'Chats', exact: true }).click()
  await page.getByRole('button', { name: 'Log out' }).click()
  await expect(code).toBeVisible()
  await page.reload()
  await expect(code).toBeVisible()
})

test('a Bangla reply streams in and is still there after a reload', async ({ page }) => {
  await openChat(page)
  await shot(page, 'welcome')
  await checkPage(page)
  await page.getByRole('button', { name: QUESTION }).click()
  await expect(page.getByText('Adda is thinking')).toBeVisible()
  await shot(page, 'waiting')
  await expect(page.getByText('দারুণ জমে।')).toBeVisible()
  await expect(page.locator('strong')).toHaveText('খিচুড়ি')
  await expect(page.getByRole('button', { name: 'Send' })).toBeVisible()
  await page.reload()
  await expect(page.locator('.user')).toContainText(QUESTION)
  await expect(page.getByText('দারুণ জমে।')).toBeVisible()
})

test('formatted replies are readable, and images are never loaded', async ({ page }) => {
  const outside: string[] = []
  page.on('request', (request) => {
    if (!request.url().startsWith('http://127.0.0.1:8001')) outside.push(request.url())
  })
  await openChat(page)
  await send(page, 'How do I cook khichuri?')
  await expect(page.getByRole('link', { name: 'a recipe' })).toHaveAttribute('rel', 'noreferrer')
  await expect(page.getByRole('button', { name: 'Send' })).toBeVisible()
  await expect(page.locator('.assistant img')).toHaveCount(0)
  expect(outside).toEqual([])
  await shot(page, 'reply')
  await checkPage(page)
  await page.emulateMedia({ colorScheme: 'dark' })
  await shot(page, 'reply-dark')
  await checkPage(page)
})

test('Stop keeps the part that arrived', async ({ page }) => {
  await openChat(page)
  await send(page, 'a slow answer please')
  await expect(page.locator('.assistant')).toContainText('word word')
  await page.getByRole('button', { name: 'Stop' }).click()
  await expect(page.getByRole('button', { name: 'Send' })).toBeVisible()
  await expect(page.getByRole('alert')).toHaveCount(0)
  await page.waitForTimeout(500)
  await page.reload()
  await expect(page.locator('.assistant')).toContainText('word word')
})

test('a reached limit is explained', async ({ page }) => {
  await openChat(page)
  await send(page, 'limit')
  await expect(page.getByRole('alert')).toContainText('Try again in 7 seconds')
  await expect(page.getByText('Adda is thinking')).toHaveCount(0)
})

test('an unsent message is given back when the connection fails', async ({ page }) => {
  await openChat(page)
  await page.route('**/api/chat', (route) => route.abort())
  await send(page, 'Keep my words')
  await expect(page.getByRole('alert')).toContainText('can’t be reached')
  await expect(page.getByLabel('Your message')).toHaveValue('Keep my words')
})

test('chats can be opened from the list and with the back button', async ({ page, isMobile }) => {
  await openChat(page)
  const title = `${test.info().project.name} list test`
  await send(page, title)
  await expect(page.locator('.assistant')).toContainText('simple plan')
  await expect(page.getByRole('button', { name: 'Send' })).toBeVisible()
  const showList = async () => {
    if (isMobile) await page.getByRole('button', { name: 'Chats', exact: true }).click()
  }
  await showList()
  await expect(page.getByRole('button', { name: title })).toBeVisible()
  if (isMobile) await page.waitForTimeout(300)
  await shot(page, 'list')
  await checkPage(page)
  await page.getByRole('button', { name: 'New chat' }).click()
  await expect(page.getByRole('heading', { name: 'কী নিয়ে আড্ডা হবে?' })).toBeVisible()
  await showList()
  await page.getByRole('button', { name: title }).click()
  await expect(page.locator('.user')).toContainText(title)
  await page.goBack()
  await expect(page.getByRole('heading', { name: 'কী নিয়ে আড্ডা হবে?' })).toBeVisible()
})

test('answers from a file cite the page, and removing the file removes it', async ({
  page,
  isMobile,
}) => {
  await openChat(page)
  const showList = async () => {
    if (isMobile) await page.getByRole('button', { name: 'Chats', exact: true }).click()
  }
  await showList()
  await page.getByTestId('file').setInputFiles({
    name: 'photo.png',
    mimeType: 'image/png',
    buffer: Buffer.from('x'),
  })
  await expect(page.getByRole('alert')).toContainText('PDF and text files')
  await page.getByTestId('file').setInputFiles('../tests/files/library-handbook.pdf')
  await expect(page.getByText('library-handbook.pdf')).toBeVisible()
  await expect(page.getByRole('alert')).toHaveCount(0)
  if (isMobile) await page.waitForTimeout(300)
  await shot(page, 'files')
  await checkPage(page)
  if (isMobile) await page.keyboard.press('Escape')

  // Off at first: it leaves out the other tools.
  await expect(page.getByLabel('Answer from my files')).not.toBeChecked()
  await page.getByLabel('Answer from my files').check()
  await send(page, 'How much is a colour print?')
  const source = page.getByText('[1] library-handbook.pdf, page 8')
  await expect(source).toBeVisible()
  await expect(page.getByRole('button', { name: 'Send' })).toBeVisible()
  await page.reload()
  await source.click()
  await expect(page.getByText('12 taka in colour')).toBeVisible()
  await shot(page, 'sources')
  await checkPage(page)

  page.on('dialog', (dialog) => dialog.accept())
  await showList()
  await page.getByRole('button', { name: 'Remove library-handbook.pdf' }).click()
  await expect(page.getByLabel('Answer from my files')).toHaveCount(0)
  await page.reload()
  await expect(page.locator('.assistant')).toContainText('12 taka')
  await expect(source).toHaveCount(0)
})
