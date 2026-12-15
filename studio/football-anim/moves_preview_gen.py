import sys, json, math, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import author_football_anims as fa, football_poses as P
PAR={"pelvis":None,"spine_01":"pelvis","spine_03":"spine_01","spine_05":"spine_03","neck_01":"spine_05","head":"neck_01","head_top":"head",
"clavicle_l":"spine_05","upperarm_l":"clavicle_l","lowerarm_l":"upperarm_l","hand_l":"lowerarm_l",
"clavicle_r":"spine_05","upperarm_r":"clavicle_r","lowerarm_r":"upperarm_r","hand_r":"lowerarm_r",
"thigh_l":"pelvis","calf_l":"thigh_l","foot_l":"calf_l","ball_l":"foot_l",
"thigh_r":"pelvis","calf_r":"thigh_r","foot_r":"calf_r","ball_r":"foot_r"}
C={"pelvis":(0,0,100),"spine_01":(0,0,108),"spine_03":(0,0,124),"spine_05":(0,0,140),"neck_01":(0,0,150),"head":(0,0,158),"head_top":(0,0,178),
"clavicle_l":(3,0,146),"upperarm_l":(18,0,146),"lowerarm_l":(21,-2,118),"hand_l":(23,2,92),
"clavicle_r":(-3,0,146),"upperarm_r":(-18,0,146),"lowerarm_r":(-21,-2,118),"hand_r":(-23,2,92),
"thigh_l":(10,0,95),"calf_l":(11,1,51),"foot_l":(12,-2,8),"ball_l":(12,12,2),
"thigh_r":(-10,0,95),"calf_r":(-11,1,51),"foot_r":(-12,-2,8),"ball_r":(-12,12,2)}
ORDER=list(PAR); info=fa.CharFrame(C)
def clip(keys,frames):
    out=[]
    for i in range(frames+1):
        pa,pb,t=fa.resolve_keys(keys,i)
        deltas,off,ground=fa.blend_deltas(info,pa,pb,t)
        shift=fa.ground_fix(C,deltas,fa.offset_cs(info,off),ground,False)
        if ground.get("ankle"): deltas=fa.pin_ankles(info,C,deltas,shift,ground["ankle"])
        deltas=fa.clamp_toes(info,C,deltas,shift)
        acc={};pos={}
        for b in ORDER:
            p=PAR[b]
            if p is None: acc[b]=deltas.get(b,fa.Q_ID); pos[b]=fa.v_add(C[b],shift)
            else:
                pos[b]=fa.v_add(pos[p],fa.q_rotate(acc[p],fa.v_sub(C[b],C[p]))); acc[b]=fa.q_mul(acc[p],deltas.get(b,fa.Q_ID))
        out.append({b:[round(-v[0],1),round(v[1],1),round(v[2],1)] for b,v in pos.items()})
    return out
def mid(f,a,b,off=(0,0,0)): return [(f[a][k]+f[b][k])/2+off[k] for k in range(3)]
def ball_track(fr, spec, n):
    kind=spec[0]; res=[]
    if kind=="receive":
        def inside(i):
            a=fr[i]["foot_r"];c=fr[i]["ball_r"];m=[(a[k]+c[k])/2 for k in range(3)]
            d=[c[0]-a[0],c[1]-a[1]];L=math.hypot(*d) or 1;d=[d[0]/L,d[1]/L]
            return [m[0]-d[1]*13,m[1]+d[0]*13,11]
        cp=inside(8)
        for i in range(n+1):
            if i<=8: b=[cp[0],cp[1]+342*(8-i)/30,11]
            elif i<=12: b=inside(i)
            elif i<=17: e=inside(12); b=[e[0],e[1]+12*(i-12)/30,11]
            else: e=inside(12); b=[e[0]-112*(i-17)/30,e[1]+2+222*(i-17)/30,11]
            res.append(b)
    elif kind=="kick":  # ball rests at start until touch frame, then moves with vel (cm/s)
        _,at,start,vel=spec
        if isinstance(start,str):
            m=mid(fr[at],"foot_"+start,"ball_"+start); start=[m[0],m[1]+8]
        for i in range(n+1):
            t=max(0,i-at)/30; res.append([start[0]+vel[0]*t,start[1]+vel[1]*t,max(11,11+vel[2]*t-490*t*t) if len(vel)>2 else 11])
    elif kind=="catch":  # ball flies in to the hands, then stays between them
        _,at,frm=spec[:3]
        a,b,fw=(spec[3] if len(spec)>3 else ("hand_l","hand_r",0))
        anc=lambda i: mid(fr[i],a,b,(0,fw,0))
        h=anc(at)
        for i in range(n+1):
            if i<at: t=(at-i)/30; res.append([h[0]+frm[0]*t,h[1]+frm[1]*t,h[2]+frm[2]*t])
            elif a=="hand_l": res.append(anc(i))
            else: t=(i-at)/30; res.append([h[0],h[1]+(700 if a=="head" else 60)*t,max(11,h[2]+(150 if a=="head" else 0)*t-490*t*t)])
    elif kind=="track":  # (frame, x, y) keys, linear
        pts=spec[1]
        for i in range(n+1):
            for (fa_,xa,ya),(fb,xb,yb) in zip(pts,pts[1:]):
                if fa_<=i<=fb:
                    t=(i-fa_)/max(1,fb-fa_); res.append([xa+(xb-xa)*t,ya+(yb-ya)*t,11]); break
    else:
        res=[None]*(n+1)
    return [[round(x,1) for x in b] if b else None for b in res]
