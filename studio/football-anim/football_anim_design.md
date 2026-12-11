# Football receive and dribble animations: design and run plan

**ملخص:** حركتان جديدتان تُصنعان داخل Unreal بسكربت Python، بدون Blender.
الاستلام بباطن القدم اليمنى مع امتصاص الكرة ولمسة أولى للمساحة، والمراوغة كدورة جري فيها لمسة قريبة بوجه القدم.
السكربت جاهز ومختبر رياضياً خارج Unreal، وينتظر التشغيل على جهازك.

Files in this folder:

| File | Purpose |
|---|---|
| `author_football_anims.py` | Unreal Editor Python engine. Builds every clip in `football_poses.CLIPS` |
| `football_poses.py` | Key poses for all clips (data only). Must sit next to the engine |
| `test_pose_math.py` | Offline tests (15 pass, `python3 test_pose_math.py`) |
| `moves_preview.html`, `moves_preview_gen.py` | Web preview of every clip, built from the same pose data |
| `football_anim_design.md` | This doc |

## v7: shot timing from kicking research

Sources: [Lees et al., The biomechanics of kicking in soccer: a review (PMC3786235)](https://pmc.ncbi.nlm.nih.gov/articles/PMC3786235), [Kick (association football), Wikipedia](https://en.wikipedia.org/wiki/Kick_(association_football)).

| Measure | Research | A_FB_Shoot_R v7 |
|---|---|---|
| Hip extension at end of backswing | up to 29 deg | 29 deg at f6 |
| Hip flexion at impact | about 20 deg | 22 deg at f10 |
| Knee extension speed | 1000 to 1870 deg/s | 95 to 18 deg in 4 frames (~580 deg/s average; the peak in the last frames is higher) |
| Backswing top to impact | about 0.1 s | 0.13 s (f6 to f10) |
| Ankle at impact | locked, about 12 deg plantarflexed and adducted | toe down, ankle pinned at 9 cm |
| Support foot | 5 to 10 cm behind, 5 to 28 cm beside the ball | planted from f3, beside the ball line |
| Approach | 2 to 3 steps, about 45 deg diagonal | hips open 10 to 18 deg to the right before the strike |

Running shot sliding: the clip is in place, so if the character keeps moving at run speed while it plays, the planted foot slides. Either stop or slow the capsule (about 150 cm/s) from 0.1 s to 0.5 s of the clip, or play the shot on the upper body plus legs only while locomotion keeps running, with foot IK on.

## v6 changes

- Toe clamp: every frame, a foot that would push its toe through the floor is tilted toe-up just enough (fixes the 2 to 6 cm dips in the step-over, outside tap, close control, receive mirror and GK get-up).
- Ankle pin: a key can set `_ankle={"r": cm}`; the knee (and thigh if needed) is solved so the free foot's ankle hits that height. The shoot contact is pinned at 9 cm and the pass at 10 cm, so the left-foot (mirror) shot no longer sits 9 cm higher.
- New clips: A_FB_Pass_R (+ mirror = left-foot pass, contact 0.233 s), A_FB_Header (standing jump header, contact 0.567 s), A_FB_ChestControl (contact 0.300 s). Left-foot shot = A_FB_Shoot_R_Mirror. Total 29 clips.

## Clip library (v4)

v4 adds cues from the dribbling guide the user shared ([wikiHow: develop good soccer dribbling skills](https://kiwix.lema.org/wikihow_en_maxi_2023-03/Develop-Good-Soccer-Dribbling-Skills)): speed-dribble touch with the front-outside of the boot (toe down, turned in at the ankle), eyes up with the ball in the lower edge of vision (head-down angles lowered), knees bent with the ball passed between the insides of both feet, shielding with the body between defender and ball, and the sole roll caught by the other foot.


All clips are on SK_UEFN_Mannequin, written to /Game/WaterBalloon/Football/Anims, 30 fps. "Mirror" clips also get a left-side copy `<name>_Mirror` (for the GK dive this is the dive to the left).

| Clip | Length | Events for gameplay (s) | Mirror |
|---|---|---|---|
| A_FB_Receive_R | 1.00 | contact 0.267, cushion 0.400, first touch 0.567 | yes |
| A_FB_Dribble_R (run loop overlay) | base loop, 2.50 | touch printed by the script | yes |
| A_FB_StepOver_R | 0.80 | fake plant 0.433, take-away touch (left outside) 0.567 | yes |
| A_FB_DragBack_R | 0.70 | sole on ball 0.167, roll back 0.333 | yes |
| A_FB_CutInside_R | 0.60 | chop touch 0.267 | yes |
| A_FB_OutsideTap_R | 0.50 | touch 0.233 | yes |
| A_FB_CloseControl | 0.67 loop | right inside touch 0.100, left inside touch 0.433 | no |
| A_FB_Shield_R | 1.00 loop | shoulder check 0.500 (defender on the left, sole on ball) | yes |
| A_FB_SoleRoll_R | 0.70 | roll 0.333, catch with left inside 0.467, push 0.600 | yes |
| A_FB_Shoot_R | 1.00 | contact 0.333 (same as the current shoot impulse) | yes |
| A_FB_GK_Ready | 1.00 loop | none | no |
| A_FB_GK_DiveR | 1.20 | takeoff 0.333, full stretch 0.533, land 0.733 (ends lying, ball held) | yes = dive left |
| A_FB_GK_CatchHigh | 0.80 | catch 0.467 | no |

Ground check in the offline preview skeleton: the lowest bone stays above -6 cm in every frame (toes brush the turf during weight transfers). The GK dive and catch move the pelvis (jump +45 cm, dive 175 cm sideways), so play them with root motion off and move the actor in code, or convert the pelvis offset to root motion later.

Run: copy `author_football_anims.py` and `football_poses.py` to `Scripts/`, stop PIE, then `py "D:/AI-Game-Studio-UE/WaterBalloonUE2_Football/Scripts/author_football_anims.py"`. To rebuild some clips only, set `CONFIG["only"] = ["A_FB_Shoot_R"]`.

Gameplay hook-up ideas (not built yet): skill moves on a key (for example Q = step-over, E = drag-back, F = cut, R = outside tap), each nudging the ball at its event time; GK Ready as the keeper's idle, dive chosen by the side of the ball's predicted crossing point, catch high when the ball is above 170 cm.

## 1. Coaching cues used (no video footage copied)

Gathered from coaching material such as [The FA Boot Room: receiving](https://www.thefa.com/bootroom/resources/coaching/how-to-help-players-improve-their-receiving-skills), [Soccer Coach Weekly: what is receiving](https://www.soccercoachweekly.net/coaching-advice/what-is-receiving), [FIFA Training Centre: mastering ball control](https://www.fifatrainingcentre.com/en/practice/elite-sessions/in-possession/mastering-ball-control.php) and [TeamStats: dribbling points](https://www.teamstats.net/football-coaching/drills/attacking/points-for-dribbling).

Receive (inside of the foot):
1. Side-on, open body: hips turned toward where the first touch will go, chest still facing the ball.
2. Standing foot beside the line of the ball, knee soft, weight on it.
3. Receiving foot turned out (toe out about 70 to 90 degrees), ankle locked, toe up, contact through the middle of the ball.
4. Cushion: the foot moves back with the ball at contact to take the pace off.
5. Arms out for balance, eyes on the ball until contact, then head up to scan.
6. First touch out of the feet into space, not dead under the body.

Dribble (close control while running):
1. Low centre of gravity, torso slightly forward, knees soft.
2. Small, frequent touches with the laces or the outside, toe pointed down, ankle locked.
3. Touch the ball as the foot comes through, just before it lands, so the ball stays one stride ahead.
4. Arms slightly out; head down at the touch and up between touches to scan.

## 2. How the script authors motion

- It duplicates a base clip from the Raider skeleton: an idle for the receive, a forward jog or run loop for the dribble.
- For every frame it reads every bone's local and component-space transform with `AnimPoseExtensions`.
- Key poses are rotation offsets in the character frame: F, B, U, D, L, R, and OUT or IN (away from or toward the midline for that bone's side). `("D", "F", 20)` on a thigh lifts the knee forward 20 degrees. This avoids the per-bone axis differences of the UE5 mannequin.
- The new local rotation is `L' = L * B^-1 * D * B` (B is the base component rotation). Children inherit the parent offset, so a knee bend follows a turned-out leg.
- Between keys it uses slerp with smoothstep easing.
- The standing ankle is kept at its base height by lowering the pelvis (simple ground fix, no IK).
- The tracks are written with `AnimationDataController.set_bone_track_keys` inside one undo bracket, then saved.

## Status (2026-12-10)

- v1 ran in the editor and saved `A_FB_Receive_R` and `A_FB_Dribble_R` in /Game/WaterBalloon/Football/Anims (bases: M_Neutral_Stand_Idle_Loop, M_Neutral_Run_Loop_F on SK_UEFN_Mannequin). Contact: toe out 77 deg, ankle 11.4 cm. Cushion: toe out 83 deg, ankle 9.5 cm.
- Feedback from the shots: the receive barely bends the knees or leans the torso, and the dribble touch was picked mid-swing (frame 46, ankle 25.5 cm).
- v2 (this file, not yet run): standing knee 40 to 44 deg, torso lean 10 to 12, right knee 38, head down 16 to 18. The dribble touch is now the frame 2 frames before the right foot lands, with no extra knee reach, and toe down 20. Offline contact check: toe out 69 deg, right ankle 14.5 cm, pelvis lowered 5.5 cm.
- Next on the PC: copy this script over `Scripts/author_football_anims.py`, stop PIE, run it (it overwrites the two clips in place), take shots, then wire AC_Footballer (section 6).
- The tables below are v1 values; the script's RECEIVE_KEYS is the source of truth.

## 3. Receive: `A_FB_Receive_R` (30 fps, 30 frames, 1.0 s, right inside foot)

Degrees. "flat" means the ankle offsets the leg so the sole stays level.

| Frame (s) | Phase | Pelvis / spine / head | Left (standing) leg | Right (receiving) leg | Arms |
|---|---|---|---|---|---|
| 0 (0.00) | Ready | spine_01 fwd 3, head down 8 | thigh fwd 6, knee 12, flat | same as left | out 10 |
| 4 (0.13) | Open | pelvis turned right 12, spine_03 back left 8, lean 4, head down 10 | turned left 12 (keeps foot planted), thigh fwd 10, knee 22, flat | thigh turned out 45, lifted 14, knee 30, toe up 20 | L out 30 fwd 10, R out 24 back 5, elbows 12 to 15 |
| 8 (0.27) | **Contact** | pelvis right 15, spine_01 fwd 6, spine_03 left 10 | turned left 15, thigh 12, knee 26, flat | turned out 65, lifted 24, knee 28, toe up 24 (ankle locked) | L out 38, R out 30 |
| 12 (0.40) | **Cushion** | pelvis right 15, spine_01 fwd 8, head down 14 | thigh 14, knee 30, flat | lift drops to 10 (foot pulled back with the ball), knee 24, toe up 16 | L out 36, R out 28 |
| 17 (0.57) | First touch | pelvis right 10, head up (4), pelvis 2 cm forward | thigh 10, knee 22, flat | turned out 55, lifted 22, across 6, knee 18 | as Open |
| 23 (0.77) | Set down | pelvis right 4, head 4 | thigh 6, knee 14, flat | turned out 20, thigh 6, knee 14, flat | out 12 |
| 30 (1.00) | Neutral | base idle | base | base | base |

Offline check of the contact pose: right toe turned 71 degrees out, right ankle 14 cm up (about 6 cm off the ground), left ankle kept on the ground, pelvis lowered 2.4 cm.

## 4. Dribble: `A_FB_Dribble_R` (base loop length and fps kept)

- Posture on every frame: spine_01 fwd 6, spine_03 fwd 4, neck fwd 4, arms out 12, elbows 8.
- Touch frame: the frame where the right foot is furthest in front of the pelvis in the base loop (found automatically).

| Offset from touch (frames at 30 fps) | Right leg |
|---|---|
| -6 | base |
| -3 | toe down 15, thigh fwd 4 |
| 0 **touch** | toe down 25 (laces on the ball), toe in 10, thigh fwd 6, knee opened 10 (reach) |
| +3 | toe down 12, knee opened 4 |
| +6 | base |

Head: down 14 at the touch, 6 at a quarter cycle, up 4 at half cycle (scan), then back down.

## 5. Run plan for the device session (UE 5.9 copy project)

1. Open `D:\AI-Game-Studio-UE\WaterBalloonUE2_Football`. Enable the Python Editor Script Plugin if it is off.
2. Copy `author_football_anims.py` to the PC (for example `D:\AI-Game-Studio-UE\Scripts\`).
3. Find the Raider base clips: an in-place idle and a forward jog or run loop on the same skeleton as the current Kick/Receive clips. Put their object paths in `CONFIG["receive"]["base"]` and `CONFIG["dribble"]["base"]`, and the skeleton path in `CONFIG["skeleton"]`. Leaving them as None makes the script search by name, which may pick a clip from another skeleton.
4. First run with `"dry_run": True`, then `False`. In the Output Log (Cmd mode): `py "D:/AI-Game-Studio-UE/Scripts/author_football_anims.py"`.
5. Read the `[FBAnim]` lines: contact or touch times, toe yaw (expect 60 to 90 at contact), ankle height.
6. Open both clips in the Animation Editor, scrub frames 0, 8, 12 and 17 of the receive, and take screenshots from the side and the front.
7. Hook them up in `AC_Footballer` (section 6), test in PIE on `L_Football`, and take the same captures as `pie_dribble_run.png`.
8. For the left foot, set `"mirror": True` and run again (outputs `_Mirror` clips).

If a bone is missing, the script stops and prints the skeleton's bone list. If the Raider uses another bone naming, rename the keys in `RECEIVE_KEYS`, `DRIBBLE_*` and `REQUIRED_BONES`.

## 6. Gameplay changes in `AC_Footballer` to match the timing

- Receive: today the ball is damped to 15% at the moment the clip starts, so the cushion plays after the ball has already stopped. Trigger the clip when `distance / ball speed` is about 0.27 s (the contact time), and damp the ball at 0.27 s into the clip. Then over 0.13 s (until the cushion at 0.40 s), move the ball with the right foot, or damp it in two steps (40% at contact, 15% at the cushion).
- First touch: at 0.57 s give the ball a small push (about 250 cm/s) toward the player's forward-left, the space the open body faces.
- Dribble: the 0.45 s cooldown restarts the clip in the middle of its loop. Better: while the player has the ball, use the dribble loop as the run animation (locomotion state or blend by a `bHasBall` flag) and nudge the ball at the printed touch time of each loop. If it stays a one-shot montage, make the cooldown equal to the loop length and nudge at the touch time.

## 7. Risks and what is not verified

- The script has not run in Unreal yet; only the math is tested offline, and the Unreal calls with a mock. API names were checked against the UE5 Python docs (`AnimPoseExtensions.get_anim_pose_at_frame`, `get_bone_pose`, `AnimationDataController.set_bone_track_keys`, `set_number_of_frames`, `AnimSequence.controller`). UE 5.9 may rename something; the error will say which call failed.
- There is no foot IK: the standing foot is kept at height only by moving the pelvis, so a little foot sliding is possible when the hips turn. Fix by lowering the hip turn or adding a Foot IK or Leg IK node in the AnimBP.
- Notifies and curves from the base clips are kept. Remove footstep notifies from the receive clip if they sound wrong.
- No Blender script, because Blender is not installed and the Unreal script covers the job.
