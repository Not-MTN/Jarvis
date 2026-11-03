/* J.A.R.V.I.S. shared renderer contracts.
 * Loaded by both Electron renderer pages and by the Electron main process.
 * One skin catalogue, one avatar drawing engine and one Spotify status shape.
 */
(function (root) {
  'use strict';

  const SKINS = [
    { id: 'classic',       name: 'Sentinel Prime',  desc: 'Classic blue reactor visor', color: '#00F0FF' },
    { id: 'stark_mk85',    name: 'Mark LXXXV',      desc: 'Gold/Red Arc Visor',        color: '#00F0FF' },
    { id: 'samurai',       name: 'Cyber Ronin',     desc: 'Plasma Kabuto Crest',       color: '#F43F5E' },
    { id: 'ninja',         name: 'Shadow Shinobi',  desc: 'Stealth Headband',          color: '#A855F7' },
    { id: 'crown',         name: 'Sovereign King',  desc: 'Levitating Crown',          color: '#FACC15' },
    { id: 'dj',            name: 'Neon Bass DJ',    desc: 'Reactive Headphones',       color: '#22D3EE' },
    { id: 'wizard',        name: 'Chronomancer',    desc: 'Starlight Spire Hat',       color: '#C084FC' },
    { id: 'astronaut',     name: 'Orbital Dome',    desc: 'Zero-G Space Helmet',       color: '#38BDF8' },
    { id: 'demon',         name: 'Crimson Oni',     desc: 'Overclocked Horns',         color: '#DC2626' },
    { id: 'halo',          name: 'Seraphim Halo',   desc: 'Golden Angel Ring',         color: '#FDE047' },
    { id: 'pirate',        name: 'Corsair Capt.',   desc: 'Laser Eyepatch',            color: '#EF4444' },
    { id: 'viking',        name: 'Valhalla',        desc: 'Nordic Frost Horns',        color: '#F97316' },
    { id: 'detective',     name: 'Noir Sleuth',     desc: 'Cyber Fedora',              color: '#D97706' },
    { id: 'neko',          name: 'Phantom Neko',    desc: 'Neon Cat Headset',          color: '#EC4899' },
    { id: 'pharaoh',       name: 'Solar Pharaoh',   desc: 'Golden Nemes Crest',        color: '#FACC15' },
    { id: 'tophat',        name: 'Victorian Lord',  desc: 'Top Hat & Monocle',         color: '#38BDF8' },
    { id: 'santa',         name: 'Winter Ops',      desc: 'Festive Cryo Cap',          color: '#EF4444' },
    { id: 'chef',          name: 'Chef Supreme',    desc: 'Culinary Toque',            color: '#FFFFFF' },
    { id: 'nova',          name: 'Nova Pulsar',     desc: 'Pulsating Star Core',       color: '#7C3AED' },
    { id: 'void',          name: 'Event Horizon',   desc: 'Abyssal Singularity',       color: '#334155' },
    { id: 'chronos',       name: 'Chronos',         desc: 'Time-Worn Core',            color: '#D97706' },
    { id: 'spectre',       name: 'Spectre',         desc: 'Phantom Visor',             color: '#94A3B8' },
    { id: 'forge',         name: 'The Forge',       desc: 'Molten Steel Core',         color: '#DC2626' },
    { id: 'prism',         name: 'Light Prism',     desc: 'Refracted Spectrum',        color: '#0891B2' }
  ];

  const SKIN_COLORS = Object.fromEntries(SKINS.map(s => [s.id, s.color]));
  const SKIN_BY_ID = Object.fromEntries(SKINS.map(s => [s.id, s]));

  const EXPRESSIONS = [
    { id: 'neutral',     label: 'Calm',       icon: '◉', color: '#00F0FF' },
    { id: 'happy',       label: 'Happy',      icon: '◠', color: '#38BDF8' },
    { id: 'excited',     label: 'Excited',    icon: '✦', color: '#FACC15' },
    { id: 'thinking',    label: 'Thinking',   icon: '◌', color: '#A855F7' },
    { id: 'listening',   label: 'Listening',  icon: '◎', color: '#10B981' },
    { id: 'speaking',    label: 'Speaking',   icon: '≋', color: '#00F0FF' },
    { id: 'focused',     label: 'Focused',    icon: '◎', color: '#10B981' },
    { id: 'love',        label: 'Love',       icon: '♥', color: '#EC4899' },
    { id: 'wink',        label: 'Wink',       icon: 'WINK', color: '#22D3EE' },
    { id: 'surprised',   label: 'Surprised',  icon: '!', color: '#F59E0B' },
    { id: 'sleepy',      label: 'Sleepy',     icon: '☾', color: '#818CF8' },
    { id: 'angry',       label: 'Alert',      icon: '>>', color: '#EF4444' },
    { id: 'sad',         label: 'Sorry',      icon: '◡', color: '#60A5FA' },
    { id: 'cool',        label: 'Shades',     icon: 'SHADES', color: '#06B6D4' },
    { id: 'confused',    label: 'Puzzled',    icon: '?', color: '#FBBF24' },
    { id: 'celebrating', label: 'Victory',    icon: '★', color: '#34D399' },
    { id: 'dizzy',       label: 'Dizzy',      icon: '~', color: '#C084FC' }
  ];

  const EMPTY_FILLS = [
    { id: 'status', label: 'Jarvis greeting & status' },
    { id: 'quote',  label: 'Daily quote' },
    { id: 'focus',  label: 'Next focus reminder' },
    { id: 'agenda', label: "Today's agenda line" },
    { id: 'clock',  label: 'Clock, date & system pulse' },
    { id: 'none',   label: 'Minimal — show nothing' }
  ];

  // Continuous facial parameters, not discrete icon swaps. The HUD interpolates
  // these over ~420ms so expressions deform the same eyelids, brows and mouth.
  const FACE_PARAMS = {
    neutral:     { leftEye: 1.00, rightEye: 1.00, pupil: 1.00, browY: 0,   browLeft: 0,   browRight: 0,   mouthCurve: 2.6, mouthOpen: 0,   lid: 0,    blush: 0.30 },
    happy:       { leftEye: 0.72, rightEye: 0.72, pupil: 1.05, browY: -0.8,browLeft: -3,  browRight: 3,   mouthCurve: 4.6, mouthOpen: 0,   lid: 0,    blush: 0.42 },
    excited:     { leftEye: 1.18, rightEye: 1.18, pupil: 1.15, browY: -1.8,browLeft: -5,  browRight: 5,   mouthCurve: 3.4, mouthOpen: 0.9, lid: 0,    blush: 0.50 },
    thinking:    { leftEye: 0.92, rightEye: 0.76, pupil: 1.00, browY: -1.0,browLeft: -9,  browRight: 10,  mouthCurve: 0.2, mouthOpen: 0,   lid: 0.12, blush: 0.22 },
    listening:   { leftEye: 1.10, rightEye: 1.10, pupil: 1.10, browY: -0.6,browLeft: -2,  browRight: 2,   mouthCurve: 1.6, mouthOpen: 0.15,lid: 0,    blush: 0.28 },
    speaking:    { leftEye: 0.94, rightEye: 0.94, pupil: 1.00, browY: -0.4,browLeft: 0,   browRight: 0,   mouthCurve: 0.4, mouthOpen: 1.05,lid: 0,    blush: 0.28 },
    focused:     { leftEye: 0.52, rightEye: 0.52, pupil: 0.92, browY: 1.0, browLeft: 5,   browRight: -5,  mouthCurve: 0.0, mouthOpen: 0,   lid: 0.18, blush: 0.16 },
    love:        { leftEye: 1.06, rightEye: 1.06, pupil: 1.12, browY: -1.0,browLeft: -4,  browRight: 4,   mouthCurve: 4.8, mouthOpen: 0,   lid: 0,    blush: 0.82 },
    wink:        { leftEye: 1.02, rightEye: 0.10, pupil: 1.05, browY: -0.6,browLeft: -2,  browRight: 6,   mouthCurve: 3.2, mouthOpen: 0,   lid: 0,    blush: 0.46 },
    surprised:   { leftEye: 1.32, rightEye: 1.32, pupil: 1.18, browY: -2.5,browLeft: -6,  browRight: 6,   mouthCurve: 0.0, mouthOpen: 1.35,lid: 0,    blush: 0.30 },
    sleepy:      { leftEye: 0.28, rightEye: 0.28, pupil: 0.86, browY: 1.4, browLeft: 3,   browRight: -3,  mouthCurve: 0.2, mouthOpen: 0,   lid: 0.62, blush: 0.20 },
    angry:       { leftEye: 0.84, rightEye: 0.84, pupil: 0.96, browY: 2.0, browLeft: 13,  browRight: -13, mouthCurve: -2.4,mouthOpen: 0,   lid: 0.08, blush: 0.18 },
    sad:         { leftEye: 0.82, rightEye: 0.82, pupil: 0.94, browY: 1.0, browLeft: -9,  browRight: 9,   mouthCurve: -3.0,mouthOpen: 0,   lid: 0.16, blush: 0.20 },
    cool:        { leftEye: 0.94, rightEye: 0.94, pupil: 1.00, browY: -0.2,browLeft: 0,   browRight: 0,   mouthCurve: 3.0, mouthOpen: 0,   lid: 0,    blush: 0.24 },
    confused:    { leftEye: 0.92, rightEye: 1.08, pupil: 1.00, browY: -0.5,browLeft: -8,  browRight: 11,  mouthCurve: 0.0, mouthOpen: 0,   lid: 0.10, blush: 0.24 },
    celebrating: { leftEye: 1.12, rightEye: 1.12, pupil: 1.12, browY: -1.6,browLeft: -5,  browRight: 5,   mouthCurve: 5.1, mouthOpen: 0.2, lid: 0,    blush: 0.56 },
    dizzy:       { leftEye: 0.90, rightEye: 0.90, pupil: 0.95, browY: 0.4, browLeft: 5,   browRight: -5,  mouthCurve: -1.2,mouthOpen: 0,   lid: 0.10, blush: 0.22 }
  };
  function faceParams(expr) {
    return { ...FACE_PARAMS.neutral, ...(FACE_PARAMS[expr] || {}) };
  }

  function skinColor(id, fallback) {
    return SKIN_COLORS[id] || fallback || SKIN_COLORS.classic;
  }

  function headgearSvg(skinId, color) {
    const gear = {
      stark_mk85: `<polygon points="22,12 42,12 37,24 27,24" fill="#FACC15" stroke="#EF4444" stroke-width="1.5"/><circle cx="32" cy="18" r="2.5" fill="#00F0FF"/>`,
      samurai: `<path d="M12,19 Q32,8 52,19 Z" fill="#991B1B" stroke="#FACC15" stroke-width="1.5"/><polygon points="32,14 14,2 25,14" fill="#FACC15"/><polygon points="32,14 50,2 39,14" fill="#FACC15"/>`,
      ninja: `<rect x="13" y="15" width="38" height="6" rx="3" fill="#1E1B4B" stroke="#A855F7" stroke-width="1.5"/><rect x="25" y="16" width="14" height="4" rx="1.5" fill="#E2E8F0"/>`,
      crown: `<polygon points="17,16 14,4 24,11 32,2 40,11 50,4 47,16" fill="#FACC15" stroke="#FEF08A" stroke-width="1.5"/>`,
      dj: `<path d="M11,34 A21,21 0 0,1 53,34" fill="none" stroke="#EC4899" stroke-width="3.5"/><rect x="7" y="25" width="7" height="16" rx="3.5" fill="#0F172A" stroke="#22D3EE" stroke-width="1.5"/><rect x="50" y="25" width="7" height="16" rx="3.5" fill="#0F172A" stroke="#22D3EE" stroke-width="1.5"/>`,
      wizard: `<ellipse cx="32" cy="16" rx="22" ry="4.5" fill="#2E1065" stroke="#C084FC" stroke-width="1.5"/><polygon points="19,16 35,1 45,16" fill="#2E1065" stroke="#C084FC" stroke-width="1.5"/>`,
      astronaut: `<circle cx="32" cy="35" r="25" fill="none" stroke="#38BDF8" stroke-width="2" stroke-dasharray="6 3"/>`,
      demon: `<path d="M22,16 Q10,4 16,2 Q24,10 27,15 Z" fill="#DC2626"/><path d="M42,16 Q54,4 48,2 Q40,10 37,15 Z" fill="#DC2626"/>`,
      halo: `<ellipse cx="32" cy="7" rx="16" ry="4" fill="none" stroke="#FDE047" stroke-width="2.8"/>`,
      pirate: `<path d="M11,17 Q32,1 53,17 Z" fill="#1E1B4B" stroke="#EF4444" stroke-width="1.5"/><circle cx="25" cy="34" r="4.5" fill="#EF4444"/>`,
      viking: `<path d="M18,19 Q5,12 10,2 Q16,13 23,16 Z" fill="#F8FAFC" stroke="#F97316" stroke-width="1.3"/><path d="M46,19 Q59,12 54,2 Q48,13 41,16 Z" fill="#F8FAFC" stroke="#F97316" stroke-width="1.3"/>`,
      detective: `<ellipse cx="32" cy="16" rx="21" ry="4" fill="#451A03" stroke="#F59E0B" stroke-width="1.5"/><rect x="20" y="5" width="24" height="11" rx="4" fill="#451A03" stroke="#F59E0B" stroke-width="1.5"/>`,
      neko: `<polygon points="16,18 14,4 26,14" fill="#0F172A" stroke="#EC4899" stroke-width="1.8"/><polygon points="48,18 50,4 38,14" fill="#0F172A" stroke="#EC4899" stroke-width="1.8"/>`,
      pharaoh: `<polygon points="15,17 32,3 49,17" fill="#FACC15" stroke="#0284C7" stroke-width="1.8"/>`,
      tophat: `<rect x="13" y="14" width="38" height="4" rx="2" fill="#0F172A" stroke="#38BDF8" stroke-width="1.4"/><rect x="21" y="2" width="22" height="13" rx="2" fill="#0F172A" stroke="#38BDF8" stroke-width="1.4"/>`,
      santa: `<path d="M16,16 Q32,1 48,19 Z" fill="#DC2626"/><rect x="14" y="14" width="36" height="5" rx="2" fill="#FFFFFF"/><circle cx="49" cy="19" r="3.5" fill="#FFFFFF"/>`,
      chef: `<circle cx="25" cy="8" r="6" fill="#FFFFFF"/><circle cx="32" cy="6" r="7" fill="#FFFFFF"/><circle cx="39" cy="8" r="6" fill="#FFFFFF"/><rect x="20" y="11" width="24" height="6" rx="2" fill="#FFFFFF" stroke="#38BDF8" stroke-width="1.2"/>`,
      classic: `<circle class="skin-antenna" cx="32" cy="12" r="2.5" fill="${color}"/>`,
      nova: `<circle cx="32" cy="16" r="6" fill="#FACC15"/><circle cx="32" cy="16" r="10" fill="none" stroke="#7C3AED" stroke-width="2" stroke-dasharray="4 4"/>`,
      void: `<ellipse cx="32" cy="24" rx="14" ry="6" fill="#0F172A" stroke="#334155" stroke-width="2"/>`,
      chronos: `<path d="M22,20 Q32,10 42,20 Q32,30 22,20 Z" fill="none" stroke="#D97706" stroke-width="2"/><circle cx="32" cy="20" r="2" fill="#D97706"/>`,
      spectre: `<path d="M18,22 Q32,12 46,22" fill="none" stroke="#94A3B8" stroke-width="2" stroke-linecap="round"/>`,
      forge: `<polygon points="32,8 38,18 50,18 40,24 44,36 32,28 20,36 24,24 14,18 26,18" fill="#1E1B4B" stroke="#DC2626" stroke-width="1.5"/>`,
      prism: `<rect x="20" y="10" width="6" height="20" rx="2" fill="#0891B2"/><rect x="30" y="10" width="6" height="20" rx="2" fill="#22D3EE"/><rect x="40" y="10" width="6" height="20" rx="2" fill="#06B6D4"/>`
    }[skinId] || '';
    return gear;
  }

  function skinSvg(skinId, color, size, opts) {
    const o = opts || {};
    const id = SKIN_BY_ID[skinId] ? skinId : 'classic';
    const c = color || skinColor(id);
    const s = Number(size || 68);
    const uid = String(o.uid || id).replace(/[^a-zA-Z0-9_-]/g, '_');
    const face = o.face !== false;
    const expr = String(o.expr || o.expression || 'neutral').replace(/[^a-zA-Z0-9_-]/g, '');
    const dizzy = expr === 'dizzy' || o.eyes === 'dizzy';
    const gazeStyle = ' style="transform:translate(var(--eye-x,0px),var(--eye-y,0px));"';
    const eyeGroup = (x, forceDizzy) => {
      if (forceDizzy || dizzy) {
        const cx = x + 2.5;
        return `<g class="skin-eye"${gazeStyle}><path class="avatar-dizzy-eye" d="M${cx} 30.4 C${cx + 3.4} 30.4 ${cx + 3.4} 36.6 ${cx} 36.6 C${cx - 2.8} 36.6 ${cx - 2.8} 32.2 ${cx} 32.2 C${cx + 1.7} 32.2 ${cx + 1.7} 34.8 ${cx} 34.8" fill="none" stroke="${c}" stroke-width="1.35" stroke-linecap="round"/></g>`;
      }
      return `<g class="skin-eye"${gazeStyle}><rect class="skin-eye-shape" x="${x}" y="30" width="5" height="7" rx="2.5" fill="${c}"/><circle class="skin-eye-shine" cx="${x + 1.35}" cy="31.45" r="0.85" fill="#FFFFFF" opacity="0.9"/></g>`;
    };
    const normalEyes = () => (id === 'pirate' ? '' : eyeGroup(22.5)) + eyeGroup(36.5);
    const eyeArc = (x, up) => `<g class="skin-eye"${gazeStyle}><path class="skin-eye-shape" d="M${x} 34 Q${x + 2.5} ${up ? 29 : 38} ${x + 5} 34" fill="none" stroke="${c}" stroke-width="1.8" stroke-linecap="round"/></g>`;
    const eyeLine = (x) => `<g class="skin-eye"${gazeStyle}><path class="skin-eye-shape" d="M${x} 33.5 L${x + 5} 33.5" fill="none" stroke="${c}" stroke-width="1.8" stroke-linecap="round"/></g>`;
    const eyeDot = (x) => `<g class="skin-eye"${gazeStyle}><circle class="skin-eye-shape" cx="${x + 2.5}" cy="33.5" r="2.2" fill="${c}"/></g>`;
    const heartEye = (x) => `<g class="skin-eye"${gazeStyle}><path class="skin-eye-shape" d="M${x + 2.5} 36 C${x - 2} 33 ${x} 29.5 ${x + 2.5} 31.5 C${x + 5} 29.5 ${x + 7} 33 ${x + 2.5} 36 Z" fill="#EC4899"/></g>`;
    const starEye = (x) => `<g class="skin-eye"${gazeStyle}><path class="skin-eye-shape" d="M${x + 2.5} 29 l1 2.4 2.5 .2 -1.9 1.7 .6 2.5 -2.2 -1.3 -2.2 1.3 .6 -2.5 -1.9 -1.7 2.5 -.2 z" fill="#FACC15"/></g>`;
    const smile = (wide) => `<path class="skin-mouth" d="M${wide ? 27 : 29},40 Q32,${wide ? 44 : 42.5} ${wide ? 37 : 35},40" fill="none" stroke="${c}" stroke-width="1.8" stroke-linecap="round"/>`;
    const flatMouth = `<path class="skin-mouth" d="M29,41 L35,41" fill="none" stroke="${c}" stroke-width="1.8" stroke-linecap="round"/>`;
    const frown = `<path class="skin-mouth" d="M29,42 Q32,39 35,42" fill="none" stroke="${c}" stroke-width="1.8" stroke-linecap="round"/>`;
    const oMouth = `<ellipse class="skin-mouth" cx="32" cy="41" rx="2.4" ry="3" fill="none" stroke="${c}" stroke-width="1.7"/>`;
    const wavyMouth = `<path class="skin-mouth" d="M28,41 Q30,39 32,41 T36,41" fill="none" stroke="${c}" stroke-width="1.7" stroke-linecap="round"/>`;
    const extras = {
      listening: `<path class="skin-expression-extra" d="M12,32 Q9,35 12,38 M52,32 Q55,35 52,38" fill="none" stroke="${c}" stroke-width="1.4" stroke-linecap="round"/>`,
      speaking: `<path class="skin-expression-extra" d="M12,29 L8,27 M12,34 L7,34 M52,29 L56,27 M52,34 L57,34" fill="none" stroke="${c}" stroke-width="1.3" stroke-linecap="round"/>`,
      thinking: `<g class="skin-expression-extra" fill="none" stroke="${c}" stroke-width="1.2"><circle cx="47" cy="17" r="2.4"/><circle cx="52" cy="12" r="1.5"/></g>`,
      surprised: `<path class="skin-expression-extra" d="M32,17 L32,21" fill="none" stroke="${c}" stroke-width="1.4" stroke-linecap="round"/>`,
      sleepy: `<text class="skin-expression-extra" x="48" y="18" font-size="8" font-family="monospace" fill="${c}">Z</text>`,
      angry: `<path class="skin-expression-extra" d="M20,27 L27,29 M37,29 L44,27" fill="none" stroke="${c}" stroke-width="1.7" stroke-linecap="round"/>`,
      confused: `<text class="skin-expression-extra" x="48" y="23" font-size="10" font-family="monospace" fill="${c}">?</text>`,
      celebrating: `<g class="skin-expression-extra" fill="#FACC15"><circle cx="16" cy="20" r="1.4"/><circle cx="49" cy="18" r="1.4"/><path d="M13,40 l3,-2 M50,40 l3,-2" stroke="#34D399" stroke-width="1.4"/></g>`,
      cool: `<path class="skin-expression-extra" d="M18,29 L46,29" fill="none" stroke="${c}" stroke-width="1.2" opacity="0.8"/>`,
      love: `<path class="skin-expression-extra" d="M32,18 C29,15 27,18 32,21 C37,18 35,15 32,18 Z" fill="#EC4899"/>`,
      excited: `<path class="skin-expression-extra" d="M10,24 L7,21 M54,24 L57,21 M12,44 L9,47 M52,44 L55,47" fill="none" stroke="#FACC15" stroke-width="1.5" stroke-linecap="round"/>`,
      focused: `<circle class="skin-expression-extra" cx="32" cy="18" r="6" fill="none" stroke="${c}" stroke-width="1.2" opacity="0.7"/>`
    };
    const faces = {
      neutral: normalEyes() + smile(false),
      happy: eyeArc(22.5, true) + eyeArc(36.5, true) + smile(true),
      excited: starEye(22.5) + starEye(36.5) + oMouth,
      thinking: eyeGroup(22.5) + eyeLine(36.5) + wavyMouth,
      listening: normalEyes() + smile(false),
      speaking: normalEyes() + oMouth,
      focused: eyeLine(22.5) + eyeLine(36.5) + flatMouth,
      love: heartEye(22.5) + heartEye(36.5) + smile(true),
      wink: eyeGroup(22.5) + eyeLine(36.5) + smile(false),
      surprised: eyeDot(22.5) + eyeDot(36.5) + oMouth,
      sleepy: eyeLine(22.5) + eyeLine(36.5) + flatMouth,
      angry: eyeLine(22.5) + eyeLine(36.5) + frown,
      sad: eyeArc(22.5, false) + eyeArc(36.5, false) + frown,
      cool: `<g class="skin-eye"${gazeStyle}><rect class="skin-eye-shape" x="20" y="30" width="10" height="6" rx="2" fill="#02050E" stroke="${c}" stroke-width="1.3"/><rect class="skin-eye-shape" x="34" y="30" width="10" height="6" rx="2" fill="#02050E" stroke="${c}" stroke-width="1.3"/><path d="M30,32 L34,32" stroke="${c}" stroke-width="1.3"/></g>` + smile(false),
      confused: eyeGroup(22.5) + eyeArc(36.5, true) + wavyMouth,
      celebrating: eyeArc(22.5, true) + eyeArc(36.5, true) + smile(true),
      dizzy: normalEyes().replace(/<rect class="skin-eye-shape"[^>]*\/><circle class="skin-eye-shine"[^>]*\/>/g, '') + flatMouth
    };
    const expressionIds = EXPRESSIONS.map(e => e.id);
    const activeExpr = expressionIds.includes(expr) ? expr : 'neutral';
    const dizzyStars = `<g class="avatar-dizzy-stars" fill="${c}" opacity="0.92"><path d="M19,20.5 l0.65,1.7 1.7,0.65 -1.7,0.65 -0.65,1.7 -0.65,-1.7 -1.7,-0.65 1.7,-0.65 z"/><path d="M45,20.5 l0.65,1.7 1.7,0.65 -1.7,0.65 -0.65,1.7 -0.65,-1.7 -1.7,-0.65 1.7,-0.65 z"/><circle cx="32" cy="17" r="0.8"/></g>`;
    const blush = `<ellipse class="skin-blush" cx="20.2" cy="38.4" rx="3.1" ry="1.55" fill="#FB7185" opacity="0.42"/><ellipse class="skin-blush" cx="43.8" cy="38.4" rx="3.1" ry="1.55" fill="#FB7185" opacity="0.42"/>`;
    const spiralFace = () => eyeGroup(22.5, true) + eyeGroup(36.5, true) + frown;
    const expressionLayers = expressionIds.map(id => {
      const layerFace = id === 'dizzy' ? spiralFace() : (faces[id] || faces.neutral);
      const layerExtra = id === 'dizzy' ? '' : (extras[id] || '');
      const layerStars = id === 'dizzy' ? dizzyStars : '';
      const active = id === activeExpr ? 'true' : 'false';
      return `<g class="avatar-expression-layer" data-expr="${id}" data-active="${active}">${layerFace}${layerExtra}${blush}${layerStars}</g>`;
    }).join('\n');
    const activeRules = expressionIds.map(id => `.skin-svg-bot[data-expression="${id}"] .avatar-expression-layer[data-expr="${id}"]{opacity:1;transform:none;}`).join('\n');
    const expressionStyle = `<style><![CDATA[
      .avatar-expression-layer{opacity:0;transform-box:view-box;transform-origin:32px 34px;transform:translateY(3px) scale(.94);transition:opacity .26s ease,transform .42s cubic-bezier(.16,1,.3,1)}
      .avatar-expression-layer[data-active="true"]{opacity:1;transform:none}
      ${activeRules}
      .skin-eye,.skin-mouth,.skin-expression-extra{transform-box:fill-box;transform-origin:center;transition:transform .34s cubic-bezier(.16,1,.3,1),opacity .26s ease}
      @media (prefers-reduced-motion:reduce){.avatar-expression-layer{transition:none}}
    ]]></style>`;
    return `<svg xmlns="http://www.w3.org/2000/svg" class="skin-svg-bot" data-expression="${activeExpr}" width="${s}" height="${s}" viewBox="0 0 64 60" style="overflow:visible;" aria-hidden="true">
      <defs><radialGradient id="g_${uid}" cx="35%" cy="30%" r="70%"><stop offset="0%" stop-color="#FFFFFF"/><stop offset="50%" stop-color="#CBD5E1"/><stop offset="100%" stop-color="#0F172A"/></radialGradient></defs>
      ${expressionStyle}
      <g class="avatar-body">
        <g class="avatar-reaction">
          <g class="avatar-head">
            <circle cx="32" cy="35" r="20" fill="url(#g_${uid})" stroke="${c}" stroke-width="2.2"/>
            <rect x="16" y="25" width="32" height="19" rx="9" fill="#02050E" stroke="${c}" stroke-width="1.6"/>
            <path class="skin-visor-shine" d="M19,28 Q32,24 45,28" fill="none" stroke="#FFFFFF" stroke-width="1.1" stroke-linecap="round" opacity="0.28"/>
            ${face ? `<g class="avatar-face-rig">${expressionLayers}</g>` : ''}
            ${headgearSvg(id, c)}
          </g>
        </g>
      </g>
    </svg>`;
  }


  function faceRigSvg(skinId, color, size, opts) {
    const o = opts || {};
    const id = SKIN_BY_ID[skinId] ? skinId : 'classic';
    const c = color || skinColor(id);
    const sz = Number(size || 68);
    const uid = String(o.uid || id).replace(/[^a-zA-Z0-9_-]/g, '_');
    const expr = String(o.expr || o.expression || 'neutral').replace(/[^a-zA-Z0-9_-]/g, '');
    const activeExpr = EXPRESSIONS.some(e => e.id === expr) ? expr : 'neutral';
    const p = faceParams(activeExpr);
    const vars = `--left-eye:${p.leftEye};--right-eye:${p.rightEye};--pupil:${p.pupil};--brow-y:${p.browY}px;--brow-left:${p.browLeft}deg;--brow-right:${p.browRight}deg;--lid:${p.lid};--blush:${p.blush};`;
    const mouthPath = (curve, open) => open > 0.25
      ? `M29,40.5 Q32,${(40.5 + 2 + open * 1.8).toFixed(2)} 35,40.5 Q32,${(40.5 - 2 - open * 1.8).toFixed(2)} 29,40.5 Z`
      : `M28,40 Q32,${(40 + curve).toFixed(2)} 36,40`;
    const extras = {
      love: `<path d="M32,19 C29,16 27,19 32,22 C37,19 35,16 32,19 Z" fill="#EC4899"/>`,
      excited: `<g fill="#FACC15"><circle cx="14" cy="22" r="1.2"/><circle cx="50" cy="20" r="1.2"/><path d="M11,42 l3,-2 M50,42 l3,-2" stroke="#34D399" stroke-width="1.3"/></g>`,
      thinking: `<g fill="none" stroke="${c}" stroke-width="1.1"><circle cx="47" cy="18" r="2.2"/><circle cx="52" cy="13" r="1.4"/></g>`,
      listening: `<path d="M11,32 Q8,35 11,38 M53,32 Q56,35 53,38" fill="none" stroke="${c}" stroke-width="1.2" stroke-linecap="round"/>`,
      speaking: `<path d="M11,30 L8,28 M11,35 L7,35 M53,30 L56,28 M53,35 L57,35" fill="none" stroke="${c}" stroke-width="1.1" stroke-linecap="round"/>`,
      surprised: `<path d="M32,17 L32,20" stroke="${c}" stroke-width="1.3" stroke-linecap="round"/><circle cx="32" cy="23" r="0.8" fill="${c}"/>`,
      sleepy: `<text x="47" y="18" font-size="7" font-family="monospace" fill="${c}">Z</text>`,
      confused: `<text x="48" y="23" font-size="9" font-family="monospace" fill="${c}">?</text>`,
      celebrating: `<g fill="#FACC15"><circle cx="15" cy="20" r="1.2"/><circle cx="49" cy="18" r="1.2"/><circle cx="11" cy="34" r="0.9"/></g>`,
      focused: `<circle cx="32" cy="18" r="5.5" fill="none" stroke="${c}" stroke-width="1.1" opacity="0.7"/>`,
      sad: `<path d="M44,37 Q46,40 44,42 Q42,40 44,37 Z" fill="#60A5FA" opacity="0.8"/>`
    };
    const extraSvg = Object.entries(extras).map(([k, svg]) => `<g class="skin-expression-extra" data-expr="${k}">${svg}</g>`).join('');
    const extraRules = Object.keys(extras).map(k => `.skin-svg-bot[data-expression="${k}"] .skin-expression-extra[data-expr="${k}"]{opacity:.9;transform:none}`).join('\n');
    const style = `<style><![CDATA[
      .avatar-eye-left,.avatar-eye-right,.avatar-brow-left,.avatar-brow-right,.avatar-pupil,.avatar-lid,.skin-mouth,.skin-blush,.skin-expression-extra,.avatar-cool-shades,.avatar-dizzy-eye,.avatar-dizzy-stars{transform-box:fill-box;transform-origin:center;transition:transform .42s cubic-bezier(.16,1,.3,1),opacity .28s ease}
      .avatar-eye-left{transform:translate(var(--eye-x,0px),var(--eye-y,0px)) scale(1,var(--left-eye,1))}
      .avatar-eye-right{transform:translate(var(--eye-x,0px),var(--eye-y,0px)) scale(1,var(--right-eye,1))}
      .avatar-brow-left{transform:translateY(var(--brow-y,0px)) rotate(var(--brow-left,0deg))}
      .avatar-brow-right{transform:translateY(var(--brow-y,0px)) rotate(var(--brow-right,0deg))}
      .avatar-pupil{transform:scale(var(--pupil,1))}
      .avatar-lid{transform:scaleY(var(--lid,0));transform-origin:top center}
      .skin-blush{opacity:var(--blush,.3)}
      .skin-expression-extra{opacity:0;transform:translateY(2px) scale(.9)}
      ${extraRules}
      .avatar-cool-shades,.avatar-dizzy-eye,.avatar-dizzy-stars{opacity:0}
      .skin-svg-bot[data-expression="cool"] .avatar-cool-shades{opacity:1}
      .skin-svg-bot[data-expression="cool"] .avatar-pupil,.skin-svg-bot[data-expression="cool"] .skin-eye-shine{opacity:0}
      .skin-svg-bot[data-expression="dizzy"] .avatar-eye{opacity:0}
      .skin-svg-bot[data-expression="dizzy"] .avatar-dizzy-eye,.skin-svg-bot[data-expression="dizzy"] .avatar-dizzy-stars{opacity:1}
      @media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
    ]]></style>`;
    const dizzyEyes = `<g class="avatar-dizzy-eye" fill="none" stroke="${c}" stroke-width="1.25" stroke-linecap="round"><path d="M22.5,31.5 C26.5,31.5 26.5,37.5 22.5,37.5 C19.5,37.5 19.5,33.5 22.5,33.5 C24.6,33.5 24.6,35.8 22.5,35.8"/><path d="M36.5,31.5 C40.5,31.5 40.5,37.5 36.5,37.5 C33.5,37.5 33.5,33.5 36.5,33.5 C38.6,33.5 38.6,35.8 36.5,35.8"/></g>`;
    const dizzyStars = `<g class="avatar-dizzy-stars" fill="${c}" opacity="0.92"><path d="M19,20.5 l0.65,1.7 1.7,0.65 -1.7,0.65 -0.65,1.7 -0.65,-1.7 -1.7,-0.65 1.7,-0.65 z"/><path d="M45,20.5 l0.65,1.7 1.7,0.65 -1.7,0.65 -0.65,1.7 -0.65,-1.7 -1.7,-0.65 1.7,-0.65 z"/><circle cx="32" cy="17" r="0.8"/></g>`;
    const coolShades = `<g class="avatar-cool-shades"><rect x="18" y="29" width="13" height="6" rx="2" fill="#02050E" stroke="${c}" stroke-width="1.2"/><rect x="33" y="29" width="13" height="6" rx="2" fill="#02050E" stroke="${c}" stroke-width="1.2"/><path d="M31,31.5 L33,31.5" stroke="${c}" stroke-width="1.2"/></g>`;
    const eye = (side, x) => `<g class="skin-eye avatar-eye avatar-eye-${side}"><rect x="${x}" y="29" width="10" height="9" rx="4.5" fill="#02050E" stroke="${c}" stroke-width="1.1"/><circle class="avatar-pupil skin-eye-shape" cx="${x + 5}" cy="33.5" r="2.35" fill="${c}"/><circle class="skin-eye-shine" cx="${x + 5.8}" cy="32.7" r="0.72" fill="#FFFFFF" opacity="0.9"/><rect class="avatar-lid" x="${x - 0.5}" y="28" width="11" height="7" rx="3" fill="#02050E"/></g>`;
    return `<svg xmlns="http://www.w3.org/2000/svg" class="skin-svg-bot" data-expression="${activeExpr}" width="${sz}" height="${sz}" viewBox="0 0 64 60" style="overflow:visible;${vars}" aria-hidden="true">
      <defs><radialGradient id="g_${uid}" cx="35%" cy="30%" r="70%"><stop offset="0%" stop-color="#FFFFFF"/><stop offset="50%" stop-color="#CBD5E1"/><stop offset="100%" stop-color="#0F172A"/></radialGradient></defs>
      ${style}
      <g class="avatar-body"><g class="avatar-reaction"><g class="avatar-head">
        <circle cx="32" cy="35" r="20" fill="url(#g_${uid})" stroke="${c}" stroke-width="2.2"/>
        <rect x="16" y="25" width="32" height="19" rx="9" fill="#02050E" stroke="${c}" stroke-width="1.6"/>
        <path class="skin-visor-shine" d="M19,28 Q32,24 45,28" fill="none" stroke="#FFFFFF" stroke-width="1.1" stroke-linecap="round" opacity="0.28"/>
        ${o.face === false ? '' : `<g class="avatar-face-rig" data-active="true">
          <g class="avatar-brow avatar-brow-left"><path d="M19,27.5 Q24,26.2 29,27.5" fill="none" stroke="${c}" stroke-width="1.35" stroke-linecap="round"/></g>
          <g class="avatar-brow avatar-brow-right"><path d="M35,27.5 Q40,26.2 45,27.5" fill="none" stroke="${c}" stroke-width="1.35" stroke-linecap="round"/></g>
          ${eye('left', 19)}${eye('right', 35)}
          ${coolShades}${dizzyEyes}${dizzyStars}
          <path class="skin-mouth" d="${mouthPath(p.mouthCurve, p.mouthOpen)}" fill="none" stroke="${c}" stroke-width="1.8" stroke-linecap="round"/>
          <ellipse class="skin-blush" cx="20.2" cy="38.4" rx="3.1" ry="1.55" fill="#FB7185"/><ellipse class="skin-blush" cx="43.8" cy="38.4" rx="3.1" ry="1.55" fill="#FB7185"/>
          ${extraSvg}
        </g>`}
        ${headgearSvg(id, c)}
      </g></g></g>
    </svg>`;
  }

  /**
   * Exact gallery avatar markup for the Dynamic Island, HUD and Control Center.
   * The settings gallery and every live avatar use this same SVG, so the
   * equipped skin can never silently drift into a different-looking renderer.
   */
  function avatarSvg(skinId, color, size, opts) {
    const o = opts || {};
    const sid = SKIN_BY_ID[skinId] ? skinId : 'classic';
    const expr = String(o.expr || 'neutral').replace(/[^a-zA-Z0-9_-]/g, '');
    const uid = String(o.uid || `avatar_${sid}`).replace(/[^a-zA-Z0-9_-]/g, '_');
    const svg = faceRigSvg(sid, color, size, { uid, face: true, expr });
    return svg.replace('<svg ', `<svg data-skin="${sid}" `);
  }

  // ---------------------------------------------------------------- canvas avatar
  const _baseImages = new Map();
  function baseImage(skinId, color, size) {
    const id = SKIN_BY_ID[skinId] ? skinId : 'classic';
    const c = color || skinColor(id);
    const key = `${id}|${c}|${size}`;
    if (_baseImages.has(key)) return _baseImages.get(key);
    const svg = skinSvg(id, c, size, { face: false, uid: `canvas_${id}` });
    let img = null;
    try {
      img = new Image();
      img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
    } catch (_) { img = null; }
    _baseImages.set(key, img);
    return img;
  }

  function rr(ctx, x, y, w, h, r) {
    const rad = Math.min(r, Math.abs(w) / 2, Math.abs(h) / 2);
    ctx.beginPath();
    ctx.moveTo(x + rad, y);
    ctx.arcTo(x + w, y, x + w, y + h, rad);
    ctx.arcTo(x + w, y + h, x, y + h, rad);
    ctx.arcTo(x, y + h, x, y, rad);
    ctx.arcTo(x, y, x + w, y, rad);
    ctx.closePath();
  }

  function drawAvatar(ctx, opts) {
    const o = opts || {};
    const w = Number(o.width || 76);
    const h = Number(o.height || 76);
    const skin = SKIN_BY_ID[o.skin] ? o.skin : 'classic';
    const expr = String(o.expr || 'neutral');
    const t = Number(o.t || 0) / 1000;
    const level = Math.max(0, Math.min(1, Number(o.level || 0) * 9));
    const gaze = o.gaze || { x: 0, y: 0 };
    const gx = Math.max(-1, Math.min(1, Number(gaze.x || 0))) * 1.4;
    const gy = Math.max(-1, Math.min(1, Number(gaze.y || 0))) * 1.0;
    const still = Boolean(o.reducedMotion);
    const tt = still ? 1.3 : t;
    let col = o.color || skinColor(skin);
    if (expr === 'angry') col = '#EF4444';
    else if (expr === 'love') col = '#EC4899';
    else if (expr === 'excited') col = '#FACC15';

    ctx.clearRect(0, 0, w, h);
    const scale = Math.min(w / 64, h / 60);
    const ox = (w - 64 * scale) / 2;
    const oy = (h - 60 * scale) / 2;
    ctx.save();
    ctx.setTransform(scale, 0, 0, scale, ox, oy);

    const img = baseImage(skin, o.color || skinColor(skin), 76);
    if (img && img.complete && img.naturalWidth) {
      ctx.drawImage(img, 0, 0, 64, 60);
    } else {
      // Deterministic fallback while the data-URL SVG is decoding.
      ctx.fillStyle = '#07101F';
      ctx.beginPath(); ctx.arc(32, 35, 20, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = col; ctx.lineWidth = 2; ctx.stroke();
      rr(ctx, 16, 25, 32, 19, 9); ctx.fillStyle = '#02050E'; ctx.fill();
      ctx.strokeStyle = col; ctx.lineWidth = 1.6; ctx.stroke();
    }

    // Animated halo / listening rings.
    ctx.save();
    ctx.strokeStyle = col + '55';
    ctx.lineWidth = 1.6;
    ctx.beginPath(); ctx.arc(32, 35, 24 + (still ? 0 : Math.sin(tt * 1.6) * 0.8), 0, Math.PI * 2); ctx.stroke();
    if (expr === 'listening') {
      for (let i = 0; i < 2; i++) {
        const phase = still ? 0.5 : ((tt * 0.8 + i * 0.5) % 1);
        ctx.globalAlpha = (1 - phase) * (0.35 + level * 0.5);
        ctx.beginPath(); ctx.arc(32, 35, 20 + phase * 12, 0, Math.PI * 2); ctx.stroke();
      }
      ctx.globalAlpha = 1;
    }
    ctx.restore();

    const lx = 25 + gx, rx = 39 + gx, ey = 33.5 + gy;
    const blink = !still && ['neutral', 'happy', 'listening', 'speaking', 'focused'].includes(expr) && (tt % 4.2) < 0.12;
    ctx.save();
    ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    ctx.fillStyle = col; ctx.strokeStyle = col;
    ctx.shadowColor = col; ctx.shadowBlur = 4;
    ctx.lineWidth = 2.2;
    const pill = (x, y, ew, eh) => { rr(ctx, x - ew / 2, y - eh / 2, ew, eh, ew / 2); ctx.fill(); };
    const arc = (x, up, ew) => { ctx.beginPath(); ctx.arc(x, ey + (up ? 1.8 : -1.8), ew * 0.55, up ? Math.PI * 1.15 : Math.PI * 0.15, up ? Math.PI * 1.85 : Math.PI * 0.85); ctx.stroke(); };
    const smile = (mw, d) => { ctx.beginPath(); ctx.moveTo(32 - mw, 40); ctx.quadraticCurveTo(32, 40 + d, 32 + mw, 40); ctx.stroke(); };
    const heart = (x, s) => {
      ctx.beginPath(); ctx.moveTo(x, ey + s * 0.55);
      ctx.bezierCurveTo(x - s, ey - s * 0.1, x - s * 0.55, ey - s * 0.95, x, ey - s * 0.35);
      ctx.bezierCurveTo(x + s * 0.55, ey - s * 0.95, x + s, ey - s * 0.1, x, ey + s * 0.55);
      ctx.closePath(); ctx.fill();
    };
    const showLeft = skin !== 'pirate';

    if (blink) {
      ctx.beginPath(); ctx.moveTo(lx - 3, ey); ctx.lineTo(lx + 3, ey); ctx.moveTo(rx - 3, ey); ctx.lineTo(rx + 3, ey); ctx.stroke();
    } else if (expr === 'happy' || expr === 'celebrating') {
      arc(lx, true, 6); arc(rx, true, 6); smile(4, 3);
    } else if (expr === 'excited') {
      const r = 3 + (still ? 0 : Math.sin(tt * 8) * 0.5);
      pill(lx, ey, r, r); pill(rx, ey, r, r); smile(4, 3);
    } else if (expr === 'wink') {
      pill(lx, ey, 4.6, 5.6); arc(rx, false, 6); smile(4, 2);
    } else if (expr === 'love') {
      heart(lx, 3.6); heart(rx, 3.6); smile(4, 2);
    } else if (expr === 'cool') {
      ctx.fillRect(lx - 5, ey - 2.5, 10, 5); ctx.fillRect(rx - 4, ey - 2.5, 10, 5);
      ctx.beginPath(); ctx.moveTo(lx + 5, ey - 1); ctx.lineTo(rx - 4, ey - 1); ctx.stroke(); smile(3.5, 1.5);
    } else if (expr === 'angry' || expr === 'focused') {
      ctx.beginPath(); ctx.moveTo(lx - 3, ey - 2); ctx.lineTo(lx + 3, ey - 0.4); ctx.moveTo(rx + 3, ey - 2); ctx.lineTo(rx - 3, ey - 0.4); ctx.stroke();
      pill(lx, ey + 1.5, 3.2, 2.4); pill(rx, ey + 1.5, 3.2, 2.4);
      ctx.beginPath(); ctx.moveTo(29, 41); ctx.lineTo(35, 41); ctx.stroke();
    } else if (expr === 'surprised') {
      ctx.beginPath(); ctx.arc(lx, ey, 3.2, 0, Math.PI * 2); ctx.stroke(); ctx.beginPath(); ctx.arc(rx, ey, 3.2, 0, Math.PI * 2); ctx.stroke();
      ctx.beginPath(); ctx.arc(32, 40, 2, 0, Math.PI * 2); ctx.stroke();
    } else if (expr === 'sleepy') {
      arc(lx, false, 6); arc(rx, false, 6);
      ctx.beginPath(); ctx.moveTo(29, 41); ctx.lineTo(35, 41); ctx.stroke();
    } else if (expr === 'sad') {
      ctx.beginPath(); ctx.moveTo(lx - 3, ey - 1); ctx.lineTo(lx + 3, ey + 1); ctx.moveTo(rx + 3, ey - 1); ctx.lineTo(rx - 3, ey + 1); ctx.stroke();
      ctx.beginPath(); ctx.arc(32, 43, 4, Math.PI * 1.15, Math.PI * 1.85); ctx.stroke();
    } else if (expr === 'confused' || expr === 'thinking') {
      pill(lx, ey, 3.8, 3.8); pill(rx, ey - 1.2, 5, 5);
      ctx.beginPath(); ctx.moveTo(29, 41); ctx.lineTo(34.5, 40); ctx.stroke();
    } else if (expr === 'dizzy') {
      ctx.beginPath(); ctx.arc(lx, ey, 3.2, tt * 2, tt * 2 + 4.5); ctx.stroke();
      ctx.beginPath(); ctx.arc(rx, ey, 3.2, -tt * 2, -tt * 2 + 4.5); ctx.stroke();
    } else if (expr === 'speaking') {
      pill(lx, ey, 4.6, 6.4); pill(rx, ey, 4.6, 6.4);
      for (let i = -2; i <= 2; i++) {
        const bh = 2 + (still ? 2 : Math.abs(Math.sin(tt * 10 + i)) * 5);
        ctx.fillRect(32 + i * 2.4 - 0.8, 40 - bh / 2, 1.8, bh);
      }
    } else if (expr === 'listening') {
      if (showLeft) pill(lx, ey, 4.8, 6.6 + level * 1.5);
      pill(rx, ey, 4.8, 6.6 + level * 1.5);
      ctx.beginPath(); ctx.arc(32, 40.5, 1.6 + level * 1.2, 0, Math.PI * 2); ctx.stroke();
    } else {
      if (showLeft) pill(lx, ey, 4.6, 6.2);
      pill(rx, ey, 4.6, 6.2);
      smile(3.5, 1.6);
    }
    ctx.restore();
    ctx.restore();
  }

  // ---------------------------------------------------------------- Spotify status
  function toNumber(v, fallback) {
    const n = Number(v);
    return Number.isFinite(n) ? n : fallback;
  }

  function normalizeSpotify(raw, meta) {
    const r = (raw && typeof raw === 'object') ? raw : {};
    const m = meta || {};
    const now = Date.now();
    const updatedAtMs = toNumber(r.updatedAtMs || r.updated_at_ms || m.mtimeMs, 0);
    const stale = Boolean(updatedAtMs && now - updatedAtMs > 9000);
    const daemonFresh = Boolean(updatedAtMs && !stale) || Boolean(m.fresh);
    const title = String(r.title || r.track || r.song || '').trim();
    const artist = String(r.artist || '').trim();
    const isPlaying = Boolean(r.is_playing ?? r.playing ?? false);
    const hasSession = Boolean(r.active ?? r.session_active ?? (title && title.toLowerCase() !== 'spotify ready'));
    const connected = Boolean(r.connected ?? r.link_connected ?? r.linkConnected ?? (daemonFresh && (hasSession || r.reason)));
    const coverUrl = String(r.cover_url || r.coverUrl || r.art || '').trim();
    const lyricsRaw = Array.isArray(r.lyrics) ? r.lyrics : [];
    const lyrics = lyricsRaw.map((line, idx) => {
      if (typeof line === 'string') return { time: idx * 5, text: line, t: idx * 5 };
      const t = toNumber(line && (line.time ?? line.t), idx * 5);
      return { time: t, t, text: String((line && (line.text || line.line)) || '').trim() };
    }).filter(x => x.text && !x.text.startsWith('♫'));
    const current = String(r.current_lyric || r.currentLyric || r.lyric || '').trim();
    const currentLyric = current.startsWith('♫') ? '' : current;
    const position = toNumber(r.position ?? r.position_sec, 0);
    const duration = toNumber(r.duration ?? r.duration_sec, 0);
    const reason = String(r.reason || r.error || '').trim();
    let state = 'offline';
    if (!daemonFresh) state = 'offline';
    else if (isPlaying && title) state = 'playing';
    else if (hasSession && title) state = 'paused';
    else state = 'waiting';
    let repeat = String(r.repeat ?? r.repeat_state ?? 'off').toLowerCase();
    if (repeat === 'all' || repeat === 'context' || repeat === 'playlist') repeat = 'context';
    else if (repeat === 'one' || repeat === 'track' || repeat === 'single') repeat = 'track';
    else repeat = 'off';
    const payload = {
      connected, daemonFresh, state, stale,
      active: hasSession,
      playing: isPlaying,
      is_playing: isPlaying,
      title, artist,
      track: title,
      cover_url: coverUrl,
      position, duration,
      volume: toNumber(r.volume, 75),
      shuffle: Boolean(r.shuffle ?? r.shuffle_state ?? false),
      repeat,
      liked: Boolean(r.liked ?? r.is_liked ?? false),
      bpm: toNumber(r.bpm ?? r.tempo, 0),
      lyrics,
      current_lyric: currentLyric,
      currentLyric,
      hasLyrics: lyrics.length > 0,
      updatedAtMs,
      source: String(r.source || r.provider || 'spotify-daemon'),
      reason: reason || (!daemonFresh ? 'daemon_not_running' : state === 'waiting' ? 'waiting_for_spotify' : ''),
      platform: String(r.platform || '')
    };
    if (payload.hasLyrics) {
      let idx = 0;
      for (let i = 0; i < lyrics.length; i++) if (position + 0.15 >= lyrics[i].t) idx = i;
      if (!currentLyric) payload.current_lyric = lyrics[idx].text;
      payload.currentLyric = payload.current_lyric;
      payload.currentLyricIndex = idx;
    } else {
      payload.currentLyricIndex = -1;
    }
    return payload;
  }

  function spotifyLabel(sp) {
    const s = sp || {};
    if (s.state === 'offline' || !s.connected) {
      return { text: 'Spotify not connected', detail: s.reason === 'daemon_not_running' ? 'Start / relink the Spotify daemon' : (s.reason || 'Open the desktop Spotify app'), tone: 'err' };
    }
    if (s.state === 'waiting') return { text: 'Spotify linked — waiting for a track', detail: 'Start playback in the desktop app', tone: 'warn' };
    if (s.state === 'paused') return { text: 'Spotify paused', detail: s.title || 'Playback is paused', tone: 'warn' };
    return { text: 'Spotify connected', detail: `${s.title || 'Track'} — ${s.artist || 'Unknown artist'}`, tone: 'ok' };
  }

  const SHARED = {
    SKINS, SKIN_COLORS, SKIN_BY_ID, EXPRESSIONS, EMPTY_FILLS, FACE_PARAMS,
    skinColor, skinSvg, faceParams, faceRigSvg, avatarSvg, drawAvatar, normalizeSpotify, spotifyLabel
  };
  root.JarvisShared = SHARED;
  if (typeof module !== 'undefined' && module.exports) module.exports = SHARED;
})(typeof window !== 'undefined' ? window : globalThis);
