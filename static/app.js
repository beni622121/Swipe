/* Swipe: 3D scene, carousel, card tilt, scroll reveal, copy link. Works without JS too. */
(() => {
  const RM = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const body = document.body;
  const isHome = body.classList.contains('home');
  document.documentElement.classList.add('js');

  // reveal on scroll
  const io = 'IntersectionObserver' in window ? new IntersectionObserver(es => es.forEach(e => {
    if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); }
  }), { threshold: .12 }) : null;
  document.querySelectorAll('.rv').forEach(el => io ? io.observe(el) : el.classList.add('in'));

  // carousel
  const rail = document.getElementById('rail');
  const step = dir => rail && rail.scrollBy({ left: dir * rail.clientWidth * .8, behavior: RM ? 'auto' : 'smooth' });
  document.querySelectorAll('[data-rail]').forEach(b => b.addEventListener('click', () => step(+b.dataset.rail)));
  if (rail) rail.addEventListener('keydown', e => {
    if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { e.preventDefault(); step(e.key === 'ArrowRight' ? 1 : -1); }
  });

  // copy link
  document.querySelectorAll('[data-copy]').forEach(b => b.addEventListener('click', async () => {
    const t = b.textContent;
    try { await navigator.clipboard.writeText(b.dataset.copy); b.textContent = 'Хуулагдлаа'; }
    catch (e) { b.textContent = b.dataset.copy; }
    setTimeout(() => { b.textContent = t; }, 2000);
  }));

  // card tilt
  if (!RM && matchMedia('(hover:hover)').matches) {
    document.addEventListener('pointermove', e => {
      const c = e.target.closest && e.target.closest('.card'); if (!c) return;
      const r = c.getBoundingClientRect();
      c.style.setProperty('--ry', ((e.clientX - r.left) / r.width - .5) * 10 + 'deg');
      c.style.setProperty('--rx', -((e.clientY - r.top) / r.height - .5) * 10 + 'deg');
    });
    document.addEventListener('pointerout', e => {
      const c = e.target.closest && e.target.closest('.card');
      if (c && !c.contains(e.relatedTarget)) { c.style.removeProperty('--rx'); c.style.removeProperty('--ry'); }
    });
  }

  // 3D scene
  function scene() {
    if (!window.THREE) return;
    const T = THREE, cv = document.getElementById('gl'); if (!cv) return;
    let R;
    try { R = new T.WebGLRenderer({ canvas: cv, antialias: true, alpha: true }); } catch (e) { return; }
    R.setPixelRatio(Math.min(devicePixelRatio, 2)); R.outputEncoding = T.sRGBEncoding;
    const S = new T.Scene(), C = new T.PerspectiveCamera(38, 1, .1, 100); C.position.set(0, 0, 16);
    S.add(new T.HemisphereLight(0xc8d6ff, 0x070b1a, .9));
    const L1 = new T.DirectionalLight(0xffffff, 1.6); L1.position.set(6, 9, 8); S.add(L1);
    const L2 = new T.PointLight(0xff3b30, 2.4, 40); L2.position.set(-8, -4, 6); S.add(L2);
    const L3 = new T.PointLight(0x2f6bff, 2.6, 40); L3.position.set(8, -2, 6); S.add(L3);
    const M = (c, m, r) => new T.MeshPhysicalMaterial({ color: c, metalness: m, roughness: r, clearcoat: 1, clearcoatRoughness: .08 });
    const mats = [M(0xf3f5fb, .1, .2), M(0xff3b30, .05, .28), M(0x2f6bff, .1, .25), M(0x141c3f, .7, .22)];
    const sh = new T.Shape(), w = 2, h = 2.7, r = .28;
    sh.moveTo(-w/2+r, -h/2); sh.lineTo(w/2-r, -h/2); sh.quadraticCurveTo(w/2, -h/2, w/2, -h/2+r); sh.lineTo(w/2, h/2-r);
    sh.quadraticCurveTo(w/2, h/2, w/2-r, h/2); sh.lineTo(-w/2+r, h/2); sh.quadraticCurveTo(-w/2, h/2, -w/2, h/2-r);
    sh.lineTo(-w/2, -h/2+r); sh.quadraticCurveTo(-w/2, -h/2, -w/2+r, -h/2);
    const gC = new T.ExtrudeGeometry(sh, { depth: .1, bevelEnabled: true, bevelThickness: .06, bevelSize: .06, bevelSegments: 4, curveSegments: 10 }); gC.center();
    const gS = new T.SphereGeometry(.7, 48, 32), gT = new T.TorusGeometry(.75, .26, 32, 80), gI = new T.IcosahedronGeometry(.6, 0);
    const G = new T.Group(); S.add(G); const items = [];
    let seed = 11; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    const add = (geo, mat, n) => { for (let i = 0; i < n; i++) {
      const m = new T.Mesh(geo, mat[i % mat.length]); const a = rnd() * Math.PI * 2, rad = 3 + rnd() * 6.5;
      const b = new T.Vector3(Math.cos(a) * rad * 1.25, (rnd() - .5) * 9, (rnd() - .5) * 7 - 1);
      m.position.copy(b); m.rotation.set(rnd() * 6, rnd() * 6, rnd() * 6); m.scale.setScalar(.7 + rnd() * .6); G.add(m);
      items.push({ m, b, s: new T.Vector3((rnd() - .5) * .01, (rnd() - .5) * .012, (rnd() - .5) * .008), p: rnd() * 6 });
    } };
    add(gC, [mats[0], mats[3], mats[0], mats[2]], 9); add(gS, [mats[1], mats[2], mats[0]], 6); add(gT, [mats[0], mats[1]], 3); add(gI, [mats[3], mats[2]], 4);
    let mx = 0, my = 0, tx = 0, ty = 0, sc = 0, t = 0, visible = true;
    addEventListener('pointermove', e => { tx = e.clientX / innerWidth * 2 - 1; ty = e.clientY / innerHeight * 2 - 1; }, { passive: true });
    const size = () => { R.setSize(innerWidth, innerHeight, false); C.aspect = innerWidth / innerHeight; C.position.z = innerWidth < 600 ? 22 : 16; C.updateProjectionMatrix(); };
    addEventListener('resize', size); size();
    document.addEventListener('visibilitychange', () => { visible = !document.hidden; });
    const frame = () => {
      const s = Math.min(scrollY / innerHeight, 2.5); sc += (s - sc) * .08; mx += (tx - mx) * .05; my += (ty - my) * .05; t += .016;
      G.rotation.y = mx * .35 + sc * .9; G.rotation.x = my * .22 + sc * .25;
      for (const it of items) {
        it.m.rotation.x += it.s.x; it.m.rotation.y += it.s.y; it.m.rotation.z += it.s.z;
        it.m.position.set(it.b.x * (1 + sc * .45), it.b.y * (1 + sc * .3) + Math.sin(t + it.p) * .25, it.b.z + sc * 2);
      }
      L2.position.x = -8 + mx * 4; L3.position.y = -2 - my * 4;
      R.render(S, C);
    };
    if (RM) { frame(); addEventListener('scroll', () => requestAnimationFrame(frame), { passive: true }); return; }
    let n = 0; const loop = () => { requestAnimationFrame(loop); if (!visible) return; n++; if (!isHome && n % 3) return; frame(); }; loop();
  }
  try { scene(); } catch (e) {}
  setTimeout(() => body.classList.add('seen'), 1800);
})();

