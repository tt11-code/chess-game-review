// Drives the packaged app: npm run check -- <path to the app's program> [screenshot]
import assert from 'node:assert/strict'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { _electron } from 'playwright-core'

const [program, screenshot] = process.argv.slice(2)
const args = [`--user-data-dir=${mkdtempSync(join(tmpdir(), 'game-review-'))}`, ...(process.platform === 'linux' ? ['--no-sandbox'] : [])]
const app = await _electron.launch({ executablePath: program, args, timeout: 90_000 })
const page = await app.firstWindow()
await page.waitForSelector('.topbar', { timeout: 90_000 })
await page.click('text=Paste a PGN')
await page.fill('#pgn', '1. e4 e5 2. Bc4 Nc6 3. Qh5 Nf6 4. Qxf7# 1-0')
await page.click('text=Review this game')
await page.waitForSelector('.review', { timeout: 120_000 })
await page.keyboard.press('End')
assert.match(await page.locator('.card').innerText(), /Checkmate/)
await page.waitForTimeout(500)
if (screenshot) await page.screenshot({ path: screenshot })
const address = new URL(page.url()).origin
await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].close())
await app.waitForEvent('close', { timeout: 15_000 }).catch(() => {})
await new Promise((resolve) => setTimeout(resolve, 2000))
await assert.rejects(fetch(address), 'the server should stop with the app')
console.log('The packaged app works.')
