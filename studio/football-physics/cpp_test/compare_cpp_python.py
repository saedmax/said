"""Build sim_test.cpp with g++, run the same scenarios in ballphys.py, compare."""
import math, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from ballphys import BallSim, BallState, Capsule, simulate

def py():
    r = {}
    def rec(n, s):
        st = s.state
        r[n] = list(st.p) + list(st.v) + list(st.w) + [len(s.contacts), int(st.asleep)]
    a = math.radians(25)
    s = BallSim(); s.kick((30*math.cos(a), 0, 30*math.sin(a)), (0, -20, 15)); simulate(s, 10.0); rec("shot", s)
    s = BallSim(); s.kick((10, 0, 0)); simulate(s, 40.0); rec("roll", s)
    s = BallSim(state=BallState(p=(0, 0, 2.0))); simulate(s, 4.0); rec("drop", s)
    s = BallSim(state=BallState(p=(-1, .22, 1.2), v=(15, 0, 0)))
    for _ in range(60): s.step(1/240, [Capsule((0,0,1),(0,0,1.45),.17,"body",7)])
    rec("glance", s)
    s = BallSim(state=BallState(p=(-1, 0, .3), v=(40, 0, 0)))
    for _ in range(2): s.step(1/30, [Capsule((0,0,.1),(0,0,.5),.05,"leg")])
    rec("shin", s)
    s = BallSim(state=BallState(p=(0, 0, .11), grounded=True)); s.kick_with_foot((18, 3, 2), (-.09, -.06, 0)); simulate(s, 1.5); rec("footkick", s)
    return r

def cpp():
    exe = "/tmp/fb_sim_test"
    subprocess.check_call(["g++", "-std=c++17", "-O2", "-Wall", "-I", os.path.join(HERE, "..", "FootballBallPhysics", "Source", "FootballBallPhysics", "Public"), "-o", exe, os.path.join(HERE, "sim_test.cpp")])
    out = subprocess.check_output([exe], text=True)
    return {l.split()[0]: [float(x) for x in l.split()[1:]] for l in out.strip().splitlines()}

if __name__ == "__main__":
    P, C = py(), cpp()
    worst = 0.0
    for k in P:
        d = max(abs(a - b) for a, b in zip(P[k], C[k]))
        worst = max(worst, d)
        print(f"{k:9s} max|py-cpp| = {d:.2e}   pos py={[round(x,3) for x in P[k][:3]]} contacts={int(P[k][9])}/{int(C[k][9])}")
    print("MATCH" if worst < 1e-6 else "MISMATCH")
    sys.exit(0 if worst < 1e-6 else 1)
