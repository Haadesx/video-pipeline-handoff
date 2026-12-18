#!/usr/bin/env python3
"""Writes src/data/machine-fridge.json, the MachineFilm sample ("How a refrigerator
keeps food cold"). Placeholder caption lines until narration exists.
usage: python3 tools/make_machine_fridge.py [OUT.json]"""
import json, os, sys
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "src", "data", "machine-fridge.json")
P=[]
def part(**k): P.append(k)
# --- fridge body
part(id="cabinet",type="cabinet",pos=[0,0.93,0],size=[0.75,1.8,0.7],wall=0.05,material="enamel",color="#bcd8e4")
part(id="liner",type="cabinet",pos=[0,0.93,0.012],size=[0.64,1.68,0.6],wall=0.012,material="white_plastic",color="#dfe9ee")
part(id="door",type="door",pos=[0,0.93,0.386],size=[0.75,1.8,0.07],hinge="left",swing=110,bins=3,material="enamel",color="#bcd8e4")
part(id="lamp",type="lamp",pos=[0,1.70,0.12],radius=0.022,intensity=0.8)
for i,y in enumerate([0.52,0.92,1.27]):
    part(id=f"shelf{i+1}",type="shelf",pos=[0,y,0.02],size=[0.62,0.01,0.56])
part(id="apple1",type="apple",pos=[-0.2,0.57,0.06],radius=0.045)
part(id="apple2",type="apple",pos=[-0.1,0.57,0.14],radius=0.043,color="#7cb342")
part(id="apple3",type="apple",pos=[-0.16,0.57,-0.06],radius=0.045)
part(id="carton",type="carton",pos=[0.16,0.625,-0.04],size=[0.08,0.21,0.08])
part(id="bottle",type="bottle",pos=[-0.18,1.055,-0.02],radius=0.036,height=0.26)
part(id="cheese",type="box",pos=[0.12,0.96,0.06],size=[0.16,0.07,0.11],material="food",color="#f2c94c",bevel=0.012)
part(id="jar",type="can",pos=[0.14,1.33,-0.04],radius=0.042,height=0.11,material="food",color="#d94f3d")
# --- evaporator inside (top back)
part(id="evap_plate",type="box",pos=[0,1.52,-0.295],size=[0.56,0.36,0.012],material="brushed_steel",bevel=0.004)
part(id="evaporator",type="condenser",pos=[0,1.52,-0.27],size=[0.5,0.3,0.02],rows=6,radius=0.006,material="brushed_steel")
# --- back of the fridge
part(id="condenser",type="condenser",pos=[0,1.0,-0.42],size=[0.6,1.2,0.03],rows=12,radius=0.0065)
part(id="compressor",type="compressor",pos=[0.12,0.17,-0.52],radius=0.11,height=0.25)
part(id="fan",type="fan",pos=[-0.23,0.2,-0.55],rot=[0,-90,0],radius=0.085,blades=5,material="black_plastic",color="#4a5260")
part(id="fan_motor",type="cylinder",pos=[-0.19,0.2,-0.55],radius=0.032,length=0.05,axis="x",material="painted_metal",color="#30343a")
part(id="discharge",type="tube",points=[[0.1585,0.30,-0.52],[0.1585,0.36,-0.52],[-0.36,0.36,-0.52],[-0.36,0.40,-0.42],[-0.30,0.40,-0.42]],radius=0.006,bend=0.03)
part(id="liquid_line",type="tube",points=[[-0.30,1.60,-0.42],[-0.34,1.60,-0.42],[-0.34,1.70,-0.42],[-0.25,1.70,-0.42],[-0.25,1.70,-0.30],[-0.25,1.67,-0.27]],radius=0.005,bend=0.025)
part(id="valve",type="valve",pos=[-0.29,1.70,-0.42],radius=0.016,axis="x")
part(id="suction",type="tube",points=[[-0.25,1.37,-0.27],[-0.25,1.30,-0.31],[-0.25,1.30,-0.47],[0.087,1.30,-0.47],[0.087,0.40,-0.47],[0.087,0.30,-0.50]],radius=0.0075,bend=0.04)
# --- cold air paths inside (invisible, carry arrow flows)
part(id="air_left",type="path",points=[[-0.18,1.38,-0.2],[-0.18,1.2,-0.05],[-0.18,1.02,0.12],[-0.18,0.98,0.22]],bend=0.1)
part(id="air_right",type="path",points=[[0.05,1.38,-0.2],[0.05,1.15,-0.04],[0.05,0.64,0.12],[0.05,0.58,0.24]],bend=0.12)
part(id="air_low",type="path",points=[[-0.25,0.9,-0.22],[-0.25,0.72,-0.05],[-0.25,0.62,0.2]],bend=0.1)
# --- a person for scale
part(id="person",type="figure",pos=[1.45,0.98,0.75],rot=[0,-125,0],height=1.75,pose="stand",color="#d8d2c8")

