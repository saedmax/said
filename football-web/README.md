# Football Web (كرة القدم)

Browser version of the UE football mode. Three.js, no server needed.

- Ball physics: JS port of `football-physics/ballphys.py` (drag crisis, Magnus, spin, FIFA-tuned grass bounce/roll, posts, net, boards).
- AI: JS port of `football-roadmap/ai/ai_brain.py` (roles, chaser selection, press/mark/support, keeper, shoot/pass/dribble utility).
- Players: Mixamo X Bot with idle/walk/run mocap (from the three.js examples), stored as base64 GLB in `assets/player.json`; team kits are painted by a shader. Kicks, slides, dives and celebrations are layered on the mocap.
- Night stadium with instanced 3D crowd, bloom floodlights, LED boards, rippling nets; goal replays. Add `?q=low` for phones / weak GPUs.
- Stadium textures from `football-stadium/Textures`.

## Play

```sh
npm install
npm run build              # bundles src/ into dist/game.js
python3 -m http.server 8000
```

Open http://localhost:8000.

Controls: WASD/arrows move, Shift sprint, Space/J shoot (hold = power), K pass, L lob, I slide, Q switch, C camera, Esc pause. Gamepad and touch supported.

## Test

```sh
npm test    # ball, AI, match sim (node) + browser smoke test (Playwright)
```
