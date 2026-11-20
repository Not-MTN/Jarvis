// J.A.R.V.I.S. HUD preload bridge.
// Runs in an isolated world: renderer pages get a narrow, explicit IPC surface
// instead of full Node access. No filesystem or child_process is exposed.
const { contextBridge, ipcRenderer } = require('electron');

const ALLOWED_INVOKE = new Set([
  'get-ui-settings', 'save-ui-settings', 'jarvis-chat', 'relink-spotify', 'get-spotify-status'
]);

const ALLOWED_SEND = new Set([
  'media-control', 'hud-layout', 'set-ignore-mouse', 'control-window-act', 'system-action', 'open-control-app', 'ui-activity'
]);

function invoke(channel, ...args) {
  if (!ALLOWED_INVOKE.has(channel)) {
    return Promise.reject(new Error('Blocked IPC channel: ' + channel));
  }
  return ipcRenderer.invoke(channel, ...args);
}

function send(channel, ...args) {
  if (ALLOWED_SEND.has(channel)) ipcRenderer.send(channel, ...args);
}

function on(channel, listener) {
  const wrapped = (_event, ...args) => listener(_event, ...args);
  ipcRenderer.on(channel, wrapped);
  return () => ipcRenderer.removeListener(channel, wrapped);
}

function once(channel, listener) {
  ipcRenderer.once(channel, (_event, ...args) => listener(_event, ...args));
}

contextBridge.exposeInMainWorld('jarvisIpc', {
  invoke,
  send,
  on,
  once,
  removeListener: (channel, listener) => ipcRenderer.removeListener(channel, listener)
});

contextBridge.exposeInMainWorld('jarvisBridge', {
  isElectron: true,
  platform: process.platform,
  version: process.versions.electron
});
