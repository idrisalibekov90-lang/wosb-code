const { app, BrowserWindow, ipcMain, dialog } = require('electron');
const path = require('path');
const fs = require('fs');
const { spawn } = require('child_process');
const http = require('http');

const isDev = !app.isPackaged;
const BACKEND_PORT = Number(process.env.WOSB_DESKTOP_PORT || 8765);
const BACKEND_HOST = '127.0.0.1';
const BACKEND_URL = `http://${BACKEND_HOST}:${BACKEND_PORT}`;

let mainWindow = null;
let backendProcess = null;
let backendStartedByApp = false;

function log(...args) {
  const line = `[${new Date().toISOString()}] ${args.join(' ')}\n`;
  try {
    const logPath = path.join(app.getPath('userData'), 'wosb-desktop.log');
    fs.appendFileSync(logPath, line, 'utf8');
  } catch (_) {}
  console.log(...args);
}

function wait(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function checkBackend() {
  return new Promise((resolve) => {
    const req = http.get(`${BACKEND_URL}/api/health`, (res) => {
      let data = '';
      res.on('data', (c) => (data += c));
      res.on('end', () => {
        try {
          const j = JSON.parse(data);
          resolve(!!j.ok);
        } catch {
          resolve(false);
        }
      });
    });
    req.on('error', () => resolve(false));
    req.setTimeout(1500, () => {
      req.destroy();
      resolve(false);
    });
  });
}

async function waitForBackend(maxMs = 25000) {
  const start = Date.now();
  while (Date.now() - start < maxMs) {
    if (await checkBackend()) return true;
    await wait(400);
  }
  return false;
}

function getBackendCommand() {
  // Packaged layout: resources/backend/wosb_backend.exe (PyInstaller onefile)
  if (app.isPackaged) {
    const exePath = path.join(process.resourcesPath, 'backend', 'wosb_backend.exe');
    if (fs.existsSync(exePath)) {
      return { cmd: exePath, args: [], cwd: path.dirname(exePath) };
    }
    // fallback: bundled python script
    const scriptPath = path.join(process.resourcesPath, 'backend', 'server.py');
    if (fs.existsSync(scriptPath)) {
      return { cmd: process.env.WOSB_PYTHON || 'python', args: [scriptPath], cwd: path.dirname(scriptPath) };
    }
    return null;
  }

  // Dev: run python server.py from source
  const scriptPath = path.join(__dirname, 'backend', 'server.py');
  const cwd = path.join(__dirname, '..'); // wosb_cli root for agent_core import
  const py = process.env.WOSB_PYTHON || 'python';
  return { cmd: py, args: [scriptPath], cwd };
}

function spawnBackendWith(cmd, args, cwd) {
  const env = { ...process.env, WOSB_DESKTOP_PORT: String(BACKEND_PORT), WOSB_DESKTOP_HOST: BACKEND_HOST };
  const proc = spawn(cmd, args, {
    cwd,
    env,
    stdio: ['ignore', 'pipe', 'pipe'],
    windowsHide: true,
  });
  proc.stdout.on('data', (d) => log('[backend]', d.toString().trim()));
  proc.stderr.on('data', (d) => log('[backend:err]', d.toString().trim()));
  proc.on('exit', (code, signal) => {
    log('Backend exited', code, signal);
    if (backendProcess === proc) backendProcess = null;
  });
  proc.on('error', (err) => log('Backend spawn error:', err.message));
  return proc;
}

async function startBackend() {
  const already = await checkBackend();
  if (already) {
    log('Backend already running on', BACKEND_URL);
    return { ok: true, reused: true };
  }

  const cmdInfo = getBackendCommand();
  if (!cmdInfo) {
    throw new Error('Backend executable not found. Rebuild the app.');
  }

  // In dev on Windows, "python" may be missing while "py -3" exists.
  const candidates = [];
  if (app.isPackaged) {
    candidates.push(cmdInfo);
  } else {
    const scriptPath = cmdInfo.args[cmdInfo.args.length - 1];
    const cwd = cmdInfo.cwd;
    const preferred = process.env.WOSB_PYTHON;
    if (preferred) candidates.push({ cmd: preferred, args: [scriptPath], cwd });
    candidates.push({ cmd: 'python', args: [scriptPath], cwd });
    candidates.push({ cmd: 'py', args: ['-3', scriptPath], cwd });
    candidates.push({ cmd: 'py', args: [scriptPath], cwd });
  }

  let lastErr = null;
  for (const c of candidates) {
    try {
      log('Starting backend:', c.cmd, c.args.join(' '), 'cwd=', c.cwd);
      backendProcess = spawnBackendWith(c.cmd, c.args, c.cwd);
      backendStartedByApp = true;
      const ready = await waitForBackend(12000);
      if (ready) return { ok: true, reused: false };
      // stop failed attempt
      try { if (backendProcess) backendProcess.kill(); } catch (_) {}
      backendProcess = null;
      lastErr = new Error(`Backend did not start using ${c.cmd}`);
    } catch (e) {
      lastErr = e;
    }
  }

  throw lastErr || new Error('Backend did not start. Check Python dependencies (flask, flask-cors, requests).');
}

function stopBackend() {
  if (backendProcess && backendStartedByApp) {
    try {
      log('Stopping backend...');
      if (process.platform === 'win32') {
        // taskkill to be sure child tree dies
        spawn('taskkill', ['/pid', String(backendProcess.pid), '/T', '/F'], { windowsHide: true, stdio: 'ignore' });
      } else {
        backendProcess.kill('SIGTERM');
      }
    } catch (e) {
      log('Failed to stop backend:', e.message);
    }
    backendProcess = null;
  }
}

async function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1360,
    height: 860,
    minWidth: 980,
    minHeight: 640,
    backgroundColor: '#0f172a',
    title: 'WOSB Code',
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
  });

  mainWindow.on('closed', () => { mainWindow = null; });
  await mainWindow.loadFile(path.join(__dirname, 'renderer', 'index.html'));
}

app.whenReady().then(async () => {
  try {
    await startBackend();
  } catch (e) {
    log('Backend start failed:', e.message);
    // Still open window so user sees error in UI
  }

  await createWindow();

  app.on('activate', async () => {
    if (BrowserWindow.getAllWindows().length === 0) await createWindow();
  });
});

app.on('before-quit', () => {
  stopBackend();
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});

// IPC
ipcMain.handle('select-folder', async () => {
  const win = BrowserWindow.getFocusedWindow() || mainWindow;
  const res = await dialog.showOpenDialog(win, {
    title: 'Выберите рабочую папку',
    properties: ['openDirectory', 'createDirectory'],
  });
  if (res.canceled || !res.filePaths.length) return null;
  return res.filePaths[0];
});

ipcMain.handle('get-app-info', async () => {
  return {
    version: app.getVersion(),
    isDev,
    backendUrl: BACKEND_URL,
    platform: process.platform,
  };
});

ipcMain.handle('open-external-path', async (_e, targetPath) => {
  if (!targetPath) return false;
  const { shell } = require('electron');
  await shell.openPath(targetPath);
  return true;
});
