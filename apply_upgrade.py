import os, re

# 1. Upgrade index.html with QR Login + Phone Login + Clean Auth Box
idx_path = r"C:\Jarvis\hud_app\index.html"
with open(idx_path, "r", encoding="utf-8", errors="ignore") as f:
    idx = f.read()

qr_auth_html = """<!-- Telethon Personal Account Login (QR Code + Phone Code) -->
          <div id="hudTgAuthBox" style="background:rgba(14,165,233,0.14);border:1px solid rgba(56,189,248,0.45);border-radius:10px;padding:7px;display:flex;flex-direction:column;gap:5px;">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <span id="hudTgAuthStatus" class="mono" style="font-size:9px;color:#38BDF8;line-height:1.3;">Link Personal Telegram (QR or Phone)</span>
              <button class="nav-btn active" style="height:22px;padding:0 8px;font-size:9.5px;background:#10B981;color:#020617;border:none;" onclick="hudStartQrLogin()">QR Login</button>
            </div>
            <img id="hudTgQrImg" class="hidden" style="width:125px;height:125px;margin:4px auto;border-radius:8px;border:2px solid #00F0FF;background:#FFF;padding:4px;" />
            <div style="display:flex;gap:4px;">
              <input id="hudTgPhoneInp" class="inp-hud" style="padding:4px 6px;font-size:10px;flex:1;" placeholder="+98... / +90..." />
              <button class="nav-btn active" style="height:22px;padding:0 7px;font-size:9.5px;" onclick="hudSendTgCode()">Send Code</button>
            </div>
            <div style="display:flex;gap:4px;">
              <input id="hudTgCodeInp" class="inp-hud" style="padding:4px 6px;font-size:10px;width:68px;" placeholder="5-Digit" />
              <input id="hudTg2faInp" type="password" class="inp-hud" style="padding:4px 6px;font-size:10px;flex:1;" placeholder="2FA Pass (if set)" />
              <button class="nav-btn active" style="height:22px;padding:0 7px;font-size:9.5px;" onclick="hudVerifyTgCode()">Verify</button>
            </div>
          </div>"""

# Remove any broken/duplicate hudTgAuthBox if present, then insert cleanly above hudTgSearch
idx = re.sub(r'<!--[^>]*Telethon[^>]*-->\s*<div id="hudTgAuthBox"[\s\S]*?</div>\s*</div>\s*</div>', '', idx)
if 'id="hudTgAuthBox"' not in idx:
    idx = idx.replace('<input id="hudTgSearch"', qr_auth_html + '\n          <input id="hudTgSearch"')

qr_js = """
async function hudStartQrLogin() {
  document.getElementById('hudTgAuthStatus').textContent = 'Generating QR Code...';
  const r = await fetch('http://127.0.0.1:17780/api/telegram_qr_login', { method: 'POST' });
  const d = await r.json();
  document.getElementById('hudTgAuthStatus').textContent = d.status || '';
  if (d.qr_url) {
    const img = document.getElementById('hudTgQrImg');
    img.src = 'https://api.qrserver.com/v1/create-qr-code/?size=160x160&data=' + encodeURIComponent(d.qr_url);
    img.classList.remove('hidden');
  }
}
"""
if "hudStartQrLogin" not in idx:
    idx = idx.replace("function renderHudTelegramUI()", qr_js + "\nfunction renderHudTelegramUI()")

ws_auth_sync = """
        if (st.tgAuth) {
          const ab = document.getElementById('hudTgAuthBox');
          if (ab) ab.classList.toggle('hidden', Boolean(st.tgAuth.authorized));
        }
"""
if "st.tgAuth" not in idx:
    idx = idx.replace("if (st.telegramThreads)", ws_auth_sync + "\n        if (st.telegramThreads)")

with open(idx_path, "w", encoding="utf-8") as f:
    f.write(idx)

# 2. Upgrade control.html with GitHub Auto-Sync & Arena AI Live Bridge
ctl_path = r"C:\Jarvis\hud_app\control.html"
with open(ctl_path, "r", encoding="utf-8", errors="ignore") as f:
    ctl = f.read()

arena_html = """
          <div style="border-top:1px solid rgba(255,255,255,0.1);padding-top:8px;margin-top:4px;display:flex;flex-direction:column;gap:6px;">
            <span class="mono" style="font-size:11px;font-weight:800;color:#00F0FF;">GITHUB REPO &amp; ARENA AI AUTO-SYNC BRIDGE</span>
            <div style="display:flex;gap:6px;">
              <button class="btn btn-primary flex-1" onclick="gitSyncAct('init_and_push')">1. Init &amp; Push C:\\Jarvis to GitHub</button>
              <button class="btn flex-1" onclick="gitSyncAct('pull')">Pull Latest from GitHub</button>
            </div>
            <button class="btn w-full" onclick="gitSyncAct('export_arena')">2. Copy Full Jarvis Codebase Prompt for Arena AI</button>
            <textarea id="arenaPatchInp" rows="3" class="inp mono" placeholder="3. Paste Arena AI code output here to auto-apply to C:\\Jarvis &amp; push to GitHub..."></textarea>
            <button class="btn btn-primary w-full" onclick="applyArenaPatchUI()">Apply Arena AI Upgrade to PC &amp; GitHub</button>
            <div id="gitSyncStatusBox" class="mono" style="font-size:10.5px;color:#34D399;">Ready to sync with GitHub &amp; Arena AI.</div>
          </div>
"""

if "arenaPatchInp" not in ctl:
    ctl = ctl.replace('<div id="ghReposBox" style="background:#02050D;border-radius:12px;padding:10px;flex:1;overflow-y:auto;font-size:11.5px;"></div>', arena_html)

arena_js = """
async function gitSyncAct(action) {
  await saveGitHubCredentials();
  const box = document.getElementById('gitSyncStatusBox');
  box.textContent = 'Running ' + action + '...';
  const r = await fetch('http://127.0.0.1:17780/api/git_sync', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action, repoName: 'jarvis-os' })
  });
  const d = await r.json();
  box.textContent = d.message || 'Done!';
}
async function applyArenaPatchUI() {
  const patch = document.getElementById('arenaPatchInp').value;
  if (!patch.trim()) return;
  const box = document.getElementById('gitSyncStatusBox');
  box.textContent = 'Applying Arena AI patch & pushing to GitHub...';
  const r = await fetch('http://127.0.0.1:17780/api/git_sync', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action: 'apply_arena', patch })
  });
  const d = await r.json();
  box.textContent = d.message || 'Applied!';
}
"""
if "gitSyncAct" not in ctl:
    ctl = ctl.replace("async function saveGitHubCredentials()", arena_js + "\nasync function saveGitHubCredentials()")

with open(ctl_path, "w", encoding="utf-8") as f:
    f.write(ctl)

print("SUCCESS: Upgraded index.html (QR + Phone Telegram Auth) and control.html (GitHub + Arena AI Bridge)!")