HOT=["#ff4a1c","#ff8a2a"]
A=[]
A.append(dict(type="open",part="door",at=3.5,dur=1.3))
A.append(dict(type="glow",part="lamp",at=3.7,out=49.7,level=1.0))
A.append(dict(type="close",part="door",at=49.3,dur=1.2))
A.append(dict(type="pump",part="compressor",at=0,rate=2.6))
A.append(dict(type="spin",part="fan",at=0,axis="z",rps=1.6))
A.append(dict(type="flow",part="air_left",at=6.0,out=46.0,colors=["#bff1ff","#7fe0ff"],speed=0.3,count=12,size=0.007,shape="dash"))
A.append(dict(type="flow",part="air_right",at=6.3,out=46.0,colors=["#bff1ff","#7fe0ff"],speed=0.3,count=16,size=0.007,shape="dash"))
A.append(dict(type="flow",part="air_low",at=6.6,out=46.0,colors=["#bff1ff","#7fe0ff"],speed=0.27,count=10,size=0.007,shape="dash"))
inside=["cabinet","liner","door","shelf1","shelf2","shelf3","apple1","apple2","apple3","carton","bottle","cheese","jar","evap_plate","evaporator"]
A.append(dict(type="section",parts=inside,axis="x",side="+",from_=0.55,to=0.0,at=10.0,dur=1.8,out=12.9,cap="#f0a23a"))
A.append(dict(type="section",parts=["compressor"],axis="x",side="+",from_=0.3,to=0.12,at=13.3,dur=1.2,out=46.0,cap="#e8603c"))
A.append(dict(type="flow",part="discharge",at=13.0,colors=["#ff3d1a","#ff6a1a"],speed=0.3))
A.append(dict(type="flow",part="condenser",at=13.0,colors=["#ff5a1c","#ff9a2e","#ffc24d","#ffd98a"],speed=0.35,count=70))
A.append(dict(type="flow",part="liquid_line",at=13.0,colors=["#ffc65a","#ffd98a","#41d2ff","#7fe8ff"],stops=[0,0.45,0.55,1],speed=0.22,count=12))
A.append(dict(type="flow",part="evaporator",at=13.0,colors=["#6fe3ff","#38b6ff","#2c8cff"],speed=0.28,count=30,reverse=True))
A.append(dict(type="flow",part="suction",at=13.0,colors=["#4aa8ff","#7cc4ff","#a8d6ff"],speed=0.32,count=40))
A.append(dict(type="glow",part="discharge",at=16.3,out=21.0,color="#ff5a1c",level=0.9,pulse=1.2))
A.append(dict(type="glow",part="condenser",at=19.4,out=27.5,color="#ff6a1c",level=0.75,pulse=0.7))
A.append(dict(type="shimmer",part="condenser",at=19.2,out=31.5,height=0.45))
A.append(dict(type="shimmer",part="condenser",at=52.6,height=0.45))
A.append(dict(type="glow",part="condenser",at=52.8,color="#ff6a1c",level=0.6,pulse=0.7))
A.append(dict(type="frost",part="evap_plate",at=33.5,dur=5.5))
A.append(dict(type="frost",part="evaporator",at=34.0,dur=5.0))
A.append(dict(type="glow",part="evap_plate",at=35.2,out=39.0,color="#5fd8ff",level=0.35))
for a in A:
    if "from_" in a: a["from"]=a.pop("from_")

S=[]
def shot(id,dur,look,dist,yaw,pitch,move,amount=None,fov=38,callouts=None,pill=None,drift=1,beat=None,ease=None):
    c=dict(look=look,dist=dist,yaw=yaw,pitch=pitch,fov=fov,move=move)
    if amount is not None: c["amount"]=amount
    if ease: c["ease"]=ease
    if drift!=1: c["drift"]=drift
    s=dict(id=id,duration=dur,cam=c)
    if beat: s["beat"]=beat
    if callouts: s["callouts"]=callouts
    if pill: s["pill"]=pill
    S.append(s)
