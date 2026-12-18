#!/usr/bin/env python3
"""Writes src/data/machine-fridge.plan.json, the MachineFilm sample plan ("How a
refrigerator keeps food cold"), one shot per beat of the fridge episode's clock.json.
Times are word references ("w:boils") that tools/episode_to_machine.py resolves:
  python3 tools/make_machine_fridge.py
  python3 tools/episode_to_machine.py EPISODE_DIR src/data/machine-fridge.plan.json src/data/machine-fridge.json
usage: python3 tools/make_machine_fridge.py [OUT_PLAN.json]"""
import json, os, sys
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "src", "data", "machine-fridge.plan.json")
P=[]
def part(**k): P.append(k)
BODY="#7fcdbf"   # retro mint enamel: reads against the dark navy set
LINER="#4f6f8c"  # slate-blue interior: white food and blue pipe pop against it
# --- fridge body
part(id="cabinet",type="cabinet",pos=[0,0.93,0],size=[0.75,1.8,0.7],wall=0.05,material="enamel",color=BODY,seams=True)
part(id="liner",type="cabinet",pos=[0,0.93,0.012],size=[0.64,1.68,0.6],wall=0.012,material="white_plastic",color=LINER)
part(id="door",type="door",pos=[0,0.93,0.386],size=[0.75,1.8,0.07],hinge="left",swing=110,bins=3,material="enamel",color=BODY,seams=True)
part(id="lamp",type="lamp",pos=[0,1.70,0.12],radius=0.022,intensity=0.55,light="#a8e4ff")
for i,y in enumerate([0.52,0.92,1.27]):
    part(id=f"shelf{i+1}",type="shelf",pos=[0,y,0.02],size=[0.62,0.01,0.56])
