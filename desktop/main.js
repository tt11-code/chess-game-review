// The window. Everything else happens in the Python server it starts.
const { app, BrowserWindow, Menu, dialog } = require('electron')
const { spawn } = require('node:child_process')
const fs = require('node:fs')
const path = require('node:path')

const exe = process.platform === 'win32' ? '.exe' : ''
const data = app.getPath('userData')
const logFile = path.join(data, 'server.log')
const page = (text) => `data:text/html,${encodeURIComponent(`<title>Game Review</title>
  <body style="background:#2b2925;color:#b5b0a7;font:16px system-ui;display:grid;place-items:center;height:95vh">${text}`)}`

let server
let win
let address

function startServer() {
  fs.mkdirSync(data, { recursive: true })
  const log = fs.openSync(logFile, 'w')
  server = spawn(path.join(process.resourcesPath, 'server', `game-review-server${exe}`), [], {
    env: { ...process.env, GAME_REVIEW_DATA: data, STOCKFISH_PATH: path.join(process.resourcesPath, 'engine', `stockfish${exe}`) },
    stdio: ['pipe', 'pipe', log], // the server stops when its input closes, even if this app crashes
    windowsHide: true,
  })
  return new Promise((resolve, reject) => {
    server.once('error', reject)
    server.once('exit', () => reject(new Error('The analysis server stopped.')))
    server.stdout.once('data', (line) => resolve(String(line).trim()))
  })
}

function failed(error) {
  dialog.showErrorBox('Game Review could not start', `${error.message}\n\nDetails are in ${logFile}`)
  app.exit(1)
}

async function mayClose() {
  const state = await fetch(`${address}/api/bulk`, { signal: AbortSignal.timeout(2000) }).then((r) => r.json()).catch(() => null)
  if (!state?.left && !state?.busy) return true
  const { response } = await dialog.showMessageBox(win, {
    type: 'question', message: 'Games are still being reviewed. Close anyway?',
    detail: 'Finished games are kept. The one being analysed now would have to start again.',
    buttons: ['Close anyway', 'Keep reviewing'], defaultId: 1, cancelId: 1,
  })
  return response === 0
}

async function start() {
  if (process.platform !== 'darwin') Menu.setApplicationMenu(null) // a Mac needs its menu for copy and paste
  win = new BrowserWindow({ width: 1320, height: 900, minWidth: 420, minHeight: 500, backgroundColor: '#2b2925', title: 'Game Review' })
  win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  win.webContents.on('will-navigate', (event, url) => { if (new URL(url).origin !== address) event.preventDefault() })
  let asking = false
  win.on('close', (event) => {
    if (!address) return
    event.preventDefault()
    if (asking) return
    asking = true
    mayClose().then((yes) => { asking = false; if (yes) win.destroy() })
  })
  win.loadURL(page('Starting…'))
  try {
    address = await startServer()
  } catch (error) {
    return failed(error)
  }
  if (win.isDestroyed()) return
  server.once('exit', () => { if (!win.isDestroyed()) win.loadURL(page('Game Review has stopped. Close this window and open it again.')) })
  win.loadURL(address)
}

if (!app.requestSingleInstanceLock()) app.quit()
else {
  app.on('second-instance', () => {
    if (win.isMinimized()) win.restore()
    win.focus()
  })
  app.on('window-all-closed', () => app.quit())
  app.on('quit', () => server?.kill())
  app.whenReady().then(start)
}
