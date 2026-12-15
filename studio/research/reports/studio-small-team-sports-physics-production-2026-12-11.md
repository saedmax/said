# How do small indie studios (1-10 people) structure production of a sports or physics-heavy game from prototype to vertical slice, and which roles can a solo dev hand to AI agents?
Date: 2026-12-11  |  Confidence: medium (studio examples are sourced; the agent role split is our recommendation)

## Answer (3-5 lines)
In the small teams we found, one person owns the "feel" code (the controller and physics), and art waits until that is fun. The physics is real at the core, with faked forces blended on top. The order is: prototype the feel, test it on players, block out one arena or level with placeholder shapes, playtest, then dress that one slice to near-final quality (art, lighting, sound). The vertical slice proves the full stack on a small scope, so feel the slice is judged on is what pre-production must lock down. Outside partners usually take audio, ports and publishing. For a solo dev, agents can take scaffolding, tooling, build/CI, test harnesses, docs and research. The human keeps game feel, final art direction and playtest judgement.

## Studio examples
| Studio | Game | Team size | Engine | Practice to copy |
|---|---|---|---|---|
| Megagon Industries | Lonely Mountains: Downhill | small: 2 founders, plus 1 artist from late 2018 (total unverified) | Unity | Bike movement on real physics (inertia, drag, friction) with faked balance and suspension blended in, and a ragdoll on crash. Levels go spline blockout, then primitive placeholders, then playtest, then art pass, then polish. One dev owns the bike physics. Sound is outsourced. |
| No Brakes Games | Human: Fall Flat | 1 | unverified | Started as a narrow input experiment (Intel RealSense hand tracking). Big features such as co-op were added from player and streamer feedback. |
| Psyonix | Rocket League | unverified | Unreal Engine 3 | Grittier and open-world versions never reached a fun, playtestable build until the team refocused on car soccer. Contract work paid for development. Networked physics talk at GDC 2018. |
| Dunk Dunk team | Dunk Dunk | 2 (developer + artist) | Unity | At the public vertical slice demo, players didn't get the twin-stick controls. The controls were rewritten to simple platformer-style ones, and the old scheme stayed as "Pro Controls." Art was redone 3 times. 7 years in spare time. |
| Metalhead | Super Mega Baseball | 2 founders at start (2008); later size unverified | unverified | The founders funded early development with contract work. |
| Sloclap | Rematch (football) | not small; size unverified | UE5 | Hand-made animations blended by context (slide, volley, collision), synced across the network. Builds run on Epic Horde. |

## How we apply it (role -> human or agent)
*(Recommendation, not sourced fact.)*
1. **Feel prototype (2-4 weeks): human-owned.** Build the player, ball and kick prototype in UE5 with Chaos physics on a gray-box pitch. Follow the Megagon approach: real physics for the ball, faked assists for dribble magnetism, first touch and shot curve. *Agent:* scaffold the C++/Blueprint components, add tunable parameters and a debug HUD.
2. **Playtest gate: human.** Test it on outside players early. Both Dunk Dunk and Rocket League changed course after playtests. *Agent:* write the playtest form, log telemetry, summarize feedback.
3. **Blockout: shared.** Build one pitch and one match mode with placeholder capsules. *Agent:* match rules, state machine, basic AI teammates, unit and functional tests.
4. **Vertical slice: human art direction, agents as helpers.** Produce one stadium, one kit set and one match length at near-final quality. *Agents:* Blender pipeline scripts (export, LOD, naming checks), UE import automation, build/CI, perf captures.
5. **Always agent-run:** research, docs, the task list, and code review of every change.
6. **Stays human:** game-feel tuning, animation quality calls, final art, licensing of football likenesses, and publisher pitch.

## Risks / unknowns
- No primary source found on a small *football* team going from prototype to vertical slice. Rematch is too big a team to count as a peer.
- Networked ball physics is hard. Rocket League needed a dedicated GDC talk for it, so the slice should be offline or local multiplayer first.
- NVIDIA (Mar 2026) says AI agents fail on large UE C++ codebases without engine context, so keep modules small and documented.
- Several team sizes and engines above are unverified.

## Sources (seen 2026-12-11)
- [80.lv: Level production in Lonely Mountains: Downhill](https://80.lv/articles/level-game-production-lonely-mountains-downhill)
- [GamingBolt: Human Fall Flat interview](https://gamingbolt.com/human-fall-flat-interview-what-dreams-may-come)
- [Game Developer: Human Fall Flat dev credits community feedback](https://www.gamedeveloper.com/business/-i-human-fall-flat-i-dev-credits-community-feedback-for-success)
- [Game Developer: How Rocket League succeeded](https://www.gamedeveloper.com/business/smart-calls-timing-luck-poverty-how-i-rocket-league-i-succeeded)
- [GDC Vault: It IS Rocket Science! The Physics of Rocket League (2018)](https://www.gdcvault.com/play/1024972/)
- [Unity blog: Dunk Dunk, 7 years from hobby project to published game](https://unity.com/blog/dunk-dunk-7-years-from-hobby-project-to-published-game)
- [Game Developer: Making of Super Mega Baseball No.2](https://www.gamedeveloper.com/business/making-of-super-mega-baseball-no-2-start-up)
- [Unreal Engine: Rematch reinvents football using UE5](https://www.unrealengine.com/developer-interviews/rematch-reinvents-football-using-unreal-engine-5)
- [Game Developer: What you should take out of pre-production](https://www.gamedeveloper.com/game-platforms/what-you-should-take-out-of-pre-production)
- [NVIDIA: Reliable AI coding for Unreal Engine (Mar 2026)](https://developer.nvidia.com/blog/reliable-ai-coding-for-unreal-engine-improving-accuracy-and-reducing-token-costs)
