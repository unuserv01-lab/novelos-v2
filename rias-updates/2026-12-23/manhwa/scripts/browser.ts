import { chromium, type Page } from 'playwright-core'
import { readFile, mkdtemp, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { resolve, join } from 'node:path'
import { pathToFileURL } from 'node:url'
import { spawn } from 'node:child_process'
import { unzipSync } from 'fflate'
import assert from 'node:assert/strict'

const data = await mkdtemp(join(tmpdir(), 'novelos-browser-'))
const port = Number(process.env.BROWSER_TEST_PORT || 4381)
const url = 'http://127.0.0.1:' + port
const browser = await chromium.launch(
  process.env.CHROME_BIN ? { executablePath: process.env.CHROME_BIN } : { channel: 'chrome' },
)
const server = spawn(
  process.execPath,
  ['--import', 'tsx', 'server/main.ts', ...(process.env.TEST_DEV ? ['--dev'] : [])],
  {
    stdio: 'inherit',
    env: {
      ...process.env,
      PORT: String(port),
      NOVELOS_DATA: data,
      NOVELOS_TEXT_URL: '',
      NOVELOS_TEXT_TOKEN: '',
    },
  },
)
const errors: string[] = []
async function studio(page: Page, base: string) {
  page.setDefaultTimeout(10000)
  page.on('pageerror', (e) => errors.push(e.message))
  page.on('dialog', async (d) => d.accept())
  const select = (s: string) => page.locator(s)
  const byName = (name: string) => page.getByRole('button', { name, exact: true })
  await page.goto(base)
  await select('.card').first().waitFor()
  await page.waitForFunction(
    () =>
      document.querySelectorAll('canvas').length === 6 &&
      document.querySelector('canvas')!.getContext('2d')!.getImageData(200, 200, 1, 1).data[3] === 255,
  )
  assert.equal(await select('.card').count(), 6)
  await select('nav button').last().click()
  assert.match(await select('.dial').innerText(), /75,2/)
  assert.equal(await select('.finding').count(), 3)
  await byName('Tinjau posisi baru').click()
  await byName('Setujui perubahan').click()
  await byName('Tinjau ukuran 36 px').click()
  await byName('Setujui perubahan').click()
  await byName('Perbaiki jarak otomatis').click()
  assert.match(await select('.dial').innerText(), /100/)
  assert.equal(await select('.finding').count(), 0)
  await select('nav button').first().click()
  for (let i = 0; i < 6; i++) {
    await select('.card').nth(i).click()
    await byName('Setujui').click()
  }
  await byName('Ekspor').click()
  const file = page.waitForEvent('download')
  await byName('Panel berurutan · ZIP PNG').click()
  const z = unzipSync(await readFile(await (await file).path()))
  assert.equal(Object.keys(z).length, 6)
  for (const [i, img] of Object.values(z).entries()) {
    const png = Buffer.from(img)
    assert.equal(png.toString('ascii', 1, 4), 'PNG')
    assert.equal(png.readUInt32BE(16), 1080)
    assert.equal(png.readUInt32BE(20), [1176, 1176, 1144, 1240, 760, 1440][i])
  }
  await byName('Tutup').click()
  await page.reload()
  await select('.card').first().waitFor()
  assert.equal(await select('.card .good').count(), 6)
  if (base.startsWith('http')) {
    await select('[title="Riwayat versi"]').click()
    await byName('Simpan revisi ke server lokal').click()
    await page.getByText(/Pulihkan s1/).waitFor()
    await byName('Tutup').click()
  }
  await select('.card').first().click()
  const bubble = select('.handle').first()
  const box = (await bubble.boundingBox())!
  await page.mouse.move(box.x + 20, box.y + 18)
  await page.mouse.down()
  await page.mouse.move(box.x + 35, box.y + 38, { steps: 5 })
  await page.mouse.up()
  assert.equal(await select('.card .good').count(), 5)
  await select('[title="Urungkan"]').click()
  assert.equal(await select('.card .good').count(), 6)
  await select('[title="Duplikat panel"]').click()
  assert.equal(await select('.card').count(), 7)
  await select('[title="Hapus panel"]').click()
  assert.equal(await select('.card').count(), 6)
  await select('[title="Pecah panel"]').click()
  assert.equal(await select('.card').count(), 7)
  await select('.card').first().click()
  await select('[title="Gabung dengan berikutnya"]').click()
  assert.equal(await select('.card').count(), 6)
  await byName('Tambah panel').click()
  assert.equal(await select('.card').count(), 7)
  await byName('Komentar').click()
  await select('.comments textarea').fill('Cek kesinambungan')
  await byName('Simpan komentar').click()
  await page.locator('.comments .subbox').filter({ hasText: 'Cek kesinambungan' }).waitFor()
  await byName('Gambar').click()
  await select('.inspector input[type=file]').setInputFiles('src/art/peron-1.webp')
  await page.getByText(/Belum diperiksa/).waitFor()
  await select('.drawtools button').nth(1).click()
  await select('.mark').scrollIntoViewIfNeeded()
  const mark = (await select('.mark').boundingBox())!
  await page.mouse.move(mark.x + 40, mark.y + 35)
  await page.mouse.down()
  await page.mouse.move(mark.x + 100, mark.y + 90, { steps: 5 })
  await page.mouse.up()
  assert.equal(await select('.mark .zone').count(), 1)
  await select('.inspector input[type=checkbox]').check()
  await byName('Simpan anotasi').click()
  await page.getByText('Ada anotasi tersimpan.').waitFor()
  await byName('Tolak').click()
  await select('.badge.rejected').waitFor()
  await select('button.project').click()
  await byName('Episode dari scene').click()
  await byName('Buat blueprint').click()
  await select('.modal').waitFor({ state: 'detached' })
  assert.equal(await select('.placeholder').count(), 6)
  await page.setViewportSize({ width: 390, height: 844 })
  await byName('Panel').click()
  await select('.card').nth(2).click()
  await byName('Detail').last().click()
  await select('.inspector').waitFor()
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390)
  assert.deepEqual(errors, [])
  console.log('Lulus UI, drag, anotasi, revisi, enam PNG, scene dan seluler · ' + base.split(':')[0])
}
try {
  for (let n = 0; n < 100; n++) {
    if (
      await fetch(url)
        .then((r) => r.ok)
        .catch(() => false)
    )
      break
    await new Promise((r) => setTimeout(r, 150))
  }
  for (const base of [url, pathToFileURL(resolve('dist/index.html')).href]) {
    const context = await browser.newContext({
      viewport: { width: 1360, height: 860 },
      acceptDownloads: true,
      locale: 'id-ID',
    })
    await studio(await context.newPage(), base)
    await context.close()
  }
} finally {
  await browser.close()
  server.kill()
  await rm(data, { recursive: true, force: true })
}
