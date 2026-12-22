import AxeBuilder from '@axe-core/playwright'
import { expect, type Page, test } from '@playwright/test'

const QUESTION = 'বৃষ্টির দিনে কী রান্না করা যায়?'

const shot = (page: Page, name: string) =>
  page.screenshot({ path: `shots/${test.info().project.name}-${name}.png` })

const noViolations = async (page: Page) =>
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([])

/** Opens Adda on a device with these voices. What it says is kept in window.spoken. */
async function openWithVoices(page: Page, languages: string[]) {
  await page.addInitScript((languages) => {
    const spoken: { text: string; lang: string }[] = []
    const voices = languages.map((lang) => ({ lang, localService: true, name: lang }))
    class Utterance {
      lang = ''
      voice = null
      constructor(public text: string) {}
    }
    Object.assign(window, { spoken })
    Object.defineProperty(window, 'SpeechSynthesisUtterance', { value: Utterance })
    Object.defineProperty(window, 'speechSynthesis', {
      value: {
        getVoices: () => voices,
        cancel: () => {},
        speak: ({ text, lang }: Utterance) => text && spoken.push({ text, lang }),
      },
    })
  }, languages)
  await page.request.post('/api/login', { data: { code: 'e2e-access-code' } })
  await page.goto('/')
}

const spoken = (page: Page) =>
  page.evaluate(() => (window as unknown as { spoken: { text: string; lang: string }[] }).spoken)

test('talking fills the message box and the reply is read aloud', async ({ page, context }) => {
  await context.grantPermissions(['microphone'])
  await openWithVoices(page, ['en-US', 'bn_BD'])
  await page.getByLabel('Read aloud').check()
  await page.getByRole('button', { name: 'Talk', exact: true }).click()
  await expect(page.getByText('Listening')).toBeVisible()
  await expect(page.getByText('0:02')).toBeVisible()
  await shot(page, 'listening')
  await noViolations(page)
  await page.getByRole('button', { name: 'Finish talking' }).click()
  await expect(page.getByLabel('Your message')).toHaveValue(QUESTION)
  await expect(page.getByText('Bangla speech is experimental')).toBeVisible()
  await shot(page, 'heard')
  await noViolations(page)

  await page.getByRole('button', { name: 'Send' }).click()
  await expect(page.getByRole('button', { name: 'Stop reading' })).toBeVisible()
  const said = await spoken(page)
  expect(said.map(({ lang }) => lang)).toEqual(['bn_BD', 'bn_BD', 'bn_BD'])
  expect(said[2].text).toBe('বৃষ্টির দিনে খিচুড়ি আর বেগুন ভাজা দারুণ জমে।')
  await shot(page, 'reading')
  await noViolations(page)
  await page.getByRole('button', { name: 'Stop reading' }).click()
  await page.getByRole('button', { name: 'Listen', exact: true }).click()
  expect(await spoken(page)).toHaveLength(6)
})

test('a formatted reply is read without its marks', async ({ page }) => {
  await openWithVoices(page, ['en-US'])
  await page.getByLabel('Your message').fill('How do I cook khichuri?')
  await page.getByRole('button', { name: 'Send' }).click()
  await page.getByRole('button', { name: 'Listen', exact: true }).click()
  const said = (await spoken(page)).map(({ text }) => text)
  expect(said).toContain('Rice, 2 cups')
  expect(said).toContain('Run timer 25 or read a recipe.')
  expect(said.join(' ')).not.toMatch(/[|*`[\]]|https?:|---|tracker/)
})

test('cancelling a recording writes nothing', async ({ page, context }) => {
  await context.grantPermissions(['microphone'])
  await openWithVoices(page, [])
  const sent: string[] = []
  page.on('request', (request) => sent.push(new URL(request.url()).pathname))
  await page.getByRole('button', { name: 'Talk', exact: true }).click()
  await page.getByRole('button', { name: 'Cancel' }).click()
  await expect(page.getByRole('button', { name: 'Talk', exact: true })).toBeEnabled()
  await expect(page.getByLabel('Your message')).toHaveValue('')
  expect(sent).not.toContain('/api/speech')
})

test('a blocked microphone and a missing Bangla voice are explained', async ({ page }) => {
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = () =>
      Promise.reject(new DOMException('', 'NotAllowedError'))
  })
  await openWithVoices(page, ['en-US'])
  await page.getByRole('button', { name: 'Talk', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('Allow the microphone')
  await page.locator('.welcome').getByRole('button', { name: QUESTION }).click()
  await page.getByRole('button', { name: 'Listen', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('no Bangla voice')
  expect(await spoken(page)).toEqual([])
})
