"""Shared stadium dimensions (metres, Blender Z-up, pitch centre at origin, goals on +/-X).

Matches the current UE map L_Football: 32 x 20 m pitch, goal mouth 3.2 m wide,
crossbar underside 1.6 m, goal lines at X = +/-1600 cm.
"""

# pitch
PITCH_LEN = 32.0          # X
PITCH_WID = 20.0          # Y
LINE_W = 0.10
CENTRE_R = 3.0
PEN_DEPTH = 5.0
PEN_HALF_W = 6.0
GA_DEPTH = 1.8
GA_HALF_W = 3.2
PEN_SPOT = 3.6
PEN_ARC_R = 3.0
CORNER_R = 0.6
STRIPE_W = PITCH_LEN / 14  # mowing stripes along X

# goal (local: origin at goal-line centre on the ground, net toward +X)
GOAL_HALF_MOUTH = 1.6     # inner face of posts
GOAL_HEIGHT = 1.6         # underside of crossbar
POST_R = 0.06
GOAL_DEPTH = 1.3          # ground bar behind the line
GOAL_ROOF_DEPTH = 0.8     # net roof length before it slopes down

# boards (inner face) and turf area
BOARD_X = 18.0            # behind the goal lines
BOARD_Y = 11.5            # beside the touch lines
BOARD_H = 0.9
BOARD_T = 0.08
BOARD_SEG = 3.6           # one ad per 3.6 m (cell aspect 4:1)
INVISIBLE_WALL_H = 4.0    # UCX height: keeps ball and players in like the old walls
TURF_LEN = 2 * BOARD_X    # 36 m textured turf
TURF_WID = 2 * BOARD_Y    # 23 m

# stands
STAND_GAP = 1.8           # walkway between boards and the stand front wall
FRONT_WALL_H = 1.1
TIER_DEPTH = 0.85
TIER_RISE = 0.42
SIDE_TIERS = 9
END_TIERS = 6
CROWD_SEG = 4.8           # one crowd cell = 4.8 x 1.2 m
CROWD_H = 1.2
ROOF_OVERHANG = 1.5

# atlas (T_FB_Atlas.png): 2 columns x 8 rows of 1024 x 256 cells
ATLAS_SIZE = 2048
ATLAS_COLS = 2
ATLAS_ROWS = 8
CELL_W = ATLAS_SIZE // ATLAS_COLS
CELL_H = ATLAS_SIZE // ATLAS_ROWS
CELL = {
    "ad0": 0, "ad1": 1, "ad2": 2, "ad3": 3,
    "concrete": 4, "metal": 5, "dark": 6, "roof_under": 7,
    "roof_top": 8, "light": 9, "board_back": 10, "wall": 11,
    "seats_blue": 12, "seats_red": 13, "grass_dark": 14,
}
N_ADS = 4
N_CROWD = 4


def cell_uv(name_or_index):
    """UV rect (u0, v0, u1, v1) of an atlas cell, Blender convention (v up)."""
    i = CELL[name_or_index] if isinstance(name_or_index, str) else name_or_index
    c, r = i % ATLAS_COLS, i // ATLAS_COLS
    u0 = c / ATLAS_COLS
    u1 = (c + 1) / ATLAS_COLS
    v1 = 1 - r / ATLAS_ROWS
    v0 = 1 - (r + 1) / ATLAS_ROWS
    return u0, v0, u1, v1


def crowd_uv(i):
    """UV rect of crowd row i (0..3) in T_FB_Crowd.png."""
    v1 = 1 - i / N_CROWD
    v0 = 1 - (i + 1) / N_CROWD
    return 0.0, v0, 1.0, v1