part(id="apple1",type="apple",pos=[-0.22,0.57,0.1],radius=0.045)
part(id="apple2",type="apple",pos=[-0.13,0.57,0.17],radius=0.043,color="#7cb342")
part(id="apple3",type="apple",pos=[-0.21,0.57,-0.08],radius=0.045)
part(id="carton",type="carton",pos=[-0.06,0.625,0.0],size=[0.08,0.21,0.08])
part(id="bottle",type="bottle",pos=[-0.18,1.055,-0.02],radius=0.036,height=0.26)
part(id="cheese",type="box",pos=[0.12,0.96,0.06],size=[0.16,0.07,0.11],material="food",color="#f2c94c",bevel=0.012)
part(id="jar",type="jar",pos=[0.14,1.335,-0.04],radius=0.042,height=0.11,color="#c8324c",text="JAM")
part(id="pickles",type="jar",pos=[0.02,1.345,0.06],radius=0.038,height=0.13,color="#7fa83a",text="PICKLES")
part(id="eggs",type="eggs",pos=[0.12,0.947,-0.12],size=[0.2,0.05,0.1],count=6)
part(id="lettuce",type="lettuce",pos=[0.15,0.585,0.05],radius=0.07)
part(id="carrot1",type="carrot",pos=[0.03,0.545,0.18],rot=[0,20,90],length=0.16,radius=0.016)
part(id="carrot2",type="carrot",pos=[0.05,0.545,0.14],rot=[0,-10,92],length=0.14,radius=0.015)
part(id="soda",type="bottle",pos=[0.22,1.055,-0.15],radius=0.03,height=0.22,color="#c0392b")
# --- evaporator inside (top back)
part(id="evap_plate",type="box",pos=[0,1.52,-0.295],size=[0.56,0.36,0.012],material="painted_metal",color="#2c3d52",bevel=0.004)
part(id="evaporator",type="condenser",pos=[0,1.52,-0.27],size=[0.5,0.3,0.02],rows=7,radius=0.0065,wire=0,material="brushed_steel",color="#8fa3b8")
# --- back of the fridge
part(id="condenser",type="condenser",pos=[0,1.0,-0.42],size=[0.6,1.2,0.03],rows=12,radius=0.0065)
part(id="compressor",type="compressor",pos=[0.12,0.17,-0.52],radius=0.11,height=0.25,color="#23272d")
part(id="fan",type="fan",pos=[-0.23,0.2,-0.55],rot=[0,-90,0],radius=0.085,blades=5,material="black_plastic",color="#4a5260")
part(id="fan_motor",type="cylinder",pos=[-0.19,0.2,-0.55],radius=0.032,length=0.05,axis="x",material="painted_metal",color="#30343a")
part(id="discharge",type="tube",points=[[0.1585,0.30,-0.52],[0.1585,0.36,-0.52],[-0.36,0.36,-0.52],[-0.36,0.40,-0.42],[-0.30,0.40,-0.42]],radius=0.006,bend=0.03)
part(id="liquid_line",type="tube",points=[[-0.30,1.60,-0.42],[-0.34,1.60,-0.42],[-0.34,1.70,-0.42],[-0.25,1.70,-0.42],[-0.25,1.70,-0.30],[-0.25,1.67,-0.27]],radius=0.005,bend=0.025)
part(id="valve",type="valve",pos=[-0.29,1.70,-0.42],radius=0.016,axis="x")
part(id="suction",type="tube",points=[[-0.25,1.37,-0.27],[-0.25,1.30,-0.31],[-0.25,1.30,-0.47],[0.087,1.30,-0.47],[0.087,0.40,-0.47],[0.087,0.30,-0.50]],radius=0.0075,bend=0.04)
part(id="brand",type="label",pos=[0,1.81,0.352],size=[0.2,0.045,0.004],text="POLAR",color="#1c2a3a",ink="#bff1ff")
# --- hands: one touches the warm coils at the back (s11), one opens the door (s17)
part(id="hand_back",type="hand",pos=[0.22,0.92,-0.98],rot=[90,0,0],length=0.42,grip="open",hidden=True)
part(id="hand_door",type="hand",pos=[0.36,1.0,0.78],rot=[-90,0,0],length=0.42,grip="grip",hidden=True)
# --- cold air paths inside (invisible, carry arrow flows)
part(id="air_left",type="path",points=[[-0.18,1.38,-0.2],[-0.18,1.2,-0.05],[-0.18,1.02,0.12],[-0.18,0.98,0.22]],bend=0.1)
part(id="air_right",type="path",points=[[0.05,1.38,-0.2],[0.05,1.15,-0.04],[0.05,0.64,0.12],[0.05,0.58,0.24]],bend=0.12)
part(id="air_low",type="path",points=[[-0.25,0.9,-0.22],[-0.25,0.72,-0.05],[-0.25,0.62,0.2]],bend=0.1)
# --- cover over the evaporator (slides out in s03)
part(id="evap_cover",type="box",pos=[0,1.52,-0.235],size=[0.6,0.36,0.014],material="white_plastic",color="#e6edf1",bevel=0.006)
# --- heat leaving the milk, and cold air spilling out of the open door (invisible paths)
part(id="heat_milk",type="path",points=[[-0.06,0.76,0.0],[-0.06,0.95,-0.08],[-0.04,1.18,-0.18],[-0.02,1.40,-0.245]],bend=0.12)
for i,x in enumerate([-0.2,0.0,0.2]):
    part(id=f"spill{i+1}",type="path",points=[[x,1.05-0.25*i,0.12],[x,1.0-0.25*i,0.42],[x,0.7-0.2*i,0.72],[x,0.12,0.98],[x,0.04,1.4]],bend=0.15)


HOT=["#ff2a10","#ff6a1a","#ffb03a"]
COLD=["#bff1ff","#7fe0ff"]
TR=3  # trail ghosts per flow particle
A=[]
def anim(**k):
    if "from_" in k: k["from"]=k.pop("from_")
    A.append(k)
