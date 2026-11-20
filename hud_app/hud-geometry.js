'use strict';

// Electron's display work areas are already in device-independent pixels.
// Clamp the transparent HUD window to the selected work area so high-DPI,
// smaller and secondary displays do not put the controls off-screen.
const MAX_HUD_WIDTH = 900;
const MAX_HUD_HEIGHT = 340;

function hudBounds(display, position, { compact = false, expanded = false, notification = false, expandedWidth = 1080 } = {}) {
  const fallback = { x: 0, y: 0, width: MAX_HUD_WIDTH, height: MAX_HUD_HEIGHT };
  const d = display || {};
  const bounds = d.bounds || fallback;
  const area = d.workArea || {
    x: bounds.x, y: bounds.y,
    width: d.workAreaSize ? d.workAreaSize.width : bounds.width,
    height: d.workAreaSize ? d.workAreaSize.height : bounds.height
  };
  const valid = (value, defaultValue) => Number.isFinite(Number(value)) ? Number(value) : defaultValue;
  const x = Math.round(valid(area.x, 0));
  const y = Math.round(valid(area.y, 0));
  const areaWidth = Math.max(1, Math.floor(valid(area.width, MAX_HUD_WIDTH)));
  const areaHeight = Math.max(1, Math.floor(valid(area.height, MAX_HUD_HEIGHT)));
  // Compact controls the collapsed pill, not the space available to the deck.
  const deckWidth = Math.round(Math.max(820, Math.min(1400, valid(expandedWidth, 1080)))) + 32;
  const width = Math.min(expanded ? deckWidth : compact ? 344 : MAX_HUD_WIDTH, areaWidth);
  const height = Math.min(expanded ? 580 : compact ? (notification ? 240 : 84) : MAX_HUD_HEIGHT, areaHeight);
  let left = x + Math.round((areaWidth - width) / 2);
  let top = y;
  if (position === 'top-left') left = x;
  else if (position === 'top-right') left = x + areaWidth - width;
  else if (position === 'bottom-center') top = y + areaHeight - height;
  return { x: left, y: top, width, height };
}

module.exports = { hudBounds, MAX_HUD_WIDTH, MAX_HUD_HEIGHT };