BALL={"A_FB_Receive_R":("receive",),
 "A_FB_StepOver_R":("kick",17,"l",[-260,120]),
 "A_FB_DragBack_R":("kick",6,[-12,26],[0,-90]),
 "A_FB_CutInside_R":("kick",8,"r",[-280,-20]),
 "A_FB_OutsideTap_R":("kick",7,"r",[220,140]),
 "A_FB_Shoot_R":("kick",10,"r",[-90,2600,300]),
 "A_FB_GK_DiveR":("catch",16,[0,900,20]),
 "A_FB_GK_CatchHigh":("catch",14,[0,900,-60]),
 "A_FB_GK_Ready":(None,),
 "A_FB_GK_GetUpR":(None,),
 "A_FB_Pass_R":("kick",7,"r",[-30,1300]),
 "A_FB_Header":("catch",17,[0,600,-40],("head","head_top",14)),
 "A_FB_ChestControl":("catch",9,[0,500,200],("spine_03","spine_05",16)),
 "A_FB_CloseControl":("track",[(0,6,26),(3,6,26),(9,-6,28),(13,-6,28),(19,6,26),(20,6,26)]),
 "A_FB_Shield_R":("track",[(0,16,24),(30,16,24)]),
 "A_FB_SoleRoll_R":("track",[(0,4,30),(5,4,30),(10,-4,28),(14,-16,26),(18,-16,30),(21,-14,62)])}
NAMES={"A_FB_Receive_R":"استلام بباطن القدم","A_FB_StepOver_R":"خطوة فوق الكرة","A_FB_DragBack_R":"سحب للخلف","A_FB_CutInside_R":"قطع للداخل","A_FB_OutsideTap_R":"دفع بخارج القدم","A_FB_Shoot_R":"تسديد بوجه القدم","A_FB_GK_Ready":"حارس: استعداد","A_FB_GK_DiveR":"حارس: ارتماء يمين","A_FB_GK_CatchHigh":"حارس: إمساك عالي","A_FB_CloseControl":"تحكم قريب بالقدمين","A_FB_Shield_R":"حماية الكرة","A_FB_SoleRoll_R":"دحرجة بالنعل","A_FB_GK_GetUpR":"حارس: نهوض بعد الارتماء","A_FB_Pass_R":"تمريرة بباطن القدم","A_FB_Header":"ضربة رأس","A_FB_ChestControl":"ترويض بالصدر"}
out=[]
for s in P.CLIPS:
    if s["kind"]!="oneshot": continue
    fr=clip(s["keys"],s["frames"])
    low=min(min(v[2] for v in f.values()) for f in fr)
    print(s["name"],"lowest joint z %.1f"%low, "max pelvis z %.1f"%max(f["pelvis"][2] for f in fr))
    out.append({"id":s["name"],"name":NAMES[s["name"]],"frames":fr,"ball":ball_track(fr,BALL[s["name"]],s["frames"]),"events":s.get("events",{}),"keys":sorted(s["keys"].keys())})
json.dump({"clips":out,"bones":[[b,PAR[b]] for b in ORDER if PAR[b]]},open(sys.argv[1] if len(sys.argv)>1 else "all.json","w"))
