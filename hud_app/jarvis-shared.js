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

  // IDs come from persisted settings. Null prototypes prevent unknown names
  // such as "constructor" from being mistaken for catalogue entries.
  const SKIN_COLORS = Object.assign(Object.create(null), Object.fromEntries(SKINS.map(s => [s.id, s.color])));
  const SKIN_BY_ID = Object.assign(Object.create(null), Object.fromEntries(SKINS.map(s => [s.id, s])));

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
    { id: 'agenda', label: 'Next saved reminder' },
    { id: 'clock',  label: 'Clock, date & system pulse' },
    { id: 'custom', label: 'Your custom message' },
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
    return { ...FACE_PARAMS.neutral, ...(Object.prototype.hasOwnProperty.call(FACE_PARAMS, expr) ? FACE_PARAMS[expr] : {}) };
  }

  function skinColor(id, fallback) {
    return SKIN_COLORS[id] || fallback || SKIN_COLORS.classic;
  }

  // The same softly lit, floating robot is used for every skin. These are
  // material palettes (highlight, midtone, shadow), not separate silhouettes:
  // helmets, glass, fins, arms and chest plates all take on the skin's finish.
  const ROBOT_MATERIALS = {
    classic:    { shell: ['#F4F4F5','#C8C9D0','#7180A9'], body: ['#F0F1F2','#C4C6D0','#5B70B4'], glass: ['#275BD2','#0738B8','#061C70'], trim: ['#3BD1D1','#0D9DAB','#075A78'] },
    stark_mk85: { shell: ['#F17870','#A31927','#4F0D20'], body: ['#E45549','#9D1828','#4E1025'], glass: ['#3979BC','#073E77','#041C3F'], trim: ['#FFE08A','#DDAA36','#805014'] },
    samurai:    { shell: ['#DA7771','#8A2730','#3E142C'], body: ['#C25B55','#812831','#36172F'], glass: ['#7A588C','#33224C','#13162F'], trim: ['#FDE298','#C6963D','#704619'] },
    ninja:      { shell: ['#8192A9','#394359','#17192E'], body: ['#718099','#303A50','#15192F'], glass: ['#59469B','#221D54','#0A1129'], trim: ['#DCA3F9','#8C48C3','#4C246C'] },
    crown:      { shell: ['#FFF5D8','#E2D4BE','#9C8E86'], body: ['#FFF4DC','#E2D0B5','#897B90'], glass: ['#7758B4','#38247E','#171347'], trim: ['#FFF0A0','#D9AB38','#80541B'] },
    dj:         { shell: ['#F4FCFF','#BACDDC','#617C9A'], body: ['#E9F9FC','#ADC6D6','#536B9A'], glass: ['#255EAA','#082F69','#071836'], trim: ['#FF97E5','#D94FA9','#842E7A'] },
    wizard:     { shell: ['#C6B1E3','#78629A','#393451'], body: ['#B7A0DA','#6E578F','#34304C'], glass: ['#8462C4','#442A86','#1A174A'], trim: ['#F1D8FF','#B779E2','#674093'] },
    astronaut:  { shell: ['#FFFFFF','#D7E3ED','#8BA2B7'], body: ['#FFFFFF','#CCDDE9','#7792B4'], glass: ['#3C85C3','#185486','#0A264A'], trim: ['#A4EBFF','#49AACA','#23637E'] },
    demon:      { shell: ['#D96975','#8A2539','#3D1429'], body: ['#C75665','#7C2035','#391428'], glass: ['#993D56','#4F142D','#220E25'], trim: ['#FF9987','#D53A42','#7D1829'] },
    halo:       { shell: ['#FFFDF2','#E6E2D4','#ABA8B3'], body: ['#FFFDF5','#E2DFD7','#9B9DB7'], glass: ['#70A9C4','#3E6A97','#1E355C'], trim: ['#FFF6B7','#E9C65D','#A57227'] },
    pirate:     { shell: ['#777D89','#343D50','#171B29'], body: ['#777C88','#343A4A','#171A2A'], glass: ['#465B79','#1C2D46','#10182B'], trim: ['#F2C57D','#B77A39','#714422'] },
    viking:     { shell: ['#D6E4E6','#91A8B0','#536C7B'], body: ['#D1E0E1','#879FAA','#465E7B'], glass: ['#4E9CB6','#215A7A','#112A4E'], trim: ['#FFD1A1','#B67942','#75441F'] },
    detective:  { shell: ['#D8BFA2','#A28269','#574A48'], body: ['#D3B89A','#92735B','#534654'], glass: ['#67798C','#344D66','#172539'], trim: ['#FFCE88','#C8873B','#785023'] },
    neko:       { shell: ['#FFF1F8','#E4C4DC','#9D83AD'], body: ['#FFEBF5','#DDB7D2','#8F7DAA'], glass: ['#9956A6','#5A2779','#271940'], trim: ['#FFB7E3','#EB65A6','#973C78'] },
    pharaoh:    { shell: ['#FFF2BE','#D3B36A','#887141'], body: ['#FAE8AB','#C3A259','#76625A'], glass: ['#326EAD','#174D91','#09265A'], trim: ['#FFE597','#DDAF37','#96691E'] },
    tophat:     { shell: ['#A6B1BF','#5D697C','#272D43'], body: ['#A0ADBC','#536276','#252E48'], glass: ['#47769F','#20496D','#0C1E3C'], trim: ['#C1ECFC','#6CB6D3','#326884'] },
    santa:      { shell: ['#FFA6A2','#CD434B','#742639'], body: ['#F78A87','#BB3443','#6B2438'], glass: ['#518B9C','#235B72','#102D4B'], trim: ['#FFFFFF','#D8E8E7','#94ABB9'] },
    chef:       { shell: ['#FFFFFF','#E3E6E8','#A8B6C6'], body: ['#FFFFFF','#E0E4E7','#98ABC1'], glass: ['#5B99B1','#316B89','#183853'], trim: ['#FFECBE','#D6C394','#9A885E'] },
    nova:       { shell: ['#D6C0FD','#8974CA','#413D78'], body: ['#CBB1FB','#7968BA','#383765'], glass: ['#9A6DDD','#4C36A4','#211B5A'], trim: ['#FFECA1','#E5AD51','#A76537'] },
    void:       { shell: ['#8C94A9','#3F495E','#171D2E'], body: ['#808B9F','#354055','#131A2C'], glass: ['#51467C','#231E4C','#0C1025'], trim: ['#A0ABC7','#4A5D7D','#28364F'] },
    chronos:    { shell: ['#E7D1A8','#A78A64','#5D4D49'], body: ['#DCC39A','#987B58','#514454'], glass: ['#6D7992','#374962','#1B293F'], trim: ['#FFDFA2','#C8914B','#775229'] },
    spectre:    { shell: ['#EDF5FA','#B9CAD5','#758F9E'], body: ['#E4F1F5','#AFC4D1','#70899F'], glass: ['#76B6C2','#3A758E','#1C405B'], trim: ['#D9FAF6','#83C9CB','#48828B'] },
    forge:      { shell: ['#C7BAB0','#70615F','#34303B'], body: ['#B6AAA2','#655758','#2C2A38'], glass: ['#9E4E3F','#5A2529','#2B1725'], trim: ['#FFD186','#EA6A35','#8E2823'] },
    prism:      { shell: ['#E7FAFF','#B6D4E7','#708AAB'], body: ['#E0F6FF','#AAC9DF','#637FA7'], glass: ['#528FC5','#245798','#102C5C'], trim: ['#A8F8FA','#35BACD','#287191'] }
  };

  let avatarSerial = 0;
  function avatarUid(value) {
    // SVG paint-server IDs are document-wide, even inside separate inline SVGs.
    // A caller can supply a stable ID; otherwise make every instance unique.
    return String(value || `instance_${++avatarSerial}`).replace(/[^a-zA-Z0-9_-]/g, '_');
  }
  function avatarColor(value, fallback) {
    return /^#[0-9a-f]{3}([0-9a-f]{3})?$/i.test(String(value || '')) ? value : fallback;
  }

  // Both windows and Electron use the same validated accent, including zero
  // channels and shorthand hex colors. Never interpolate arbitrary settings
  // into SVG/CSS, and leave each skin's material gradients untouched.
  function normalizeHex(value, fallback) {
    const candidate = String(value || '').trim();
    const safeFallback = avatarColor(String(fallback || '').trim(), '#00F0FF');
    const hex = String(avatarColor(candidate, safeFallback));
    return (hex.length === 4 ? '#' + [...hex.slice(1)].map(c => c + c).join('') : hex).toUpperCase();
  }
  function hexToRgb(value, fallback) {
    const hex = normalizeHex(value, fallback);
    return [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
  }
  function faceMouthPath(curve, open) {
    const bend = Number(curve) || 0;
    const amount = Number(open) || 0;
    return amount > 0.25
      ? `M32.5,31 Q34.2,${(31.0 + 0.7 + amount * 0.85).toFixed(2)} 35.9,31 Q34.2,${(31.0 - 0.7 - amount * 0.85).toFixed(2)} 32.5,31 Z`
      : `M31.4,31 Q34.2,${(31.0 + bend * 0.32).toFixed(2)} 37,31`;
  }

  // Headwear is seated on the same helmet and shaded with the skin's metal.
  // It never replaces the side pods, visor or little raised centre crest.
  function headgearSvg(id, uid) {
    const trim = `url(#trim_${uid})`;
    const shell = `url(#shell_${uid})`;
    const dark = `url(#dark_${uid})`;
    const gear = {
      stark_mk85: `<path d="M26 8.5 L28.4 5.7 Q32.8 4.7 37.7 6.4 L40 9.5 L37 12.5 L29 12.3 Z" fill="${trim}" stroke="#FFE6A0" stroke-opacity=".55" stroke-width=".4"/><path d="M29 8.5 Q33 7.4 37 8.8" fill="none" stroke="#FFF4C3" stroke-opacity=".65" stroke-width=".7"/>`,
      samurai: `<path d="M25 10 Q19 8 16 3.5 Q17 8.4 21.2 11.6 M39 10 Q45 8 48 3.5 Q47 8.4 42.8 11.6" fill="none" stroke="${trim}" stroke-width="2.2" stroke-linecap="round"/><path d="M28 9.6 Q32 6.9 36 9.6 L34.6 11.8 L29.4 11.8 Z" fill="${trim}"/>`,
      ninja: `<path d="M17 15.1 Q32 10.1 48 15.3 L47.1 17 Q32 12.5 17.4 17 Z" fill="${dark}"/><path d="M28 12.8 Q32 12.1 36 12.8 L35.3 15.2 Q32 14.6 28.7 15.3 Z" fill="${trim}"/><path d="M30 13.9 L34 13.7" stroke="#F8E8FF" stroke-width=".45"/>`,
      crown: `<path d="M23.8 10 L22.8 3.3 L27.7 5.9 L32 1.2 L36.3 5.9 L41.2 3.3 L40.2 10.1 Q32 8.6 23.8 10 Z" fill="${trim}" stroke="#FFF3BA" stroke-width=".45"/><path d="M24.5 8.3 Q32 7.1 39.4 8.3" fill="none" stroke="#FFF5D0" stroke-opacity=".7" stroke-width=".55"/><circle cx="32" cy="6" r="1" fill="#8153AF"/>`,
      dj: `<path d="M13.7 20 Q15 7.5 32 7 Q48 7.1 51 20" fill="none" stroke="${dark}" stroke-width="2.5"/><path d="M14.3 19 Q15.8 8.5 32 8.3 Q47.5 8.5 50.3 19" fill="none" stroke="${trim}" stroke-width="1"/><path d="M5.7 22.3 Q7.5 20.7 9 21.1 L9 30.8 Q7.3 31.1 5.9 29.6 Z M53.6 21.3 Q55.2 21.3 56 23 L56 29.3 Q55.1 30.7 53.6 30.6 Z" fill="${trim}"/>`,
      wizard: `<path d="M22.2 9.4 Q26.7 8.4 42.3 9.4 Q39.6 7.7 35.4 1 Q32 3.1 30.9 2.2 Q29 6.1 22.2 9.4 Z" fill="${dark}" stroke="#D7AAFA" stroke-width=".45"/><path d="M21.5 9.4 Q31.9 7.6 42.7 9.6 Q32.2 11.2 21.5 9.4" fill="${trim}"/><path d="M34.9 4.3 l.45 1 1.05 .15 -.8 .7 .2 1 -.9 -.52 -.9 .52 .2 -1 -.8 -.7 1.05 -.15 Z" fill="#FFF2C4"/>`,
      astronaut: `<path d="M12.4 24.2 C12.1 13.7 20 7.6 33 7.7 C45.3 7.7 53.4 14.5 53.4 24.2" fill="none" stroke="#CEF4FF" stroke-opacity=".75" stroke-width="1.1"/><path d="M14.9 17 Q18 11 24 10" fill="none" stroke="#FFFFFF" stroke-opacity=".6" stroke-linecap="round" stroke-width=".8"/>`,
      demon: `<path d="M23 10.2 Q17 8.6 17.6 2.4 Q20.5 7.2 25.5 7.9 Z M41 10.2 Q47 8.6 46.4 2.4 Q43.5 7.2 38.5 7.9 Z" fill="${trim}" stroke="#FFB19A" stroke-opacity=".5" stroke-width=".4"/>`,
      halo: `<ellipse cx="32" cy="3.6" rx="11.2" ry="2.35" fill="none" stroke="#8E631F" stroke-width="1.8"/><ellipse cx="32" cy="3.1" rx="11.2" ry="2.35" fill="none" stroke="${trim}" stroke-width="1.35"/><path d="M23 2.5 Q29 .5 37 1.6" fill="none" stroke="#FFF9CD" stroke-width=".55" stroke-linecap="round"/>`,
      pirate: `<path d="M21 10 Q22 3.7 26 4.6 Q32 6.7 38 4.6 Q42 3.7 43 10 Q32 8.1 21 10 Z" fill="${dark}" stroke="${trim}" stroke-width=".7"/><path d="M20 10 Q32 8 44 10.2" fill="none" stroke="${trim}" stroke-width="1"/><path d="M30.2 7.1 l3.6 0 M32 5.4 l0 3.4" stroke="#F4E6CA" stroke-width=".6"/>`,
      viking: `<path d="M22.5 10.5 Q15.5 9.4 16 3 Q18.4 7.4 24.5 7.5 Z M41.5 10.5 Q48.5 9.4 48 3 Q45.6 7.4 39.5 7.5 Z" fill="#F8F4E5" stroke="${trim}" stroke-width=".7"/><path d="M28 9 Q32 7.7 36 9" fill="none" stroke="${trim}" stroke-width="1.2"/>`,
      detective: `<path d="M24.5 9 L26 3.3 Q31.8 1.7 38 3.3 L39.5 9 Z" fill="${dark}" stroke="${trim}" stroke-width=".5"/><path d="M22 9.2 Q32 7.5 42 9.2 Q32 11.5 22 9.2 Z" fill="${trim}"/><path d="M26 7.1 Q32 6.1 38 7.1" stroke="#E0B477" stroke-width=".65" fill="none"/>`,
      neko: `<path d="M20 11 L19 2.6 Q24 3.5 28 8.8 Z M44 11 L45 2.6 Q40 3.5 36 8.8 Z" fill="${shell}" stroke="${trim}" stroke-width=".65"/><path d="M20.8 4.5 L21.5 9.2 L25.3 8.4 Z M43.2 4.5 L42.5 9.2 L38.7 8.4 Z" fill="${trim}"/>`,
      pharaoh: `<path d="M25 10 Q25 4.5 32 3.1 Q39 4.5 39 10 L36.8 11 Q32 9.1 27.2 11 Z" fill="${trim}"/><path d="M28 9 L28 5.8 M32 8.5 L32 4.8 M36 9 L36 5.8" stroke="#2A6C9E" stroke-width="1"/><path d="M31 5.1 Q32 2.3 33 5.1" fill="none" stroke="#FFF1BA" stroke-width=".7"/>`,
      tophat: `<path d="M25 9 L25.8 1.6 Q32 .5 38.2 1.6 L39 9 Z" fill="${dark}" stroke="#9AB7C8" stroke-width=".4"/><path d="M22.4 9 Q32 7.6 41.6 9 Q32 11 22.4 9 Z" fill="${dark}" stroke="${trim}" stroke-width=".6"/><path d="M25.6 7 Q32 6.2 38.4 7" fill="none" stroke="${trim}" stroke-width="1.2"/>`,
      santa: `<path d="M22 9.3 Q27 1 34 1.4 Q39 1.7 42 6.3 L44 9.3 Q33 7 22 9.3 Z" fill="#C6283E" stroke="#F17879" stroke-width=".5"/><path d="M21.7 9.4 Q32 7.4 42.5 9.5" fill="none" stroke="#FFF9F7" stroke-width="2" stroke-linecap="round"/><circle cx="43.4" cy="7.5" r="2" fill="${shell}"/>`,
      chef: `<path d="M24 8.9 L24.5 5.7 Q21.8 4 24.4 2.5 Q26.2 1.5 28 2.7 Q31.6 .2 34.5 2.5 Q37 1.4 39 3 Q40.4 4.1 39.1 5.9 L39.5 9 Q32 7.9 24 8.9 Z" fill="${shell}" stroke="#AFC5D0" stroke-width=".45"/><path d="M24.3 7.6 Q32 6.6 39.4 7.6" fill="none" stroke="#AFC5D0" stroke-opacity=".7" stroke-width=".55"/>`,
      nova: `<path d="M32 3.7 l1.2 2.9 3.2 .25 -2.45 2.05 .75 3.1 -2.7 -1.65 -2.7 1.65 .75 -3.1 -2.45 -2.05 3.2 -.25 Z" fill="${trim}" stroke="#FFF5CD" stroke-width=".35"/>`,
      void: `<ellipse cx="32" cy="8.3" rx="6.8" ry="2.2" fill="${dark}" stroke="${trim}" stroke-width=".55"/><ellipse cx="32" cy="8" rx="3.2" ry=".8" fill="#C7B6F5" opacity=".6"/>`,
      chronos: `<circle cx="32" cy="8.2" r="3.3" fill="${trim}" stroke="#FFEBC2" stroke-width=".4"/><circle cx="32" cy="8.2" r="2.3" fill="${dark}"/><path d="M32 6.6 v1.7 l1.1 .8" fill="none" stroke="#FFE4B0" stroke-width=".55" stroke-linecap="round"/>`,
      spectre: `<path d="M24 9 Q32 5.4 40 9" fill="none" stroke="${trim}" stroke-width="1.2" stroke-linecap="round"/><path d="M27 8.1 Q32 6.6 37 8.1" fill="none" stroke="#F3FFFE" stroke-opacity=".65" stroke-width=".5"/>`,
      forge: `<path d="M26 9.8 L27 5.7 L30 4.6 L32 6 L34 4.6 L37 5.7 L38 9.8 Z" fill="${dark}" stroke="${trim}" stroke-width=".65"/><path d="M28 8.5 L31 6.7 L32 8 L33 6.7 L36 8.5" fill="none" stroke="#FFC16C" stroke-width=".5"/>`,
      prism: `<path d="M26 9 L29 4.2 L32 6 L35 4.2 L38 9 L32 11.3 Z" fill="${trim}" stroke="#D7FFFF" stroke-width=".5"/><path d="M29 4.2 L32 11.3 L35 4.2 M26 9 L38 9" fill="none" stroke="#D6FAFF" stroke-opacity=".65" stroke-width=".5"/>`
    };
    return gear[id] || '';
  }

  function chestMarkSvg(id) {
    const marks = {
      stark_mk85: '<circle cx="34" cy="49.4" r="2.4" fill="#D7FFFF" opacity=".95"/><circle cx="34" cy="49.4" r="1.35" fill="#46D8FA"/>',
      samurai: '<path d="M30.5 47.7 L34 50.8 L37.5 47.7 M31.5 50.7 L34 52.7 L36.5 50.7" fill="none" stroke="#FFF0BB" stroke-width=".7" stroke-linecap="round"/>',
      ninja: '<path d="M34 46.8 L34.7 48.8 L36.8 49.4 L34.7 50.1 L34 52.1 L33.3 50.1 L31.2 49.4 L33.3 48.8 Z" fill="#F4D2FF" opacity=".85"/>',
      crown: '<path d="M30.8 50.7 L30 47.4 L32.2 48.5 L34 46.6 L35.8 48.5 L38 47.4 L37.2 50.7 Z" fill="#FFF5C4" opacity=".85"/>',
      dj: '<path d="M31.4 50.8 V48.6 M33.1 51.4 V47.3 M34.9 51.1 V48 M36.6 50.7 V48.8" stroke="#F9E8FF" stroke-width=".85" stroke-linecap="round"/>',
      wizard: '<path d="M34 46.6 l.8 2 2.1 .2 -1.6 1.3 .5 2 -1.8 -1.1 -1.8 1.1 .5 -2 -1.6 -1.3 2.1 -.2 Z" fill="#FFF2C4"/>',
      astronaut: '<circle cx="34" cy="49.4" r="2.3" fill="none" stroke="#EDFCFF" stroke-width=".7"/><path d="M31.4 50.5 Q34 46.8 36.9 48.4" fill="none" stroke="#EDFCFF" stroke-width=".6"/>',
      demon: '<path d="M31 47.5 Q32 50.3 34 51.6 Q36 50.3 37 47.5 L35.1 48.4 L34 47.5 L32.9 48.4 Z" fill="#FFD8C4" opacity=".85"/>',
      halo: '<ellipse cx="34" cy="49.3" rx="3" ry="1.4" fill="none" stroke="#FFF9D5" stroke-width=".9"/>',
      pirate: '<circle cx="34" cy="48.5" r="1.5" fill="#F7EBD6"/><path d="M31.8 51.8 L36.2 49.8 M31.8 49.8 L36.2 51.8" stroke="#F7EBD6" stroke-width=".6" stroke-linecap="round"/>',
      viking: '<path d="M34 46.8 V52.4 M32 48.5 L34 47.4 L36 48.5 M32 50.8 L34 49.7 L36 50.8" fill="none" stroke="#FFF0D8" stroke-width=".65"/>',
      detective: '<path d="M31 49 Q34 47.5 37 49 M32 48.3 L32.5 46.9 L35.5 46.9 L36 48.3" fill="none" stroke="#FFF0D2" stroke-width=".7"/>',
      neko: '<path d="M31 47 L31.3 51 Q34 53 36.7 51 L37 47 L35 48 L33 48 Z" fill="none" stroke="#FFF0F9" stroke-width=".7"/><circle cx="33" cy="49.7" r=".35" fill="#FFF0F9"/><circle cx="35" cy="49.7" r=".35" fill="#FFF0F9"/>',
      pharaoh: '<path d="M31 50.8 L34 46.5 L37 50.8 Z M32.2 49.3 H35.8" fill="none" stroke="#FFF6D0" stroke-width=".7"/>',
      tophat: '<circle cx="34" cy="49.5" r="2.4" fill="none" stroke="#E6FAFF" stroke-width=".65"/><path d="M35.7 51.2 L37.1 52.5" stroke="#E6FAFF" stroke-width=".55"/>',
      santa: '<path d="M34 46.8 V52.2 M31.7 48 L36.3 51 M36.3 48 L31.7 51" stroke="#FFFFFF" stroke-width=".7" stroke-linecap="round"/>',
      chef: '<path d="M31.7 48.8 Q30.6 47 32.4 46.9 Q34 45.8 35.6 46.9 Q37.4 47 36.3 48.8 L36 51.5 H32 Z" fill="#FFFDF4" opacity=".9"/>',
      nova: '<path d="M34 46.4 l.9 2.2 2.4 .2 -1.8 1.5 .5 2.2 -2 -1.2 -2 1.2 .5 -2.2 -1.8 -1.5 2.4 -.2 Z" fill="#FFF6C5"/>',
      void: '<circle cx="34" cy="49.4" r="2.4" fill="#10132B" stroke="#C4BBEA" stroke-width=".6"/><path d="M30.7 49.7 Q34 46.4 37.3 49" fill="none" stroke="#C4BBEA" stroke-width=".5"/>',
      chronos: '<circle cx="34" cy="49.4" r="2.5" fill="none" stroke="#FFF1D0" stroke-width=".65"/><path d="M34 47.8 V49.5 L35.2 50.2" fill="none" stroke="#FFF1D0" stroke-width=".6"/>',
      spectre: '<path d="M32 51.4 Q32 47.1 34 47.1 Q36 47.1 36 51.4 L35 50.8 L34 51.5 L33 50.8 Z" fill="#F1FFFD" opacity=".8"/>',
      forge: '<path d="M34 46.5 Q31.3 49 32.5 51 Q34 52.7 35.6 51 Q36.6 49.3 34 46.5 Z" fill="#FFF0B1"/><path d="M34 49 Q33 50.5 34 51.1 Q35 50.5 34 49 Z" fill="#F28543"/>',
      prism: '<path d="M34 46.5 L37 49.4 L34 52.3 L31 49.4 Z M31 49.4 H37 M34 46.5 V52.3" fill="none" stroke="#F0FFFF" stroke-width=".7"/>'
    };
    return marks[id] || '';
  }

  function outfitSvg(id, uid) {
    const trim = `url(#trim_${uid})`;
    if (['samurai', 'ninja', 'pirate', 'detective', 'tophat', 'pharaoh', 'chef'].includes(id)) {
      return `<path d="M20.3 39.9 Q23 40.8 25.4 43.3 L23.4 45 Q21 43.4 19.8 42.9 Z M46.1 39.9 Q43.4 40.8 41 43.3 L43 45 Q45.4 43.4 46.6 42.9 Z" fill="${trim}" opacity=".72"/><path d="M20.2 42.8 Q21.8 44.1 23.5 44.7 M46.2 42.8 Q44.6 44.1 42.9 44.7" fill="none" stroke="#FFFFFF" stroke-opacity=".26" stroke-width=".45"/>`;
    }
    return '';
  }

  /** One scalable 3D-styled SVG model for the gallery, HUD and previews. */
  function faceRigSvg(skinId, color, size, opts) {
    const o = opts || {};
    const id = SKIN_BY_ID[skinId] ? skinId : 'classic';
    const c = avatarColor(color, skinColor(id));
    const requestedSize = Number(size);
    const sz = Number.isFinite(requestedSize) && requestedSize > 0 ? requestedSize : 68;
    const uid = avatarUid(o.uid);
    const expr = String(o.eyes === 'dizzy' ? 'dizzy' : (o.expr || o.expression || 'neutral')).replace(/[^a-zA-Z0-9_-]/g, '');
    const activeExpr = EXPRESSIONS.some(e => e.id === expr) ? expr : 'neutral';
    // Auto is for a single live companion; galleries pause until hovered/focused.
    const motion = ['auto', 'hover', 'off'].includes(o.motion) ? o.motion : 'auto';
    const p = faceParams(activeExpr);
    const m = ROBOT_MATERIALS[id];
    const vars = `--skin-glow:${c};--left-eye:${p.leftEye};--right-eye:${p.rightEye};--pupil:${p.pupil};--brow-y:${p.browY * 0.5}px;--brow-left:${p.browLeft}deg;--brow-right:${p.browRight}deg;--lid:${p.lid};--blush:${p.blush};`;
    const defs = `<defs>
      <radialGradient id="shell_${uid}" cx="34%" cy="20%" r="83%"><stop stop-color="${m.shell[0]}"/><stop offset=".55" stop-color="${m.shell[1]}"/><stop offset="1" stop-color="${m.shell[2]}"/></radialGradient>
      <radialGradient id="body_${uid}" cx="37%" cy="13%" r="91%"><stop stop-color="${m.body[0]}"/><stop offset=".53" stop-color="${m.body[1]}"/><stop offset="1" stop-color="${m.body[2]}"/></radialGradient>
      <radialGradient id="arm_${uid}" cx="33%" cy="18%" r="91%"><stop stop-color="${m.shell[0]}"/><stop offset=".53" stop-color="${m.shell[1]}"/><stop offset="1" stop-color="${m.shell[2]}"/></radialGradient>
      <linearGradient id="ear_${uid}" x1="0" y1="0" x2="1" y2="1"><stop stop-color="${m.shell[0]}"/><stop offset=".55" stop-color="${m.shell[1]}"/><stop offset="1" stop-color="${m.shell[2]}"/></linearGradient>
      <linearGradient id="trim_${uid}" x1=".1" y1="0" x2=".8" y2="1"><stop stop-color="${m.trim[0]}"/><stop offset=".48" stop-color="${m.trim[1]}"/><stop offset="1" stop-color="${m.trim[2]}"/></linearGradient>
      <linearGradient id="dark_${uid}" x1="0" y1="0" x2=".8" y2="1"><stop stop-color="${m.glass[0]}"/><stop offset=".45" stop-color="${m.glass[1]}"/><stop offset="1" stop-color="${m.glass[2]}"/></linearGradient>
      <radialGradient id="glass_${uid}" cx="45%" cy="34%" r="72%"><stop stop-color="${m.glass[0]}"/><stop offset=".58" stop-color="${m.glass[1]}"/><stop offset="1" stop-color="${m.glass[2]}"/></radialGradient>
      <linearGradient id="shine_${uid}" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#FFFFFF" stop-opacity=".48"/><stop offset="1" stop-color="#BFE9FF" stop-opacity=".05"/></linearGradient>
      <linearGradient id="bezel_${uid}" x1="0" y1="0" x2=".2" y2="1"><stop stop-color="#FFFFFF" stop-opacity=".65"/><stop offset=".52" stop-color="${m.shell[2]}"/><stop offset="1" stop-color="${m.shell[2]}"/></linearGradient>
      <filter id="led_${uid}" x="-80%" y="-150%" width="260%" height="400%"><feGaussianBlur stdDeviation=".9"/></filter>
    </defs>`;
    const extras = {
      thinking: `<circle cx="48.6" cy="15.3" r="1.45" fill="none" stroke="${c}" stroke-width=".7"/><circle cx="51.6" cy="12.1" r=".9" fill="none" stroke="${c}" stroke-width=".7"/>`,
      listening: `<path d="M10 23 Q7.5 26 10 29 M55.5 23 Q58 26 55.5 29" fill="none" stroke="${c}" stroke-width=".9" stroke-linecap="round"/>`,
      speaking: `<path d="M9.8 22 L7.8 20.8 M9.3 26 L6.8 26 M55.5 22 L57.5 20.8 M56 26 L58.5 26" fill="none" stroke="${c}" stroke-width=".8" stroke-linecap="round"/>`,
      surprised: `<path d="M34.2 18.3 V20.3 M34.2 21.8 v.1" stroke="${c}" stroke-width="1" stroke-linecap="round"/>`,
      sleepy: `<text x="50" y="13" font-size="5.5" font-family="sans-serif" font-weight="bold" fill="${c}">z</text>`,
      confused: `<text x="48.7" y="18" font-size="6" font-family="sans-serif" font-weight="bold" fill="${c}">?</text>`,
      celebrating: `<path d="M11 15 l1.1 -2.4 1.1 2.4 2.4 1 -2.4 1 -1.1 2.3 -1.1 -2.3 -2.4 -1 Z M51 13 l.8 -1.8 .8 1.8 1.8 .8 -1.8 .8 -.8 1.8 -.8 -1.8 -1.8 -.8 Z" fill="#FFE88D"/>`,
      focused: `<path d="M32 19 h4 M34 17 v4" fill="none" stroke="${c}" stroke-width=".65" opacity=".8"/>`,
      sad: `<path d="M47.1 29 Q48.6 31 47.1 32 Q45.6 31 47.1 29 Z" fill="#86DBFF" opacity=".9"/>`
    };
    const extraSvg = Object.entries(extras).map(([key, svg]) => `<g class="skin-expression-extra" data-expr="${key}" opacity="0">${svg}</g>`).join('');
    const extraRules = Object.keys(extras).map(key => `.skin-svg-bot[data-expression="${key}"] .skin-expression-extra[data-expr="${key}"]{opacity:.95;transform:none}`).join('\n');
    const style = `<style><![CDATA[
      .avatar-eye-left,.avatar-eye-right,.avatar-brow-left,.avatar-brow-right,.avatar-pupil,.avatar-lid,.skin-mouth,.skin-blush,.skin-expression-extra,.avatar-cool-shades,.avatar-dizzy-eye,.avatar-dizzy-stars,.avatar-love-eyes,.avatar-excited-eyes{transform-box:fill-box;transform-origin:center;transition:transform .42s cubic-bezier(.16,1,.3,1),opacity .28s ease}
      .avatar-eye-left{transform:translate(var(--eye-x,0px),var(--eye-y,0px)) scale(1,var(--left-eye,1))}
      .avatar-eye-right{transform:translate(var(--eye-x,0px),var(--eye-y,0px)) scale(1,var(--right-eye,1))}
      .avatar-brow-left{transform:translateY(var(--brow-y,0px)) rotate(var(--brow-left,0deg))}
      .avatar-brow-right{transform:translateY(var(--brow-y,0px)) rotate(var(--brow-right,0deg))}
      /* The LEDs follow the host theme; paint-server materials and headwear
         stay skin-specific. Presentation attributes remain offline fallbacks. */
      .skin-svg-bot .robot-visor,.skin-svg-bot .avatar-pupil,.skin-svg-bot .avatar-brow path,
      .skin-svg-bot .avatar-cool-shades path,.skin-svg-bot .skin-expression-extra [stroke]:not([stroke="none"]){stroke:var(--skin-glow)}
      .skin-svg-bot .avatar-dizzy-stars,.skin-svg-bot .skin-expression-extra text{fill:var(--skin-glow)}
      .skin-svg-bot[data-expression="angry"] .avatar-brow,.skin-svg-bot[data-expression="sad"] .avatar-brow,
      .skin-svg-bot[data-expression="thinking"] .avatar-brow,.skin-svg-bot[data-expression="confused"] .avatar-brow{opacity:.8}
      .skin-svg-bot[data-expression="angry"] .avatar-brow path{stroke:#FF8C8C}
      .avatar-pupil{transform:scale(var(--pupil,1))}
      .avatar-lid{transform:scaleY(var(--lid,0));transform-origin:top center}
      .skin-blush{opacity:var(--blush,.3)}
      .skin-expression-extra{opacity:0;transform:translateY(2px) scale(.9)}
      ${extraRules}
      .avatar-cool-shades,.avatar-dizzy-eye,.avatar-dizzy-stars,.avatar-love-eyes,.avatar-excited-eyes{opacity:0}
      .skin-svg-bot[data-expression="cool"] .avatar-cool-shades{opacity:1}
      .skin-svg-bot[data-expression="cool"] .avatar-eye,
      .skin-svg-bot[data-expression="dizzy"] .avatar-eye,
      .skin-svg-bot[data-expression="love"] .avatar-eye,
      .skin-svg-bot[data-expression="excited"] .avatar-eye{opacity:0}
      .skin-svg-bot[data-expression="dizzy"] .avatar-dizzy-eye,.skin-svg-bot[data-expression="dizzy"] .avatar-dizzy-stars,
      .skin-svg-bot[data-expression="love"] .avatar-love-eyes,.skin-svg-bot[data-expression="excited"] .avatar-excited-eyes{opacity:1}
      @media (prefers-reduced-motion:reduce){.skin-svg-bot *{transition:none!important;animation:none!important}}
    ]]></style>`;
    const eye = (side, x) => {
      const d = `M${(x - 3).toFixed(1)} 26.1 Q${x.toFixed(1)} 22.2 ${(x + 3).toFixed(1)} 26.1`;
      const height = side === 'left' ? p.leftEye : p.rightEye;
      // Presentation transform is a fallback for renderers without CSS vars;
      // browser CSS overrides it with the continuously animated transform.
      const initial = `translate(0 ${(25 * (1 - height)).toFixed(2)}) scale(1 ${height})`;
      return `<g class="avatar-eye avatar-eye-${side}" transform="${initial}"><g class="skin-eye"><path class="avatar-pupil" d="${d}" fill="none" stroke="${c}" stroke-width="4.6" stroke-linecap="round" opacity=".9" filter="url(#led_${uid})"/><path class="skin-eye-shape" d="${d}" fill="none" stroke="#DDFFFF" stroke-width="2.15" stroke-linecap="round"/><path class="skin-eye-shine" d="M${(x - 2.2).toFixed(1)} 25.2 Q${x.toFixed(1)} 23 ${(x + .8).toFixed(1)} 23.8" fill="none" stroke="#FFFFFF" stroke-width=".55" stroke-linecap="round" opacity=".9"/><path class="avatar-lid" d="M${(x - 4).toFixed(1)} 22.8 Q${x.toFixed(1)} 22.1 ${(x + 4).toFixed(1)} 22.8 L${(x + 4).toFixed(1)} 25.2 Q${x.toFixed(1)} 23.9 ${(x - 4).toFixed(1)} 25.2 Z" fill="${m.glass[1]}" opacity="${p.lid}"/></g></g>`;
    };
    const heart = x => `<path d="M${x} 27.6 C${x - 5} 24.3 ${x - 2.9} 21.4 ${x} 23.5 C${x + 2.9} 21.4 ${x + 5} 24.3 ${x} 27.6 Z"/>`;
    const star = x => `<path d="M${x} 21.9 l.95 2.2 2.3 .2 -1.75 1.5 .5 2.3 -2 -1.2 -2 1.2 .5 -2.3 -1.75 -1.5 2.3 -.2 Z"/>`;
    const face = `<g class="avatar-face-rig" data-active="true">
      <g class="avatar-brow avatar-brow-left" opacity=".13"><path d="M22.6 21.6 Q26.1 20.6 29.5 21.6" fill="none" stroke="${c}" stroke-width=".65" stroke-linecap="round"/></g>
      <g class="avatar-brow avatar-brow-right" opacity=".13"><path d="M38.6 21.6 Q42.1 20.6 45.5 21.6" fill="none" stroke="${c}" stroke-width=".65" stroke-linecap="round"/></g>
      ${eye('left', 26.1)}${eye('right', 42.1)}
      <g class="avatar-cool-shades" opacity="0"><path d="M21.7 22.9 h8.8 l-.8 4.5 q-3.5 1.5 -7.2 0 Z M37.7 22.9 h8.8 l-.8 4.5 q-3.5 1.5 -7.2 0 Z" fill="#08152C" stroke="${c}" stroke-width=".7"/><path d="M30.5 24 h7.2" stroke="${c}" stroke-width=".7"/></g>
      <g fill="none" stroke="#DEFFFF" stroke-width="1" stroke-linecap="round"><path class="avatar-dizzy-eye" opacity="0" d="M25 23.5 C29 23.5 29 28.3 25.4 28.3 C22.4 28.3 22.4 24.8 25.4 24.8 C27.1 24.8 27.1 26.8 25.4 26.8"/><path class="avatar-dizzy-eye" opacity="0" d="M41 23.5 C45 23.5 45 28.3 41.4 28.3 C38.4 28.3 38.4 24.8 41.4 24.8 C43.1 24.8 43.1 26.8 41.4 26.8"/></g>
      <g class="avatar-dizzy-stars" fill="${c}" opacity="0"><path d="M21 17.7 l.6 1.4 1.4 .6 -1.4 .6 -.6 1.4 -.6 -1.4 -1.4 -.6 1.4 -.6 Z M47 17.7 l.6 1.4 1.4 .6 -1.4 .6 -.6 1.4 -.6 -1.4 -1.4 -.6 1.4 -.6 Z"/></g>
      <g class="avatar-love-eyes" fill="#FFD6F1" stroke="#FB77CA" stroke-width=".45" opacity="0">${heart(26.1)}${heart(42.1)}</g>
      <g class="avatar-excited-eyes" fill="#FFF4AD" stroke="#FFD158" stroke-width=".4" opacity="0">${star(26.1)}${star(42.1)}</g>
      <path class="skin-mouth" d="${faceMouthPath(p.mouthCurve, p.mouthOpen)}" fill="none" stroke="#CFFFFF" stroke-opacity=".52" stroke-width=".7" stroke-linecap="round" stroke-linejoin="round"/>
      <ellipse class="skin-blush" cx="20.8" cy="29.3" rx="2.5" ry="1" fill="#FF98BC" fill-opacity=".10"/><ellipse class="skin-blush" cx="47.1" cy="29.3" rx="2.5" ry="1" fill="#FF98BC" fill-opacity=".10"/>
      ${extraSvg}
    </g>`;
    const cuff = d => id === 'classic' ? '' : `<path d="${d}" fill="none" stroke="${m.trim[1]}" stroke-opacity=".55" stroke-width=".7" stroke-linecap="round"/>`;
    const faceAccessory = id === 'pirate'
      ? `<path d="M21.8 22.6 Q26.2 21.3 30.3 23.1 L29.5 28.2 Q26 29.6 22.6 27.6 Z" fill="url(#dark_${uid})" stroke="${m.trim[1]}" stroke-width=".6"/><path d="M22.1 23.1 L18.3 20.2" stroke="${m.trim[1]}" stroke-width=".65"/>`
      : id === 'tophat' ? `<circle cx="42.1" cy="25.2" r="4.6" fill="none" stroke="${m.trim[0]}" stroke-width=".65"/><path d="M45.4 28.3 L48 31" fill="none" stroke="${m.trim[0]}" stroke-width=".5"/>` : '';
    return `<svg data-skin="${id}" xmlns="http://www.w3.org/2000/svg" class="skin-svg-bot" data-expression="${activeExpr}" data-motion="${motion}" width="${sz}" height="${sz}" viewBox="0 0 64 68" style="overflow:visible;${vars}" aria-hidden="true">
      ${defs}${style}
      <g class="avatar-body"><g class="avatar-reaction"><g class="avatar-expression-body"><g class="avatar-body-motion">
        <g class="robot-arms">
          <g class="avatar-arm-left"><g class="avatar-arm-motion">
            <path d="M19.3 37.2 C15.4 37.5 11.6 41.5 9 46.2 C6.8 50.2 5.5 54.8 6.7 56.7 C7.7 58.5 10.1 58.8 12.5 57.4 C15.7 55.5 18.1 51.4 19.4 47.5 C20.6 43.9 20.8 39.1 19.3 37.2 Z" fill="url(#arm_${uid})"/>
            <path d="M7.1 52 Q8.2 45.7 12.5 41.5" fill="none" stroke="#FFFFFF" stroke-opacity=".34" stroke-width=".7" stroke-linecap="round"/>
            ${cuff('M8 53 Q10.7 54.7 13.6 54.7')}
          </g></g>
          <g class="avatar-arm-right"><g class="avatar-arm-motion">
            <path d="M44.6 40.9 C46.7 37.4 49.4 34.4 52.4 32.8 C55.5 31.1 58.6 31.6 59.8 33.4 C61.3 35.7 60.3 39.1 57.3 42.1 C54.3 45.3 50.8 47.9 46.3 48.9 C44.1 47.5 43.1 43.8 44.6 40.9 Z" fill="url(#arm_${uid})"/>
            <path d="M53.2 33.7 Q56.3 32.1 58.4 33.6" fill="none" stroke="#FFFFFF" stroke-opacity=".34" stroke-width=".7" stroke-linecap="round"/>
            ${cuff('M52.9 41.7 Q55.2 42.3 57 40.9')}
          </g></g>
        </g>
        <g class="robot-torso">
          <path d="M19.1 36.6 C17.2 39.5 17 45.9 18.9 51.6 C21 58.2 25.2 63.2 32 63.4 C38.6 63.7 43.6 59.7 46.1 53.7 C48.3 48.6 49.1 42.5 47.1 38.8 C45.4 35.5 39.4 34.5 32.9 34.4 C26.6 34.3 21.1 34.9 19.1 36.6 Z" fill="url(#body_${uid})"/>
          <path d="M20.1 40.4 Q19.4 44.2 20.3 48" fill="none" stroke="#FFFFFF" stroke-opacity=".27" stroke-width=".8" stroke-linecap="round"/>
          <ellipse cx="33" cy="38.2" rx="13.6" ry="2.6" fill="#07152E" opacity=".15"/>
          ${outfitSvg(id, uid)}
          <path class="robot-waist" d="M18.9 51.3 Q32.2 48.7 46.6 51" fill="none" stroke="${m.glass[2]}" stroke-width="1.15"/>
          <path d="M19.3 51.8 Q32.4 49.2 46.4 51.5" fill="none" stroke="#FFFFFF" stroke-opacity=".18" stroke-width=".38"/>
          <path d="M25.3 45.1 C26.2 43.4 29.2 43 33.9 43 C38.8 43 42.9 43.7 43.8 45.1 C44.2 47.9 42.7 52.5 39.8 55.4 C37.7 57.4 35.6 58.2 33.7 58 C29.8 57.6 26.5 54.4 25.5 50.8 C24.8 48.6 24.7 46.6 25.3 45.1 Z" fill="#051D36" opacity=".22" transform="translate(0 .65)"/>
          <path class="robot-chest" d="M25.3 45.1 C26.2 43.4 29.2 43 33.9 43 C38.8 43 42.9 43.7 43.8 45.1 C44.2 47.9 42.7 52.5 39.8 55.4 C37.7 57.4 35.6 58.2 33.7 58 C29.8 57.6 26.5 54.4 25.5 50.8 C24.8 48.6 24.7 46.6 25.3 45.1 Z" fill="url(#trim_${uid})"/>
          <path d="M26.6 45.3 Q32.7 43.4 41.7 45" fill="none" stroke="#FFFFFF" stroke-opacity=".27" stroke-width=".6" stroke-linecap="round"/>
          ${chestMarkSvg(id)}
        </g>
        <g class="avatar-head"><g class="avatar-expression-head"><g class="avatar-head-motion">
          <g class="skin-antenna">
            <path d="M5.6 20.2 L6.7 10.7 L8.6 9 L11.3 9 L11.8 20.6 Z M50.4 20.4 L50.9 9.2 L53.1 9.2 L55 10.8 L56.2 20.4 Z" fill="url(#trim_${uid})"/>
            <path d="M6.7 10.7 L8.6 9 L8.1 19.6 L5.6 20.2 Z M53.1 9.2 L55 10.8 L56.2 20.4 L54.2 19.8 Z" fill="${m.trim[2]}" opacity=".55"/>
            <path d="M9 9.6 L10.5 9.6 M51.7 9.7 L52.7 9.7" stroke="#FFFFFF" stroke-opacity=".42" stroke-width=".5" stroke-linecap="round"/>
          </g>
          <g class="robot-ear-pods">
            <path d="M13.7 20.1 C11.7 19.2 9.6 19 7.7 19.6 C5.1 20.4 3.4 22.8 3.4 26.2 C3.4 29.7 4.9 32.3 7.4 33 C9 33.5 11 33.5 14.5 33.1 Z" fill="url(#ear_${uid})"/>
            <path d="M51.4 19.9 C54.2 19.1 56.7 20.5 57.1 24.7 C57.5 28 56.7 31.9 54.6 33 C53.7 33.5 52.1 33.5 50.2 33 Z" fill="url(#ear_${uid})"/>
            <ellipse cx="4.9" cy="26.3" rx="1.55" ry="3.2" fill="#17213F" stroke="#E7F4FF" stroke-opacity=".6" stroke-width=".4"/>
            <ellipse cx="4.8" cy="26.1" rx=".9" ry="2.35" fill="#030C27"/>
            <path d="M7.3 20.9 Q5 22 4.5 24" fill="none" stroke="#FFFFFF" stroke-opacity=".5" stroke-width=".6" stroke-linecap="round"/>
          </g>
          <path class="robot-crest" d="M24.2 9.5 C24.3 6.5 24.8 4 26.8 3.4 C30.1 2.5 36.5 3 39.1 4.3 C40.9 5.2 41.4 7.3 41.1 10.2 L37.7 12.1 L27.2 11.9 Z" fill="url(#shell_${uid})"/>
          <path d="M25.7 4.7 Q28.4 3.4 33.4 3.7" fill="none" stroke="#FFFFFF" stroke-opacity=".3" stroke-width=".65" stroke-linecap="round"/>
          <path class="robot-helmet" d="M13.1 21.1 C13.2 14.5 18.9 9.3 26.8 8 C33 7 40.2 7.2 45 9.2 C50.2 11.4 52.8 16.6 53.2 22.2 L53.2 29.1 C53 35.9 50.7 38.2 45.4 39.1 C39.4 40.1 27 39.6 21.3 38.6 C15.5 37.7 13.1 34.8 12.8 29.1 Z" fill="url(#shell_${uid})"/>
          <path d="M15.2 18 C17.6 12.5 22.8 9.8 28.1 9.1" fill="none" stroke="#FFFFFF" stroke-opacity=".18" stroke-width=".65" stroke-linecap="round"/>
          <path d="M15.7 33.1 Q17.1 37.1 22.8 38.1 Q34 40 45.7 38.3" fill="none" stroke="${m.glass[2]}" stroke-opacity=".06" stroke-width=".7" stroke-linecap="round"/>
          ${headgearSvg(id, uid)}
          <path d="M17.2 24.8 C17.2 18.3 22.6 14.3 30.6 13.5 C38.4 12.7 46.2 13.6 49.4 17 C52.1 19.8 52.5 24.6 51 29.1 C49.7 33 46.5 35.4 42.2 35.4 C38.9 35.4 36.6 34.4 34.1 35 C30.3 35.8 26.7 35.5 23.5 34.4 C19.1 32.9 17.1 29.9 17.2 24.8 Z" fill="url(#bezel_${uid})"/>
          <path class="robot-visor" d="M17.9 24.8 C18 18.8 22.9 15 30.7 14.2 C38.5 13.5 45.8 14.3 48.8 17.5 C51.3 20.2 51.6 24.8 50.2 28.8 C49 32.4 46.1 34.7 42.1 34.7 C39.1 34.7 36.6 33.7 34 34.3 C30.6 35 26.8 34.7 23.8 33.7 C19.7 32.3 17.8 29.5 17.9 24.8 Z" fill="url(#glass_${uid})" stroke="${c}" stroke-opacity=".52" stroke-width=".45"/>
          <path class="skin-visor-shine" d="M34.1 16.7 C36.3 14.5 41.4 14.6 45.7 16.2 C48.7 17.4 49.3 20.1 48.5 23.2 C48.2 24.3 47.2 24.7 45.8 24.3 C42.8 23.6 40.5 22.6 38.9 20.9 C36.7 18.7 33 18.4 34.1 16.7 Z" fill="url(#shine_${uid})"/>
          <path d="M20.3 20.1 Q24.2 15.6 31.7 15.1" fill="none" stroke="#B9EFFF" stroke-opacity=".23" stroke-width=".65" stroke-linecap="round"/>
          ${o.face === false ? '' : face}
          ${faceAccessory}
        </g></g></g>
      </g></g></g></g>
    </svg>`.replace(/[ \t]+$/gm, '');
  }

  function skinSvg(skinId, color, size, opts) {
    return faceRigSvg(skinId, color, size, opts);
  }

  /** The gallery and all live avatars intentionally use the exact same model. */
  function avatarSvg(skinId, color, size, opts) {
    return faceRigSvg(skinId, color, size, { ...(opts || {}), face: true });
  }

  // Canvas consumers use the very same face-free SVG as a base, then draw
  // the live face on its glass. Cached images avoid decoding on every frame.
  const _baseImages = new Map();
  function baseImage(skinId, color) {
    const id = SKIN_BY_ID[skinId] ? skinId : 'classic';
    const c = avatarColor(color, skinColor(id));
    const key = `${id}|${c}`;
    if (_baseImages.has(key)) return _baseImages.get(key);
    let img = null;
    try {
      img = new Image();
      img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(skinSvg(id, c, 136, { face: false, motion: 'off', uid: `canvas_${id}` }))}`;
    } catch (_) { img = null; }
    _baseImages.set(key, img);
    return img;
  }

  function drawAvatar(ctx, opts) {
    const o = opts || {};
    const w = Number(o.width || 76), h = Number(o.height || 76);
    const skin = SKIN_BY_ID[o.skin] ? o.skin : 'classic';
    const expr = Object.prototype.hasOwnProperty.call(FACE_PARAMS, o.expr) ? o.expr : 'neutral';
    const p = faceParams(expr);
    const col = avatarColor(o.color, skinColor(skin));
    const gaze = o.gaze || {};
    const gx = Math.max(-1, Math.min(1, Number(gaze.x) || 0)) * 1.1;
    const gy = Math.max(-1, Math.min(1, Number(gaze.y) || 0)) * .7;
    const scale = Math.min(w / 64, h / 68);
    const ox = (w - 64 * scale) / 2, oy = (h - 68 * scale) / 2;
    ctx.clearRect(0, 0, w, h);
    ctx.save();
    ctx.setTransform(scale, 0, 0, scale, ox, oy);
    const img = baseImage(skin, col);
    if (img && img.complete && img.naturalWidth) {
      // The SVG has a square viewport around a 64:68 viewBox. Undo its
      // horizontal letterboxing so the canvas face lines up with the visor.
      ctx.drawImage(img, -2, 0, 68, 68);
    } else {
      // A recognisable whole robot, even during the first SVG image decode.
      const m = ROBOT_MATERIALS[skin];
      ctx.fillStyle = m.shell[1];
      ctx.beginPath(); ctx.ellipse(12, 48, 5, 11, .45, 0, Math.PI * 2); ctx.fill();
      ctx.beginPath(); ctx.ellipse(52, 40, 5, 10, .9, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = m.body[1]; ctx.beginPath(); ctx.ellipse(33, 49, 15, 15, 0, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = m.glass[2]; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(19, 51); ctx.quadraticCurveTo(33, 48, 47, 51); ctx.stroke();
      ctx.fillStyle = m.trim[1]; ctx.beginPath(); ctx.ellipse(34, 50, 9, 7, 0, 0, Math.PI * 2); ctx.fill();
      ctx.fillRect(6, 10, 5, 15); ctx.fillRect(51, 10, 5, 15);
      ctx.fillStyle = m.shell[1];
      ctx.beginPath(); ctx.ellipse(9, 26, 6, 7, 0, 0, Math.PI * 2); ctx.fill();
      ctx.beginPath(); ctx.ellipse(54, 26, 4, 7, 0, 0, Math.PI * 2); ctx.fill();
      ctx.fillRect(25, 4, 16, 7);
      ctx.beginPath(); ctx.ellipse(33, 24, 21, 16, 0, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = m.glass[1]; ctx.beginPath(); ctx.ellipse(34, 25, 17, 10, 0, 0, Math.PI * 2); ctx.fill();
    }
    ctx.save();
    ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    ctx.strokeStyle = '#DDFFFF'; ctx.fillStyle = '#DDFFFF';
    ctx.shadowColor = col; ctx.shadowBlur = 3; ctx.lineWidth = 2.1;
    const eye = (x, height) => {
      ctx.beginPath(); ctx.moveTo(x - 3 + gx, 26.1 + gy);
      ctx.quadraticCurveTo(x + gx, 26.1 - 3.9 * height + gy, x + 3 + gx, 26.1 + gy); ctx.stroke();
    };
    const heart = x => {
      ctx.beginPath(); ctx.moveTo(x + gx, 27.6 + gy);
      ctx.bezierCurveTo(x - 5 + gx, 24.3 + gy, x - 2.9 + gx, 21.4 + gy, x + gx, 23.5 + gy);
      ctx.bezierCurveTo(x + 2.9 + gx, 21.4 + gy, x + 5 + gx, 24.3 + gy, x + gx, 27.6 + gy);
      ctx.fill();
    };
    const showLeft = skin !== 'pirate';
    const time = Math.max(0, Number(o.t) || 0) / 1000;
    const blink = !o.reducedMotion && time > 0 && (time % 4.2) < .12 && ['neutral', 'happy', 'listening', 'speaking', 'focused'].includes(expr);
    if (expr === 'love') {
      ctx.fillStyle = '#FFD6F1'; if (showLeft) heart(26.1); heart(42.1);
    } else if (expr === 'excited') {
      ctx.fillStyle = '#FFF4AD';
      for (const x of (showLeft ? [26.1, 42.1] : [42.1])) {
        ctx.beginPath();
        for (let i = 0; i < 10; i++) {
          const angle = -Math.PI / 2 + i * Math.PI / 5, r = i % 2 ? 1.25 : 2.8;
          const px = x + gx + Math.cos(angle) * r, py = 25 + gy + Math.sin(angle) * r;
          if (i) ctx.lineTo(px, py); else ctx.moveTo(px, py);
        }
        ctx.closePath(); ctx.fill();
      }
    } else if (expr === 'dizzy') {
      ctx.lineWidth = 1;
      for (const x of (showLeft ? [26.1, 42.1] : [42.1])) { ctx.beginPath(); ctx.arc(x + gx, 25.5 + gy, 2.6, time * 2, time * 2 + Math.PI * 1.7); ctx.stroke(); }
    } else if (expr === 'cool') {
      ctx.fillStyle = '#08152C'; if (showLeft) ctx.fillRect(22, 23, 8.5, 4.2); ctx.fillRect(38, 23, 8.5, 4.2);
      ctx.strokeStyle = col; ctx.lineWidth = .7; if (showLeft) ctx.strokeRect(22, 23, 8.5, 4.2); ctx.strokeRect(38, 23, 8.5, 4.2);
    } else {
      if (showLeft) eye(26.1, blink ? .08 : p.leftEye);
      eye(42.1, blink ? .08 : p.rightEye);
    }
    ctx.strokeStyle = '#CFFFFF'; ctx.lineWidth = .9; ctx.shadowBlur = 1.5;
    ctx.beginPath();
    if (p.mouthOpen > .25) {
      ctx.ellipse(34.2, 31, 1.7, .7 + p.mouthOpen * .42, 0, 0, Math.PI * 2);
    } else {
      ctx.moveTo(31.4, 31); ctx.quadraticCurveTo(34.2, 31 + p.mouthCurve * .32, 37, 31);
    }
    ctx.stroke();
    ctx.restore(); ctx.restore();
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

  // Link only standalone HTTP(S) source lines; all text and attributes stay escaped.
  function chatSourceLinks(text, escape) {
    return String(text || '').split('\n').map(line => {
      if (!/^https?:\/\/[^\s<>"']+$/i.test(line)) return escape(line);
      try {
        const url = new URL(line);
        if (url.username || url.password) return escape(line);
        return `<a href="${escape(url.href)}" target="_blank" rel="noopener noreferrer">${escape(line)}</a>`;
      } catch { return escape(line); }
    }).join('\n');
  }

  const SHARED = {
    SKINS, SKIN_COLORS, SKIN_BY_ID, EXPRESSIONS, EMPTY_FILLS, FACE_PARAMS,
    skinColor, normalizeHex, hexToRgb, skinSvg, faceParams, faceMouthPath, faceRigSvg, avatarSvg, drawAvatar, normalizeSpotify, spotifyLabel, chatSourceLinks
  };
  root.JarvisShared = SHARED;
  if (typeof module !== 'undefined' && module.exports) module.exports = SHARED;
})(typeof window !== 'undefined' ? window : globalThis);
