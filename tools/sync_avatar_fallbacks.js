/* Regenerate the offline classic avatar from the shared gallery renderer.
 * Run after changing the model: node tools/sync_avatar_fallbacks.js
 */
'use strict';
const fs = require('fs');
const path = require('path');
const root = path.resolve(__dirname, '..');
const shared = require(path.join(root, 'hud_app', 'jarvis-shared.js'));
const render = (size, uid) => shared.avatarSvg('classic', shared.skinColor('classic'), size, { uid });

fs.writeFileSync(path.join(root, 'hud_app', 'avatar-classic.svg'), render(240, 'static') + '\n');
// An external SVG image cannot inherit the HUD's compact-state CSS. Generate
// a head-only image from the same model for the rare image-only fallback.
let headOnly = render(240, 'static_head');
for (const part of ['robot-arms', 'robot-torso']) {
  const group = `<g class="${part}">`;
  if (!headOnly.includes(group)) throw new Error(`Avatar fallback group missing: ${part}`);
  headOnly = headOnly.replace(group, `<g class="${part}" display="none">`);
}
fs.writeFileSync(path.join(root, 'hud_app', 'avatar-classic-head.svg'), headOnly + '\n');
const page = path.join(root, 'hud_app', 'index.html');
const html = fs.readFileSync(page, 'utf8');
const region = /(<!-- STATIC_AVATAR_START -->)[\s\S]*?(<!-- STATIC_AVATAR_END -->)/;
if (!region.test(html)) throw new Error('Static avatar fallback markers not found in HUD');
fs.writeFileSync(page, html.replace(region, (_, start, end) =>
  `${start}\n          <div id="avatarLive" class="avatar-live">${render(60, 'static_compact')}</div>\n          ${end}`));
