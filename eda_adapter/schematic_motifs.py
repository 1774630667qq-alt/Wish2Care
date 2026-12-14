"""CareMesh-Pro §5.2: orthogonal page-local presentations of the existing nets.

Only a drawing compiler. No maker, role, NC status or package-side net change.
Angles are in each installed, observed symbol's own coordinates, not PCB
coordinates: here a left-to-right R or C requires 270 to put pin 1 above 2.
"""
from __future__ import annotations

from eda_adapter.schematic_drawing import Drawing, require


def tee(d, upper, lower, reach=50):
    """Connect the two actual adjoining pins; draw a true horizontal T tap."""
    a, b = upper+".2", lower+".1"
    x,y = d.xy[a]
    u,v = d.xy[b]
    require(x==u and y>v, "divider pin order")
    m = 5*((y+v)//10)
    signal = d.path(a,(x,m),b)
    d.path((x,m),(x+reach,m),net=signal)
    d.mark(signal,(x+reach,m))
    d.summary.append(("A",signal,a,b,(x,m),reach))


def vertical(d, upper, lower, x, y, gap=55):
    d.part(upper,x,y+gap,270)
    d.part(lower,x,y-gap,270)
    d.leg(upper+".1",(x,y+gap+40))
    d.leg(lower+".2",(x,y-gap-40))
    tee(d,upper,lower)


def bypass(d, a, b, top, bottom=None):
    for suffix, level in [(".1",top),(".2",bottom)]:
        if level is None:
            continue
        x,u = d.xy[a+suffix]
        v,r = d.xy[b+suffix]
        name=d.path(a+suffix,(x,level),(v,level),b+suffix)
        d.mark(name,(x,level))
        d.mark(name,(v,level))
        d.summary.append(("B",name,a,b,level))


def vref(d):
    # Divider also feeds the reference capacitor and two signal-side tap stubs.
    n = d.path("R14.2",(325,600),"R15.1")
    d.path("C7.1",(435,600),(325,600))
    d.path("J5.1",(270,625),(270,600),(325,600))
    d.path("R16.2",(625,615),(625,675),(455,675),(455,600),(435,600))
    d.path((455,600),(480,600),net=n)
    d.mark(n,(480,600))
    d.summary.append(("A",n,"R14.2","R15.1",(325,600),155))


def low_side(d, fet, pull, load, diode, x, y, *, second_low, second_gate,
             second_power, second_ground):
    """Drain → load negative + clamp anode, never the LED resistor or ground."""
    d.part(fet,x-10,y)
    d.part(pull,x-80,y-40,270)
    d.part(diode,x+90,y+105,270)
    if load.startswith("BZ"):
        d.part(load,x+25,y+115,180)
    else:
        d.part(load,x+35,y+110)
    gate = d.path(fet+".1",(x-80,y),(x-120,y))
    d.path(pull+".1",(x-80,y))
    d.mark(gate,(x-120,y),180)
    if second_gate:
        d.path((x-50,y),(x-50,y-10),net=gate)
        d.mark(gate,(x-50,y-10),270)
    gnd = d.path(fet+".2",(x,y-80),(x-80,y-80),pull+".2")
    d.mark(gnd,(x,y-80))
    if second_ground:
        d.mark(gnd,(x-80,y-80))
    u,v = d.xy[load+".1"]
    power = d.path(load+".1",(x-15,v),(x-15,y+150),(x+90,y+150),diode+".1")
    require(power=="3V3" and gnd=="GND", "switch supply changed")
    d.mark(power,(x-15,y+150))
    if second_power:
        d.mark(power,(x+90,y+150))
    u,v = d.xy[load+".2"]
    low = d.path(load+".2",(x,v),(x,y+60),fet+".3")
    d.path(diode+".2",(x+90,y+60),(x,y+60))
    d.path((x,y+60),(x-25,y+60),net=low)
    d.mark(low,(x-25,y+60),180)
    if second_low:
        d.path((x+90,y+60),(x+110,y+60),net=low)
        d.mark(low,(x+110,y+60))
    d.summary.append(("C",gate,low,fet,pull,load,diode))


def led(d, r, lamp, x, y, pitch=105):
    d.part(r,x,y)
    # The red device uses the opposite library zero relative to the others.
    sku=d.page["devices"][lamp]["supplier"]
    require(sku in {"C2286","C72043","C72038","C2290"},"unknown LED orientation")
    d.part(lamp,x+pitch,y+5,180 if sku=="C2286" else 0)
    d.leg(r+".1",(x-40,y),angle=180)
    require(d.xy[lamp+".1"]==(x+pitch-20,y),"anode not on left")
    mid=x+pitch//10*5
    anode=d.path(r+".2",(mid,y),lamp+".1")
    d.path((mid,y),(mid,y+15),net=anode)
    d.mark(anode,(mid,y+15),90)
    d.leg(lamp+".2",(x+pitch+40,y),(x+pitch+40,y-25))
    d.summary.append(("D",r,lamp,anode))


def button(d, r, cap, x, y, *, second_ground=False, drop=0):
    d.part(r,x,y+65,270)
    d.part(cap,x,y-40,270)
    center=x+(70 if drop else 100)
    d.part("SW1",center,y-35)
    d.leg(r+".1",(x,y+105))
    n=d.path(r+".2",(x,y),cap+".1")
    d.path((x,y),(center-40,y),(center+40,y),(center+65,y),net=n)
    d.path("SW1.1",(center-40,y-25),(center-40,y))
    d.path("SW1.2",(center+40,y-25),(center+40,y))
    if drop:
        d.path((center+65,y),(center+65,y-drop),net=n)
    d.mark(n,(center+65,y-drop))
    g=d.path(cap+".2",(x,y-80),(center-40,y-80),(center+40,y-80))
    d.path("SW1.3",(center-40,y-55),(center-40,y-80))
    d.path("SW1.4",(center+40,y-55),(center+40,y-80))
    d.mark(g,(x,y-80))
    if second_ground:
        d.mark(g,(center+40,y-80))
    d.summary.append(("E",n,r,cap,"SW1"))


def fan(d, mcu, x, y, *, pager=False):
    """Rotate the 32U so the library's 10-unit rows are on opposite sides."""
    require(d.page["devices"][mcu]["supplier"]=="C328062","unbound MCU")
    d.part(mcu,x,y,90)
    p=lambda n:f"{mcu}.{n}"
    g=d.path(p(1),(x-75,y+65),(x-75,y+140),(x,y+140),
             (x+75,y+140),(x+75,y+80),(x+75,y+65),p(38))
    d.path(p(39),(x+75,y+80))
    d.mark(g,(x,y+140))
    d.leg(p(15),(x-45,y-120),(x-65,y-120),(x-65,y-130))
    d.leg(p(2),(x-85,y+55),(x-85,y+110))
    lanes={}
    for side in (-1,1):
        roles=sorted([q for q in d.net if q.startswith(mcu+".") and
                      d.net[q] not in ("GND","3V3") and d.xy[q][0]==x+side*65],
                     key=lambda q:d.xy[q][1])
        for i,role in enumerate(roles):
            line=y+20*i-10*(len(roles)-1)
            u,v=d.xy[role]
            bend=x+side*(95+5*min(i,len(roles)-1-i))
            end=x+side*155
            if pager and role==p(28):
                require(d.net[role]==d.net["U3.1"]=="RS485_RX","receiver")
                w=d.path(role,(bend,v),(bend,line),(end-20,line),(end,line))
                d.path((end-20,line),(end-20,line-10),(770,line-10),(770,390),"U3.1")
                d.mark(w,(end,line))
            else:
                d.leg(role,(bend,v),(bend,line),(end,line),angle=180 if side<0 else 0)
            lanes[role]=[side,line]
    if p(16) in d.net:
        d.leg(p(16),(x-35,y-155),(x-155,y-155),angle=180)
        lanes[p(16)]=[-1,y-155]
    d.summary.append(("F",mcu,[x,y],lanes))


def debug(d, j, x, y):
    d.part(j,x,y)
    require(d.xy[j+".1"]==(x-30,y+15),"debug orientation")
    d.leg(j+".1",(x-55,y+15),(x-55,y+45))
    d.leg(j+".2",(x-90,y+5))
    d.leg(j+".3",(x-75,y-5),(x-75,y-20),(x-115,y-20),angle=180)
    d.leg(j+".4",(x-60,y-15),(x-60,y-45),(x-115,y-45),angle=180)


def reserve(d, r, x, y):
    d.part(r,x,y,270)
    if r=="R10":
        d.leg(r+".1",(x,y+35),angle=90)
    else:
        d.leg(r+".1",(x,y+35),(x+30,y+35))
    d.leg(r+".2",(x,y-35))



def ldo_input(d, x, y, battery=False):
    # Keep EN and VIN directly common, with a real central GND escape.
    v=d.path("U1.1",(x-20,y+10),(x-20,y+35),(x-90,y+35),
             (x-90,y-45),(x-20,y-45),(x-20,y-10),"U1.3")
    d.mark(v,(x-20,y+35))
    d.leg("U1.2",(x-55,y),(x-55,y-5))
    if battery:
        d.path("J1.1",(115,635),(115,705),(x-90,705),(x-90,y+35))


def transceiver(d):
    d.part("U4",225,635)
    d.part("C6",405,635,270)
    d.part("J4",550,620)
    d.part("R13",670,620,270)
    d.leg("U4.1",(170,650),(170,680),(145,680),angle=180)
    d.leg("U4.4",(170,620),(170,590),(145,590),angle=180)
    n=d.path("U4.2",(165,640),(165,635),(165,630),"U4.3")
    d.path((165,635),(145,635),net=n)
    d.mark(n,(145,635),180)
    v=d.path("U4.8",(280,650),(280,680),(405,680),"C6.1")
    d.mark(v,(280,680))
    g=d.path("U4.5",(280,620),(280,585),(405,585),"C6.2")
    d.mark(g,(280,585))
    d.leg("U4.6",(310,630),(310,615),(330,615))
    d.leg("U4.7",(300,640),(300,655),(320,655))
    a=d.path("J4.1",(490,630),(490,680),(670,680),"R13.1")
    d.mark(a,(490,680),180)
    b=d.path("J4.2",(465,620),(465,555),(670,555),"R13.2")
    d.mark(b,(465,555),180)
    d.mark(b,(670,555))
    d.leg("J4.3",(500,610),(500,595))
    d.summary.append(("B",v,"U4.8","C6.1",680))


def i2c(d):
    d.part("J7",850,630)
    d.part("R25",945,630,270)
    d.part("R26",1035,630,270)
    v=d.path("J7.1",(800,645),(800,695),(945,695),(1035,695),"R26.1")
    d.path("R25.1",(945,695))
    d.mark(v,(800,695))
    d.mark(v,(1035,695))
    d.leg("J7.2",(755,635),(755,625))
    d.leg("J7.3",(785,625),(785,600),(750,600),angle=180)
    d.leg("R25.2",(945,585),(915,585),angle=180)
    n=d.path("J7.4",(800,615),(800,555),(1035,555),"R26.2")
    d.mark(n,(800,555),180)


def pager_cap(d):
    high=d.path("U3.8",(890,390),(890,420),(990,420),"C6.1")
    d.mark(high,(890,420))
    low=d.path("U3.5",(890,360),(890,320),(990,320),"C6.2")
    d.mark(low,(890,320))
    d.summary.append(("B",high,"U3.8","C6.1",420))



def usb(d):
    # The four shell tabs have the same printed pin number. Locate and retain
    # all four physical sites rather than indexing one ambiguous string.
    x,y=d.page["devices"]["J1"]["xy"]
    tabs={p["xy"] for p in d.page["pins"].values() if p["role"]=="J1.0"}
    require(tabs=={(x+i,y+j) for i in (-5,5) for j in (-85,85)} and
            d.net["J1.0"]==d.net["J1.A12"]==d.net["J1.A1"]=="GND", "shield mismatch")
    g=d.path("J1.A12",(x+65,645),(x+65,690),(x+5,690),(x-5,690),(105,690),
             (105,490),(x-5,490),(x+5,490),(x+65,490),(x+65,535),"J1.A1")
    for i,j in sorted(tabs):
        d.path((i,j),(i,690 if j>y else 490),net=g)
    d.handled.add("J1.0")
    d.path((x-5,490),(x-5,480),net=g)
    d.mark(g,(x-5,480))
    d.leg("J1.B5",(125,605),angle=270)
    d.leg("J1.A5",(265,575))
    d.leg("J1.A4",(250,565),(250,550),(280,550))
    d.leg("J1.A9",(275,615),(275,630))


def ct(d):
    # Closed follower and independent feedback path; no spurious HI/SENSE crossing.
    high=d.path("U5.1",(675,625),(675,615),"U5.2")
    d.path("R19.1",(630,430),(630,615),(675,615))
    d.path((675,625),(675,645),net=high)
    d.mark(high,(675,645),90)
    d.leg("U5.3",(680,605),angle=180)
    d.leg("U5.4",(675,595),(675,575))
    d.leg("U5.5",(825,595))
    fb=d.path("U5.6",(880,605),(880,560),(880,520),(945,520),"R18.1")
    d.path("R17.2",(1025,630),(1025,575),(945,575),(945,520))
    d.mark(fb,(880,560),180)
    d.leg("U5.7",(825,615))
    d.leg("R17.1",(945,630),(945,680))
    v=d.path("U5.8",(810,625),(810,665),(900,665),"C8.1")
    d.mark(v,(810,665))
    d.summary.append(("B",v,"U5.8","C8.1",665))


def sht(d):
    require(d.net["U3.2"]=="GND" and "U3.3" not in d.net and "U3.6" not in d.net,
            "SHT30 address or NC contract changed")
    d.leg("U3.1",(180,625),(180,665),(150,665),angle=180)
    d.leg("U3.2",(145,615))
    d.leg("U3.4",(180,595),(180,555),(150,555),angle=180)
    g=d.path("U3.8",(345,615),(345,605),"U3.7")
    d.path("C5.2",(445,590),(390,590),(390,605),(345,605))
    d.mark(g,(390,590))
    v=d.path("U3.5",(345,585),(345,535),(485,535),(485,690),(445,690),"C5.1")
    d.path("R6.1",(555,690),(485,690))
    d.path("R7.1",(665,690),(555,690))
    d.mark(v,(445,690))
    d.mark(v,(665,690))
    d.summary.append(("B",v,"U3.5","C5.1",690))


def plan(file):
    d = Drawing(file)
    page=file.stem
    if page=="P1_Power_ZeroReset_UPS":
        usb(d)
        tee(d,"R5","R6")
        d.leg("R6.2",(175,270))
        d.part("C2",880,425,270)
        bypass(d,"C1","C2",460)
        g=d.path("C3.2",(975,265),(940,265),(940,390),"C1.2")
        d.path("C2.2",(880,390),(940,390))
        d.mark(g,(880,390))
    elif page=="P2_ESP32_Core_Debug":
        fan(d,"U3",550,500)
        button(d,"R9","C5",855,585)
        debug(d,"J3",1020,345)
        vertical(d,"R11","R12",145,370)
        reserve(d,"R10",270,320)
        d.leg("C4.2",(225,440))
    elif page=="P3_DualRange_CT_And_EOLR_AFE":
        vref(d)
        ct(d)
        tee(d,"R21","R22")
        tee(d,"R23","R24")
        n=d.path("R22.2",(315,275),(400,275),(480,275),"R24.2")
        d.path((400,275),(400,270),net=n)
        d.mark(n,(400,270))
    elif page=="P4_RS485_I2C_Actuators":
        transceiver(d)
        i2c(d)
        low_side(d,"Q2","R27","BZ1","D3",265,350,
                 second_low=True,second_gate=False,second_power=True,second_ground=True)
        low_side(d,"Q3","R28","J8","D4",610,350,
                 second_low=True,second_gate=True,second_power=False,second_ground=False)
        led(d,"R29","LED1",885,440)
        led(d,"R30","LED2",885,315)
    elif page=="P1_Battery_LDO_ESP32":
        ldo_input(d,280,630,battery=True)
        fan(d,"U2",560,420)
        button(d,"R2","C4",125,395,drop=70)
        debug(d,"J2",1025,380)
        vertical(d,"R4","R5",850,410)
        vertical(d,"R1","C3",715,630,gap=40)
        reserve(d,"R3",270,535)
        g=d.path("C1.2",(480,590),(580,590),"C2.2")
        d.mark(g,(480,590))
        led(d,"R13","LED1",885,625)
    elif page=="P2_SHT30_Water_Door_Radar":
        # High side is RADAR_OUT, not a supply flag. Do not rewire it to VBAT.
        tee(d,"R11","R12")
        d.leg("R12.2",(620,270))
        sht(d)
    elif page=="P1_USB_UPS_LDO":
        usb(d)
        tee(d,"R5","R6")
        ldo_input(d,320,365)
        tee(d,"R10","R11")
        d.leg("R11.2",(935,270))
    elif page=="P2_ESP32_RS485":
        fan(d,"U2",520,500,pager=True)
        debug(d,"J3",965,635)
        pager_cap(d)
    elif page=="P3_Warble_Vib_QuadLED_ACK":
        button(d,"R8","C5",135,600)
        low_side(d,"Q2","R13","BZ1","D2",565,550,
                 second_low=False,second_gate=True,second_power=False,second_ground=True)
        low_side(d,"Q3","R14","J5","D3",910,550,
                 second_low=True,second_gate=False,second_power=True,second_ground=False)
        for i,(x,y) in enumerate(((220,390),(220,300),(700,390),(700,300)),1):
            led(d,f"R{i+14}",f"LED{i}",x,y,pitch=220)
    else:
        raise ValueError("unrecognized page")
    return d


def render(file):
    return plan(file).append()