# s01-s02: door hangs open, warm milk gives off its heat
anim(type="open",part="door",at=-0.6,dur=0.4)
anim(type="glow",part="lamp",at=0,level=1.0)
anim(type="glow",part="carton",at=0.2,out="w:Boiling",color="#ff7a2a",level=0.35,pulse=0.6)
anim(type="flow",part="heat_milk",at="w:heat@s02_heat",out="e:s02_heat",colors=["#ff8a2a","#ffb347","#ffd27a"],speed=0.16,count=16,size=0.011,shape="dot",trail=TR,glow=1.4)
anim(type="pump",part="compressor",at=0,rate=2.6)
anim(type="spin",part="fan",at=0,axis="z",rps=1.6)
# s03: cover slides out, blue liquid creeps through the coiled pipe
anim(type="move",part="evap_cover",at="w:Hidden+0.25",dur=1.0,by=[0,0,0.6],ease="standard")
anim(type="disappear",part="evap_cover",at="w:Hidden+1.0",dur=0.4)
anim(type="flow",part="evaporator",at="w:pipe",colors=["#6fe3ff","#38b6ff","#2c8cff"],speed=0.24,count=34,size=0.0095,shape="dot",trail=TR,glow=1.3,reverse=True)
# s04-s05: it boils at -26 C, colder than the freezer
anim(type="flow",part="evaporator",at="w:strange",colors=["#2f8cff","#6fc4ff"],speed=0.16,count=46,size=0.0085,shape="dot",trail=2,glow=1.2)
anim(type="frost",part="evap_plate",at="w:pipe",dur=7.0,crystals=320)
anim(type="glow",part="evaporator",at="w:strange",out="e:s05_colder",color="#2f9bff",level=0.3,pulse=1.4)
# s06-s07: heat streams into the pipe, the milk cools
anim(type="flow",part="heat_milk",at="s:s06_soak",out="e:s07_milk",colors=["#ff8a2a","#ffb347","#ffd27a"],speed=0.28,count=24,size=0.011,shape="dot",trail=TR,glow=1.4)
anim(type="glow",part="carton",at="w:warmth",out="e:s07_milk",color="#5fc8ff",level=0.3)
anim(type="frost",part="carton",at="w:warmth",dur=2.6,crystals=90)
for k,p in enumerate(["air_left","air_right","air_low"]):
    anim(type="flow",part=p,at=f"s:s07_milk+{0.3*k:.1f}",out="e:s16_loop",colors=COLD,speed=0.3,count=[12,16,10][k],size=0.007,shape="dash")