shot("s01_hook",3.2,[0,0.95,0],5.2,30,8,"push",0.2,fov=42,pill=dict(text="How a fridge works",at=0.2,out=3.0))
shot("s02_door",3.2,[0,1.0,0.1],2.3,24,6,"orbit",-24)
shot("s03_inside",3.2,[0,0.95,0],1.1,16,-6,"push",0.33,fov=42)
shot("s04_cut",3.4,[0,0.95,-0.05],3.1,68,14,"orbit",32,callouts=[dict(part="cabinet",offset=[0.0,0.875,-0.15],text="Insulated wall",at=1.9)])
shot("s05_compressor",3.2,"compressor",0.75,70,16,"push",0.32,callouts=[dict(part="compressor",offset=[0.0,-0.05,0.0],text="Compressor",at=0.7,side="left"),dict(part="compressor",offset=[0.0,0.07,0.0],text="Piston",at=1.4,side="right")],pill=dict(text="Jacob Perkins · 1834",at=0.15))
shot("s06_hotgas",3.0,[-0.1,0.42,-0.5],1.0,140,12,"rise",0.25,callouts=[dict(part="discharge",offset=[-0.1,0.36,-0.52],text="Hot gas",at=0.6)])
shot("s07_condenser",3.4,[0,1.0,-0.42],2.1,166,6,"orbit",32,callouts=[dict(part="condenser",offset=[0.1,0.2,0],text="Condenser",at=0.8)])
shot("s08_coils",3.0,[0.1,0.85,-0.42],0.55,200,4,"truck",0.28,fov=40)
shot("s09_fan",3.0,"fan",0.5,-105,14,"orbit",32,fov=40,callouts=[dict(part="fan",text="Fan",at=0.6)])
shot("s10_valve",3.2,"valve",0.4,200,16,"push",0.35,fov=40,callouts=[dict(part="valve",text="Expansion valve",at=0.7)])
shot("s11_drop",3.2,[-0.25,1.68,-0.36],0.5,232,-14,"orbit",-34,fov=40)
shot("s12_evap",3.6,"evap_plate",0.95,8,-12,"push",0.32,fov=42,callouts=[dict(part="evap_plate",offset=[0.12,-0.08,0.01],text="Evaporator",at=0.8)])
shot("s13_air",3.4,[-0.1,0.78,0.05],0.85,36,18,"crane",-14,fov=42,callouts=[dict(part="air_right",offset=[0.05,1.0,0.0],text="Cold air",at=0.9)])
shot("s14_loop",3.6,[0,0.95,-0.3],2.9,140,26,"orbit",55)
shot("s15_heatpump",3.4,[0,0.9,0],3.6,-28,34,"orbit",-36,pill=dict(text="Vapour-compression cycle",at=0.3))
shot("s16_close",3.6,[0,1.0,0],3.9,18,7,"push",0.18,fov=40)
shot("s17_warm",3.0,[0,0.95,-0.25],3.2,122,12,"orbit",40)
t=0
for s in S: t+=s["duration"]

lines=[(0.3,"Your fridge doesn't make cold.","cold"),(3.4,"It moves heat out.","heat"),(6.6,"Out of your food, and out of the box.","food"),(9.8,"Let's cut one open.","open"),
(13.2,"It all starts at the compressor.","compressor"),(16.4,"It squeezes refrigerant gas until it's hot.","hot"),(19.4,"The coils on the back dump that heat","coils"),(22.8,"into your kitchen.","kitchen"),
(25.8,"A fan helps carry it away.","fan"),(28.8,"Then the liquid squeezes through a tiny valve.","valve"),(32.0,"Pressure drops, and it turns freezing cold.","freezing"),(35.2,"Inside, the evaporator soaks up heat.","evaporator"),
(38.8,"Cold air sinks over your food.","sinks"),(42.2,"Round and round, the same gas, forever.","forever"),(45.8,"So a fridge is really a heat pump,","pump"),(49.2,"moving heat out of a closed box.","box"),(52.8,"That's why the back feels warm.","warm")]
scene=dict(version=1,title="How a refrigerator keeps food cold",fps=30,
  env=dict(preset="kitchen",focus=[0,0.9,-0.1]),
  parts=P,anims=A,shots=S,
  captions=dict(lines=[dict(at=a,text=b,key=c) for a,b,c in lines],y=1350),
  sfx=[dict(at=3.5,kind="tick"),dict(at=13.2,kind="hum",gain=0.7),dict(at=28.9,kind="zap",gain=0.6),dict(at=49.9,kind="thud",gain=0.8)],
  audio=dict(autoSfx=True,sfxGainDb=-10),
  render=dict(pixelRatio=0.75,shadowMap=1024,antialias=True))
scene["_placeholder"]="captions are placeholder script lines (no narration yet); total %.1f s"%t
json.dump(scene,open(OUT,"w"),indent=1)
print(t,len(S))
