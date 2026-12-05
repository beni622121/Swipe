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