# s08: warm gas runs down to the compressor
anim(type="flow",part="suction",at="s:s08_gas",colors=["#7cc4ff","#ffb36b","#ff8a3a"],speed=0.5,count=40,size=0.009,shape="dot",trail=TR,glow=1.3)
# s09: squeezed hot
anim(type="section",parts=["compressor"],axis="x",side="+",from_=0.3,to=0.12,at="s:s09_squeeze",dur=1.0,out="e:s09_squeeze",cap="#e8603c")
anim(type="flow",part="discharge",at="w:squeezes",colors=HOT,speed=0.4,size=0.008,shape="dot",trail=TR,glow=1.5)
anim(type="glow",part="compressor",at="w:hot@s09_squeeze",out="e:s09_squeeze",color="#ff3d1a",level=0.8,pulse=1.5)
anim(type="glow",part="discharge",at="w:hot@s09_squeeze",out="e:s10_coils",color="#ff5a1c",level=0.9,pulse=1.2)
# s10-s12: through the outside coils, into the kitchen
anim(type="flow",part="condenser",at="s:s10_coils",colors=["#ff3a14","#ff7a22","#ffb03a","#ffd98a"],speed=0.45,count=80,size=0.008,shape="dot",trail=TR,glow=1.4)
anim(type="glow",part="condenser",at="w:hotter",out="e:s12_leaving",color="#ff6a1c",level=0.75,pulse=0.7)
anim(type="shimmer",part="condenser",at="w:spills",out="e:s12_leaving",height=0.5)
anim(type="section",parts=["cabinet","liner","door","shelf1","shelf2","shelf3","apple1","apple2","apple3","carton","bottle","cheese","jar","evap_plate","evaporator"],axis="x",side="+",from_=0.55,to=0.02,at="s:s12_leaving-0.1",dur=0.8,out="e:s12_leaving",cap="#f0a23a")
anim(type="flow",part="heat_milk",at="s:s12_leaving",out="e:s12_leaving",colors=["#ff8a2a","#ffb347"],speed=0.3,count=22,size=0.012,shape="dot",trail=TR,glow=1.6)
# s13-s15: liquid again, through the valve, freezing cold
anim(type="flow",part="liquid_line",at="s:s13_liquid",colors=["#ff8a2a","#ffc65a","#41d2ff","#7fe8ff"],stops=[0,0.45,0.55,1],speed=0.24,count=16,size=0.0075,shape="dot",trail=TR,glow=1.4)
anim(type="glow",part="valve",at="w:valve",out="e:s14_valve",color="#9fe6ff",level=0.5,pulse=2.0)
anim(type="frost",part="liquid_line",at="w:pressure",dur=2.4,crystals=90)
anim(type="frost",part="evap_plate",at="w:freezing",dur=4.0)
anim(type="frost",part="evaporator",at="w:freezing+0.3",dur=4.0,crystals=160)
# s16: once around the loop, lit in order
order=[("evaporator","#5fd8ff"),("suction","#7cc4ff"),("compressor","#ff3d1a"),("discharge","#ff5a1c"),("condenser","#ff6a1c"),("liquid_line","#9fe6ff")]
for k,(p,c) in enumerate(order):
    anim(type="glow",part=p,at=f"w:loop+{-2.2+0.55*k:.2f}" if False else f"s:s16_loop+{0.6+0.55*k:.2f}",out=f"s:s16_loop+{1.35+0.55*k:.2f}",color=c,level=1.0)
anim(type="section",parts=["cabinet","liner","door","shelf1","shelf2","shelf3","apple1","apple2","apple3","carton","bottle","cheese","jar","evap_plate","evaporator"],axis="x",side="+",from_=0.55,to=0.02,at="s:s16_loop-0.1",dur=0.8,out="e:s16_loop-0.3",cap="#f0a23a")
# hand touches the warm coils (s11)
anim(type="appear",part="hand_back",at="s:s11_touch",dur=0.3,style="pop",ease="standard")
anim(type="move",part="hand_back",at="s:s11_touch",dur=1.2,by=[0,0,0.29],ease="decel")
anim(type="move",part="hand_back",at="e:s11_touch-0.8",dur=0.6,by=[0,0,-0.12],ease="accel")
anim(type="disappear",part="hand_back",at="e:s11_touch-0.2",dur=0.2)
# door shuts during s16, a hand opens it again in s17 ("leave the door open")
anim(type="close",part="door",at="s:s16_loop+0.6",dur=0.6,ease="accel")
anim(type="appear",part="hand_door",at="s:s17_kitchen",dur=0.3,style="pop",ease="standard")
anim(type="move",part="hand_door",at="s:s17_kitchen",dur=0.5,by=[0,0,-0.29],ease="decel")
anim(type="open",part="door",at="w:open@s17_kitchen-0.2",dur=1.4,ease="standard")
anim(type="move",part="hand_door",at="w:open@s17_kitchen-0.2",dur=0.7,by=[-0.32,0,0.47],ease="sine")
anim(type="move",part="hand_door",at="w:open@s17_kitchen+0.5",dur=0.7,by=[-0.66,0,0.12],ease="sine")
anim(type="disappear",part="hand_door",at="w:open@s17_kitchen+1.4",dur=0.3)
# s17: door open, cold spills out the front, more heat pours off the back
for k in range(3):
    anim(type="flow",part=f"spill{k+1}",at=f"w:open@s17_kitchen+{0.4+0.2*k:.1f}",colors=COLD,speed=0.5,count=16,size=0.012,shape="dot",trail=TR)
anim(type="glow",part="condenser",at="s:s17_kitchen",color="#ff6a1c",level=0.9,pulse=0.7)
anim(type="shimmer",part="condenser",at="s:s17_kitchen",height=0.9)

