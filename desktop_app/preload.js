const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('wosbDesktop', {
  selectFolder: () => ipcRenderer.invoke('select-folder'),
  getAppInfo: () => ipcRenderer.invoke('get-app-info'),
  openPath: (p) => ipcRenderer.invoke('open-external-path', p),
});