/* ---------- Weather: 21 aimags + Ulaanbaatar (Open-Meteo, no key) ---------- */
(() => {
  const box = document.getElementById('wx'); if (!box) return;
  const RM = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const P = [
    ['Улаанбаатар','Нийслэл',47.92,106.92],['Архангай','Цэцэрлэг',47.47,101.45],['Баян-Өлгий','Өлгий',48.97,89.97],
    ['Баянхонгор','Баянхонгор',46.19,100.72],['Булган','Булган',48.81,103.53],['Говь-Алтай','Алтай',46.37,96.26],
    ['Говьсүмбэр','Чойр',46.36,108.36],['Дархан-Уул','Дархан',49.47,105.97],['Дорноговь','Сайншанд',44.89,110.14],
    ['Дорнод','Чойбалсан',48.07,114.53],['Дундговь','Мандалговь',45.76,106.27],['Завхан','Улиастай',47.74,96.84],
    ['Орхон','Эрдэнэт',49.03,104.08],['Өвөрхангай','Арвайхээр',46.27,102.78],['Өмнөговь','Даланзадгад',43.57,104.42],
    ['Сүхбаатар','Баруун-Урт',46.68,113.28],['Сэлэнгэ','Сүхбаатар',50.23,106.21],['Төв','Зуунмод',47.71,106.95],
    ['Увс','Улаангом',49.98,92.07],['Ховд','Ховд',48.01,91.64],['Хөвсгөл','Мөрөн',49.64,100.16],['Хэнтий','Чингис',47.32,110.65]
  ];
  const kind = c => c === 0 ? 'clear' : c <= 2 ? 'partly' : c === 3 ? 'cloud' : c <= 48 ? 'fog' : c <= 57 ? 'drizzle'
    : c <= 67 ? 'rain' : c <= 77 ? 'snow' : c <= 82 ? 'rain' : c <= 86 ? 'snow' : 'storm';
  const TXT = {clear:'Цэлмэг',partly:'Багавтар үүлтэй',cloud:'Үүлэрхэг',fog:'Манантай',drizzle:'Шиврээ бороо',rain:'Бороотой',snow:'Цастай',storm:'Аянга цахилгаантай'};
  const DAYS = ['Ням','Даваа','Мягмар','Лхагва','Пүрэв','Баасан','Бямба'];
  const sun = '<g class="ic-sun"><g class="rays" stroke="#ffd23f" stroke-width="5" stroke-linecap="round">' +
    [0,45,90,135,180,225,270,315].map(a => `<line x1="50" y1="12" x2="50" y2="22" transform="rotate(${a} 50 50)"/>`).join('') +
    '</g><circle class="core" cx="50" cy="50" r="18" fill="url(#sg)"/></g>';
  const moon = '<path class="ic-moon" d="M62 22a26 26 0 1 0 16 40A22 22 0 0 1 62 22z" fill="#e8ecff"/>';
  const cloud = (x=0,y=0,c='#f3f6ff') => `<g class="ic-cloud" transform="translate(${x} ${y})"><path d="M30 72h44a16 16 0 0 0 0-32 22 22 0 0 0-42-4 18 18 0 0 0-2 36z" fill="${c}"/></g>`;
  const drops = n => Array.from({length:n},(_, i) => `<line class="ic-drop" style="animation-delay:${i*0.25}s" x1="${36+i*10}" y1="78" x2="${33+i*10}" y2="88" stroke="#7cc4ff" stroke-width="4" stroke-linecap="round"/>`).join('');
  const flakes = n => Array.from({length:n},(_, i) => `<text class="ic-flake" style="animation-delay:${i*0.5}s" x="${32+i*12}" y="88" font-size="14" fill="#fff">✻</text>`).join('');
  function icon(c, day) {
    const k = kind(c), defs = '<defs><radialGradient id="sg"><stop offset="0" stop-color="#fff6c2"/><stop offset="1" stop-color="#ffb020"/></radialGradient></defs>';
    let g = '';
    if (k === 'clear') g = day ? sun : moon;
    else if (k === 'partly') g = (day ? '<g transform="translate(-14 -12)">' + sun + '</g>' : '<g transform="translate(-14 -14)">' + moon + '</g>') + cloud(6, 6);
    else if (k === 'cloud') g = cloud(-10, -8, '#c9d3e6') + cloud(6, 4);
    else if (k === 'fog') g = cloud(0, -6, '#c9d3e6') + '<g stroke="#e8ecff" stroke-width="4" stroke-linecap="round" opacity=".8"><line x1="24" y1="80" x2="76" y2="80"/><line x1="30" y1="90" x2="70" y2="90"/></g>';
    else if (k === 'drizzle') g = cloud(0, -8, '#c9d3e6') + drops(3);
    else if (k === 'rain') g = cloud(0, -8, '#9fb0cc') + drops(5);
    else if (k === 'snow') g = cloud(0, -8, '#e8f1ff') + flakes(4);
    else g = cloud(0, -8, '#7f8aa6') + '<path class="ic-bolt" d="M52 64l-10 16h9l-5 14 14-19h-9l6-11z" fill="#ffd23f"/>';
    return `<svg viewBox="0 0 100 100" aria-hidden="true">${defs}${g}</svg>`;
  }
  const tcol = t => { const s = [[-35,'#5b3cff'],[-20,'#2f6bff'],[-8,'#1fb6ff'],[2,'#21d0b2'],[12,'#7bd63a'],[22,'#ffb020'],[32,'#ff4d2e']];
    let a = s[0], b = s[s.length-1]; for (let i = 0; i < s.length-1; i++) if (t >= s[i][0] && t <= s[i+1][0]) { a = s[i]; b = s[i+1]; }
    if (t <= s[0][0]) return s[0][1]; if (t >= b[0]) return b[1];
    const f = (t - a[0]) / (b[0] - a[0]), h = x => parseInt(x, 16), p = (x, y) => Math.round(h(x) + (h(y) - h(x)) * f).toString(16).padStart(2, '0');
    return '#' + p(a[1].slice(1,3), b[1].slice(1,3)) + p(a[1].slice(3,5), b[1].slice(3,5)) + p(a[1].slice(5,7), b[1].slice(5,7)); };
  const SKY = {clear:['#1f6fd1','#5fb6ff'],partly:['#2a5d9e','#7aa6d8'],cloud:['#3b4a66','#6f7f9c'],fog:['#4d566b','#8a93a6'],
    drizzle:['#28405f','#56708f'],rain:['#1b2d48','#3c5676'],snow:['#5c7ba8','#c7d8f0'],storm:['#1a1530','#3d2f63']};
  const NIGHT = ['#070b1a','#1b2350'];
  const big = document.getElementById('wxbig'), rail = document.getElementById('wxrail'), sky = document.getElementById('wxsky');
  let data = null, sel = 0, anim = null;

  function particles(k, day) {
    if (anim) { cancelAnimationFrame(anim.raf); anim.cv.remove(); anim = null; }
    if (RM) return;
    const cv = document.createElement('canvas'); big.insertBefore(cv, big.firstChild);
    const ctx = cv.getContext('2d'); const dpr = Math.min(devicePixelRatio || 1, 2);
    const size = () => { cv.width = big.clientWidth * dpr; cv.height = big.clientHeight * dpr; };
    size(); addEventListener('resize', size);
    const W = () => cv.width, H = () => cv.height;
    const mode = k === 'snow' ? 'snow' : (k === 'rain' || k === 'drizzle' || k === 'storm') ? 'rain' : (!day && (k === 'clear' || k === 'partly')) ? 'stars' : (day && k === 'clear') ? 'sun' : 'none';
    const n = mode === 'snow' ? 140 : mode === 'rain' ? (k === 'drizzle' ? 90 : 220) : mode === 'stars' ? 120 : 0;
    const ps = Array.from({length: n}, () => ({x: Math.random(), y: Math.random(), r: Math.random(), v: .3 + Math.random() * .7, p: Math.random() * 6}));
    let t = 0, flash = 0;
    const loop = () => {
      anim.raf = requestAnimationFrame(loop); t += .016; const w = W(), h = H(); ctx.clearRect(0, 0, w, h);
      if (mode === 'sun') {
        const g = ctx.createRadialGradient(w * .82, h * .18, 0, w * .82, h * .18, w * .55);
        g.addColorStop(0, `rgba(255,236,160,${.55 + Math.sin(t) * .08})`); g.addColorStop(1, 'rgba(255,236,160,0)'); ctx.fillStyle = g; ctx.fillRect(0, 0, w, h);
      }
      for (const q of ps) {
        if (mode === 'snow') { q.y += q.v * .0016 * (1 + q.r); q.x += Math.sin(t + q.p) * .0006; if (q.y > 1.02) { q.y = -.02; q.x = Math.random(); }
          ctx.fillStyle = `rgba(255,255,255,${.5 + q.r * .5})`; ctx.beginPath(); ctx.arc(q.x * w, q.y * h, (1 + q.r * 2.6) * dpr, 0, 7); ctx.fill(); }
        else if (mode === 'rain') { q.y += q.v * .02; q.x -= .002; if (q.y > 1.05) { q.y = -.05; q.x = Math.random() * 1.1; }
          ctx.strokeStyle = `rgba(170,210,255,${.25 + q.r * .45})`; ctx.lineWidth = dpr * (1 + q.r); ctx.beginPath(); ctx.moveTo(q.x * w, q.y * h); ctx.lineTo(q.x * w - 4 * dpr, q.y * h + 16 * dpr); ctx.stroke(); }
        else if (mode === 'stars') { ctx.fillStyle = `rgba(255,255,255,${.25 + .6 * Math.abs(Math.sin(t * q.v + q.p))})`; ctx.fillRect(q.x * w, q.y * h * .7, dpr * (1 + q.r), dpr * (1 + q.r)); }
      }
      if (k === 'storm') { if (Math.random() < .006) flash = 1; if (flash > 0) { ctx.fillStyle = `rgba(230,220,255,${flash * .35})`; ctx.fillRect(0, 0, w, h); flash -= .05; } }
    };
    anim = {cv, raf: 0}; loop();
  }

  function show(i) {
    sel = i; const c = data[i].current, d = data[i].daily, k = kind(c.weather_code), day = !!c.is_day, p = P[i];
    const [a, b] = day ? SKY[k] : (k === 'clear' || k === 'partly') ? NIGHT : SKY[k].map(x => x);
    big.style.background = `linear-gradient(160deg, ${a}, ${b})`;
    const days = [0, 1, 2].map(j => { const dt = new Date(d.time[j] + 'T12:00:00'); return `<div class="wxday"><b>${j === 0 ? 'Өнөөдөр' : DAYS[dt.getDay()]}</b>${icon(d.weather_code[j], true)}<span>${Math.round(d.temperature_2m_max[j])}° <i>${Math.round(d.temperature_2m_min[j])}°</i></span></div>`; }).join('');
    big.querySelector('.wxin').innerHTML = `<div><div class="wxplace">${p[0]} <small>${p[1]}</small></div><div class="wxtemp">${Math.round(c.temperature_2m)}°</div>
      <div class="wxcond">${TXT[k]}${day ? '' : ' · шөнө'}</div><div class="wxmeta"><span>Мэдрэгдэх ${Math.round(c.apparent_temperature)}°</span><span>Салхи ${Math.round(c.wind_speed_10m / 3.6)} м/с</span>
      <span>Өнөөдөр ${Math.round(d.temperature_2m_min[0])}° … ${Math.round(d.temperature_2m_max[0])}°</span></div></div><div class="wxdays">${days}</div>`;
    let ic = big.querySelector('.wxicon'); if (!ic) { ic = document.createElement('div'); ic.className = 'wxicon'; big.appendChild(ic); }
    ic.innerHTML = icon(c.weather_code, day);
    rail.querySelectorAll('.wxc').forEach((el, j) => el.classList.toggle('on', j === i));
    particles(k, day);
  }

  function render() {
    rail.innerHTML = data.map((r, i) => { const c = r.current, t = Math.round(c.temperature_2m), col = tcol(c.temperature_2m);
      return `<button class="wxc" style="--c:${col};--g:linear-gradient(160deg,${col}cc,#0c1330 85%)" data-i="${i}" aria-label="${P[i][0]} ${t} градус"><b>${P[i][0]}</b><small>${P[i][1]}</small>${icon(c.weather_code, !!c.is_day)}<strong>${t}°</strong></button>`; }).join('');
    rail.querySelectorAll('.wxc').forEach(el => el.addEventListener('click', () => show(+el.dataset.i)));
    show(sel);
    const now = new Date(); document.getElementById('wxt').textContent = `21 аймаг, нийслэл · ${String(now.getHours()).padStart(2,'0')}:${String(now.getMinutes()).padStart(2,'0')} цагийн байдлаар`;
  }

  async function load() {
    try { const c = JSON.parse(localStorage.getItem('swipe-wx') || 'null'); if (c && Date.now() - c.t < 15 * 60e3) { data = c.d; render(); return; } } catch (e) {}
    const q = new URLSearchParams({latitude: P.map(p => p[2]).join(','), longitude: P.map(p => p[3]).join(','),
      current: 'temperature_2m,apparent_temperature,weather_code,wind_speed_10m,is_day', daily: 'weather_code,temperature_2m_max,temperature_2m_min',
      timezone: 'Asia/Ulaanbaatar', forecast_days: '3'});
    try {
      const r = await fetch('https://api.open-meteo.com/v1/forecast?' + q); if (!r.ok) throw new Error(r.status);
      let j = await r.json(); data = Array.isArray(j) ? j : [j];
      try { localStorage.setItem('swipe-wx', JSON.stringify({t: Date.now(), d: data})); } catch (e) {}
      render();
    } catch (e) { big.querySelector('.wxin').innerHTML = '<p class="wxload">Цаг агаарын мэдээлэл түр ачаалагдсангүй. Хэсэг хугацааны дараа дахин оролдоно уу.</p>'; }
  }
  load(); setInterval(() => { try { localStorage.removeItem('swipe-wx'); } catch (e) {} load(); }, 20 * 60e3);
})();