S=[]
def shot(id,look,dist,yaw,pitch,move,amount=None,fov=38,callouts=None,pill=None,drift=1,ease=None,to=None,spin=None,punch=None,fg=None,grade=None):
    c=dict(look=look,dist=dist,yaw=yaw,pitch=pitch,fov=fov,move=move)
    if amount is not None: c["amount"]=amount
    if ease: c["ease"]=ease
    if drift!=1: c["drift"]=drift
    if to: c["to"]=to
    if spin: c["spin"]=spin
    if punch: c["punch"]=punch
    s=dict(id=id,cam=c)
    if callouts: s["callouts"]=callouts
    if pill: s["pill"]=pill
    if fg: s["fg"]=fg
    if grade: s["grade"]=grade
    S.append(s)
def co(part,text,at,offset=None,side=None):
    d=dict(part=part,text=text,at=at)
    if offset: d["offset"]=offset
    if side: d["side"]=side
    return d
# foreground layers and grades: cold blue inside, warm orange where heat is dumped
SNOW=dict(kind="snow",count=60,size=0.035)
MOTES=dict(kind="motes",count=70,size=0.03)
EMBERS=dict(kind="embers",count=90,size=0.026)
COOL=dict(tint="#2f7bff",tintAmount=0.28,saturation=1.15,contrast=1.08)
ICE=dict(tint="#6fd0ff",tintAmount=0.36,saturation=1.1,contrast=1.1)
WARM=dict(tint="#ff7a2a",tintAmount=0.32,saturation=1.2,contrast=1.08)
def ramp(a,b): return dict(a,to=b)
# one shot per clock.json beat (17)
shot("s01_hook","carton",0.55,-8,14,"pull",2.2,fov=40,spin=16,pill=dict(text="How a fridge works",at=0.15),fg=MOTES,grade=COOL)
shot("s02_heat",[-0.04,1.0,-0.08],1.15,18,6,"to",to=dict(look=[-0.03,1.3,-0.2],dist=0.9,yaw=-14,pitch=-8),punch=0.25,spin=8,callouts=[co("carton","Milk","w:milk",offset=[0,0.06,0])],fg=MOTES,grade=ramp(COOL,dict(WARM,tintAmount=0.18)))
shot("s03_pipe","evaporator",1.1,16,-10,"push",0.45,fov=40,spin=-9,punch=0.3,callouts=[co("evaporator","Evaporator","w:pipe+0.2",offset=[0.12,-0.08,0.01])],fg=SNOW,grade=COOL)
shot("s04_boils","evaporator",0.78,-30,4,"orbit",62,fov=40,punch=0.25,fg=SNOW,grade=ICE)
shot("s05_colder",[0,1.4,-0.12],0.95,36,2,"orbit",-72,fov=40,callouts=[co("evaporator","Boils at −26 °C","w:minus",offset=[0.1,0.05,0.01]),co("shelf3","Freezer −18 °C","w:colder",offset=[0.15,0,0.1],side="right")],fg=SNOW,grade=ICE)
shot("s06_soak",[-0.04,1.05,-0.12],1.2,-20,8,"orbit",46,fov=40,punch=0.3,fg=SNOW,grade=COOL)
shot("s07_milk","carton",0.75,-14,12,"push",0.6,fov=40,spin=20,callouts=[co("carton","Heat leaving","w:warmth",offset=[0,0.06,0])],fg=SNOW,grade=ramp(dict(WARM,tintAmount=0.12),ICE))
shot("s08_gas",[0.087,1.0,-0.47],1.35,150,8,"to",to=dict(look=[0.1,0.5,-0.5],dist=1.15,yaw=128,pitch=18),punch=0.2,callouts=[co("suction","Warm gas","w:gas",offset=[0.087,1.0,-0.47])],fg=MOTES,grade=ramp(COOL,dict(WARM,tintAmount=0.15)))
shot("s09_squeeze","compressor",0.72,96,16,"push",0.42,spin=14,punch=0.2,callouts=[co("compressor","Compressor","w:pump",offset=[0,-0.05,0],side="left"),co("compressor","Piston","w:squeezes",offset=[0,0.07,0],side="right")],fg=EMBERS,grade=ramp(dict(WARM,tintAmount=0.15),WARM))
shot("s10_coils",[0,0.95,-0.42],2.5,146,10,"orbit",62,punch=0.25,callouts=[co("condenser","Condenser","w:coils",offset=[0.1,0.2,0])],fg=EMBERS,grade=WARM)
shot("s11_touch",[0.04,0.95,-0.45],1.25,212,8,"truck",0.12,fov=40,callouts=[co("condenser","Warm to touch","w:back+0.3",offset=[0.05,-0.1,0])],fg=EMBERS,grade=WARM)
shot("s12_leaving",[0,0.95,-0.25],2.7,84,18,"orbit",-46,spin=-4,callouts=[co("carton","Milk's heat","w:heat",offset=[0,0.06,0])],fg=EMBERS,grade=ramp(WARM,dict(WARM,tintAmount=0.4)))
shot("s13_liquid",[-0.3,1.6,-0.42],0.62,200,10,"orbit",-46,fov=40,punch=0.25,callouts=[co("liquid_line","Liquid again","w:liquid",offset=[-0.34,1.65,-0.42])],fg=MOTES,grade=ramp(dict(WARM,tintAmount=0.2),COOL))
shot("s14_valve","valve",0.42,206,16,"push",0.5,fov=40,spin=14,punch=0.3,callouts=[co("valve","Expansion valve","w:valve")],fg=SNOW,grade=COOL)
shot("s15_drop",[-0.25,1.68,-0.36],0.52,236,-14,"orbit",-56,fov=40,callouts=[co("liquid_line","Pressure drops","w:drops",offset=[-0.25,1.7,-0.32])],fg=SNOW,grade=ICE)
shot("s16_loop",[0,0.95,-0.25],3.0,106,24,"orbit",-82,punch=0.15,pill=dict(text="Refrigeration cycle",at=0.3),fg=MOTES,grade=COOL)
shot("s17_kitchen",[0.05,0.95,0.35],2.6,26,10,"orbit",52,fov=40,punch=0.2,fg=MOTES,grade=ramp(COOL,dict(WARM,tintAmount=0.42)))

