// Shared dimensions and tuning, in metres and seconds.
// Values come from the UE football mode (stadium_layout.py, ai_types.py,
// ballphys.py), converted from cm to m where needed.

export const PITCH = Object.freeze({
  halfX: 16.0, // goal lines at x = +/-16
  halfY: 10.0, // touch lines at y = +/-10
  boardX: 18.0, // ad boards behind the goals (ball bounces off them)
  boardY: 11.5, // ad boards beside the touch lines
  boardH: 0.9,
  centreR: 3.0,
});

export const GOAL = Object.freeze({
  halfW: 1.6, // inner face of the posts
  height: 1.6, // underside of the crossbar
  postR: 0.06,
  depth: 1.3,
});

export const BALL = Object.freeze({
  mass: 0.43,
  radius: 0.11,
  gravity: 9.81,
  airDensity: 1.2,
  cdLow: 0.45,
  cdHigh: 0.25,
  crisisV0: 10.0,
  crisisV1: 14.0,
  magnusK: 1.0,
  magnusClMax: 0.35,
  spinTauAir: 7.0,
  groundELo: 0.7,
  groundEHi: 0.5,
  groundEV: 20.0,
  groundImpactMu: 0.85,
  rollingMu: 0.08,
  rollingLin: 0.1,
  spinZTauGround: 0.6,
  bounceMinV: 0.6,
  sleepV: 0.03,
  maxTravel: 0.04,
  maxSubsteps: 64,
  boardE: 0.45,
  postE: 0.6,
  netE: 0.08,
});

export const PLAYER = Object.freeze({
  radius: 0.35,
  height: 1.8,
  runSpeed: 5.0,
  sprintSpeed: 6.8,
  jogSpeed: 3.0,
  dribbleSpeed: 3.8,
  accel: 22.0,
  kickReach: 1.3,
  shootSpeed: 26.0,
  passSpeed: 13.0,
  kickCooldown: 0.8,
  dribbleReach: 0.85,
  dribbleCooldown: 0.28,
  trapReach: 1.1,
  keeperReach: 1.05,
  keeperDiveReach: 1.6,
  keeperHoldTime: 1.1,
  tackleTime: 0.45,
  tackleSpeed: 8.0,
  tackleReach: 1.2,
  tackleCooldown: 1.2,
  stunTime: 0.7,
});

export const MATCH = Object.freeze({
  lengthSec: 180,
  goalPause: 3.0,
  kickoffPause: 1.2,
});
