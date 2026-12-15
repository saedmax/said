# Wiring the football clips into gameplay (spec for whoever edits AC_Footballer)

Clips: /Game/WaterBalloon/Football/Anims (SK_UEFN_Mannequin, 30 fps). `_Mirror` = left-side version.
Play them the same way the current kick/receive clips are played (server picks, MulticastPlay on all machines). Apply ball changes on the server at the event time after the clip starts, and only if the ball is still within reach (same 140 cm rule as the kick).

## 1. Replace existing clips

| Current | New | Ball event |
|---|---|---|
| A_Football_Receive_v2 | A_FB_Receive_R (ball on the player's right) or A_FB_Receive_R_Mirror (left) | Trigger when distance / ball speed is about 0.27 s. At 0.267 s scale velocity to 40%; at 0.400 s to 15%; at 0.567 s add a 250 cm/s push toward the player's forward-left (mirror: forward-right) |
| A_Football_Shoot_v2 | A_FB_Shoot_R | Keep the impulse at 0.333 s (same as today) |
| A_Football_Dribble | A_FB_Dribble_R as the run animation while the player has the ball (or keep the one-shot with cooldown = 2.5 s) | Nudge at the touch time the build prints (about 1.5 s into the loop) |

Pick R or Mirror by which side of the player the ball is on: dot(ball - player, player right) >= 0 → R.

| A_Football_Pass_v2 | A_FB_Pass_R / _Mirror (left foot) | Keep the pass impulse at 0.233 s |

Left-foot shot: A_FB_Shoot_R_Mirror (contact 0.333 s). Choose the foot by ball side as above.

Aerial balls (ball above 120 cm, coming at the player within 250 cm):
- Ball height at arrival 140 to 200 cm: A_FB_Header. Contact at 0.567 s (jump starts 0.333 s); at contact set ball velocity to 900 cm/s forward and slightly up.
- Ball height 100 to 140 cm: A_FB_ChestControl. At 0.300 s scale velocity to 10% and let it drop in front (add 80 cm/s forward).

## 2. Skill moves (new inputs, only when the ball is within 75 cm in front)

| Input | Clip | Ball event (server) |
|---|---|---|
| Q | A_FB_StepOver_R / _Mirror (alternate each press) | at 0.567 s: set ball velocity 450 cm/s toward forward-left (mirror: forward-right) |
| E | A_FB_DragBack_R | at 0.333 s: set ball velocity 250 cm/s backward (-forward) |
| F | A_FB_CutInside_R / _Mirror | at 0.267 s: set ball velocity 400 cm/s to the left (mirror: right), slight back |
| R | A_FB_OutsideTap_R / _Mirror | at 0.233 s: set ball velocity 350 cm/s forward-right (mirror: forward-left) |
| Hold C (standing still) | A_FB_CloseControl (loop) | at 0.100 s and 0.433 s of each loop: small 60 cm/s lateral taps, alternating |
| Hold Shift near an opponent (within 200 cm) | A_FB_Shield_R if the opponent is on the left, else _Mirror (loop) | Keep the ball pinned 30 cm in front of the far foot |
| X | A_FB_SoleRoll_R / _Mirror | at 0.333 s: 150 cm/s lateral roll; at 0.600 s: 300 cm/s forward |

Block movement input for the clip length (0.5 to 0.8 s) so the move plays fully. Cooldown 0.3 s after each move.

## 3. Goalkeeper (a player or bot standing inside the 5 m box with a GK flag)

- Idle: A_FB_GK_Ready as a loop instead of the normal idle.
- On a shot (ball speed > 1200 cm/s heading at the goal), predict where it crosses the goal line:
  - Height > 170 cm and within 60 cm sideways: A_FB_GK_CatchHigh. At 0.467 s, if the ball is within 80 cm of the hands, attach it to the hands (or zero its velocity) and count a save.
  - Otherwise, dive toward that side: A_FB_GK_DiveR (to the keeper's right) or A_FB_GK_DiveR_Mirror (left). From v5 the 175 cm sideways travel is in the ROOT bone and the clip has Enable Root Motion on, so play it as a montage and the capsule follows. If the Mover character ignores montage root motion, turn root motion off on the clip and translate the capsule 175 cm toward the dive side from 0.333 s to 0.733 s instead. At 0.533 s, if the ball is within 90 cm of either hand, save it.
- After the dive (1.2 s), play A_FB_GK_GetUpR (or _Mirror after a left dive), 1.0 s, back on feet at 0.8 s, then loop A_FB_GK_Ready.

## 4. Check in PIE

Capture: receive at contact, each skill move at its event, shoot at contact, the GK dive at full stretch. Watch for foot sliding on the receive and the skill moves (no foot IK yet).
