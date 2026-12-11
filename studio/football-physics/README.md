# Football ball physics (UE 5.9 football mode)

One ball model, three copies that give the same numbers:

| File | What it is |
|---|---|
| `ballphys.py` | Reference model (SI units). `test_ballphys.py`: 24 tests, including FIFA surface windows. |
| `ball_preview.html` | Interactive lab: side and top views, trail, predicted path, player capsules, contact log, presets. Published as an artifact. |
| `FootballBallPhysics/` | UE plugin. `FootballBallSim` = core (port of the Python), `UFootballBallComponent` = goes on BP_FootBall. |
| `cpp_test/` | Builds the C++ core with g++ (no engine) and checks it against Python. Current result: match to 5e-10. |

Run the checks: `python -m pytest test_ballphys.py -q` and `python cpp_test/compare_cpp_python.py`.

## The algorithm

State: position p, velocity v, spin ω (rad/s). Z up. Ball: 0.43 kg, r = 11 cm, hollow shell I = 2/3 m r².

1. **Flight.** a = g + drag + Magnus.
   - Drag: ½ρAC_d v² against v. C_d blends 0.45 → 0.25 between 10 and 14 m/s (drag crisis). This is why hard shots dip and "knuckle".
   - Magnus: ½ρA C_L v² along (ω × v)/|ω × v|, C_L = k·S, S = rω/v, capped at 0.35.
   - Spin decays with τ = 7 s.
2. **Contact (one solver for everything).** Normal impulse Jn = −(1+e) v_n / (1/m + 1/M_other), on the velocity of the contact point (v + ω × r) relative to the surface's own velocity. Then Coulomb friction on the slip, capped at μJn, with the shell's tangential mass 1/m + r²/I. That single step gives:
   - backspin that checks the ball on the bounce, topspin that kicks it on;
   - spin picked up from a glancing hit;
   - a moving foot or leg that adds its own speed (bone velocity from frame to frame);
   - a kick with the foot (M = 1.5 kg) whose off-centre strike makes curl by itself.
3. **Ground.** Bounce while impact speed > 0.6 m/s with e = 0.70 (slow) → 0.50 (20 m/s) and bounce friction 0.85 (grass bites). Below that: rolling contact. Skids (μ 0.55) until slip is gone, then pure roll (ω locked to v), resistance (0.08·g + 0.10·v), spin about the normal fades in 0.6 s, sleeps under 3 cm/s.
4. **Players.** Each pawn's skeletal mesh becomes capsules between bone pairs (pelvis–spine_05, head, thigh–calf, calf–foot, foot–ball, upperarm–lowerarm, lowerarm–hand). Materials per part: foot e 0.60, leg 0.45, body 0.30 (the chest cushions), head 0.55, arm 0.35. Arm touches are reported as `Arm`, so handball can be called.
5. **World.** A sphere sweep against WorldStatic/WorldDynamic handles posts (tag `Post`, e 0.75), net (tag `Net`, e 0.05) and boards (e 0.6). The pitch floor is left to the ground model.
6. **No tunnelling.** Substeps so the ball (plus the fastest bone) moves at most 4 cm per substep. A 40 m/s ball cannot pass a 5 cm shin even at 30 fps.

Checked against real numbers (tests): 108 km/h at 25° carries 44 m (not 70 m as without air); a foot at 20 m/s gives about 25 m/s ball speed (ratio 1.24). Grass is tuned to the FIFA Quality Programme windows: 2 m drop rebounds 0.76 m (window 0.60–0.85 Pro), 50 km/h at 15° keeps 62 % of its speed (45–70 %), ramp roll 8.6 m (4–10 m).

## Watching the ball (debug)

In PIE, open the console:

- `fb.BallDebug 1`: trail coloured by speed (green slow → red 120 km/h), predicted path in yellow with the landing ring, and contact points with an arrow sized by impulse (white ground, red player, orange arm, cyan post/net).
- `fb.BallDebug 2`: also every player capsule the ball can hit, plus speed/spin/height above the ball and on screen with the last toucher.
- `fb.BallDebug 1` also draws a green velocity arrow and a magenta spin-axis arrow; level 2 adds labels at player contacts ("Leg 39>20").
- After every kick over 20 km/h a shot report appears on screen and in the log: speed, rpm, peak height, distance, time, curve, and what ended it.
- `fb.BallLog 1`: every contact in the output log (part, toucher, speed in/out, impulse). `fb.BallLog 2`: also the ball state every tick.
- A warning `Ball stalled` is logged if the ball should move but doesn't for 0.2 s.
- `slomo 0.25`: slow motion (engine command).

`OnBallTouched(Toucher, Part, Location, Impulse, SpeedOutKmh)` fires for every touch. Use it on the server for possession, last touch, handball, and sounds.

## Install on the PC

1. Copy `FootballBallPhysics/` to `D:\AI-Game-Studio-UE\WaterBalloonUE2_Football\Plugins\FootballBallPhysics\`.
2. Open the project. If it asks to rebuild the module, say yes (Visual Studio 2022 with the C++ game workload must be installed). If the project has no C++ yet, add an empty C++ class once from Tools → New C++ Class.
3. Open `BP_FootBall` and add the **Football Ball** component. It turns off Chaos simulation on the ball and moves the ball itself. It also stops the actor's own movement replication.
4. Tag the goal post meshes `Post` and the net meshes `Net`.
5. AC_Footballer changes (football-mode thread):
   - shoot: `KickToward(Forward, 94 km/h, 10°, curl, topspin, Self)` instead of setting physics velocity (2600 cm/s with lift 0.18 ≈ 94 km/h at 10°);
   - pass: `KickToward(Forward, 47 km/h, 2°, 0, 5, Self)`;
   - receive: `ScaleVelocity(0.15, Self)` instead of damping the physics velocity;
   - reads of ball speed: `GetVelocityCmS`;
   - goal reset can stay `SetActorLocation`: the component notices the jump and treats it as a teleport.
6. Optional: `PredictPath` and `PredictLanding` for goalkeeper dives and AI interception.

## Conventions

- Spin in rad/s (10 rad/s ≈ 95 rpm). Spin about world Z > 0 curls the ball to the right of its travel. Spin about the right axis > 0 is topspin (dips), < 0 is backspin (floats, checks on the bounce).
- All tuning values are on the component (mass, radius, Magnus scale, ground restitution, friction, rolling resistance). Turf: rolling 0.05, restitution 0.70.

## Not verified yet

- The plugin has not been compiled in UE 5.9 yet (the PC was off). The core was compiled with g++ and matches Python. The UE-specific parts (component, bones, sweeps, replication) need a first build in the editor.
- Bone names assume the Manny / UEFN mannequin. The Raider mesh uses Mixamo names; if it is the visible mesh, change the bone pairs in the component.
- Network: the client runs the same simulation and blends to the server state over 0.1 s. Not yet tested with a listen server and a client.