scene=dict(version=1,fps=30,
  env=dict(preset="night",focus=[0,0.9,-0.1],rim=1.0),
  parts=P,anims=A,shots=S,
  captions=dict(y=1350,emphasis=["cold","heat","milk","pipe","liquid","minus","boils","boiling","colder","freezer","warmth","gas","pump","hot","hotter","coils","warm","leaving","valve","pressure","freezing","loop","warmer","door"]),
  sfx=[dict(at=0.0,kind="compressor",gain=0.5),dict(at="s:s09_squeeze",kind="compressor",gain=1.0),dict(at="s:s09_squeeze",kind="hum",gain=0.7),
       dict(at="w:hot@s09_squeeze",kind="zap",gain=0.5),dict(at="s:s10_coils",kind="compressor",gain=0.6),
       dict(at="w:valve",kind="hiss",gain=1.0),dict(at="w:drops",kind="hiss",gain=0.7),
       dict(at="s:s16_loop+0.6",kind="door_close",gain=1.0),dict(at="w:open@s17_kitchen-0.2",kind="door_open",gain=1.0),
       dict(at="w:freezing",kind="chime",gain=0.5)],
  audio=dict(autoSfx=True,sfxGainDb=-12),
  render=dict(pixelRatio=0.65,shadowMap=1024,antialias=True,softShadows=False,shadowMinSize=0.2))
scene["_note"]="plan: shots get durations, captions and narration from the episode via tools/episode_to_machine.py"
json.dump(scene,open(OUT,"w"),indent=1)
print("wrote",OUT,len(S),"shots",len(A),"anims")
