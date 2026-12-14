"""Infer signal-side intent from physical contacts, not a substring of a net name.

The observed vendor library supplies BI markers. Direction below is a local
statement about the wired source/sink, not a claim that these markers are IN
or OUT or that hardware or firmware execution has been measured.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from wish2care.audit.firmware_ast import parse_firmware
from wish2care.z3_architect import PCB_GPIO, gpio_to_symbol_pin, solve_family_architecture


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def _circuit(board):
    """frozenset of all other contacts -> controller role + independent evidence."""
    rules = {}
    def put(pins, mode, basis):
        key = frozenset(pins.split())
        need(key and key not in rules,"conflicting role rule")
        rules[key]=(mode,basis)
    def adc(hi, lo):
        put(hi+".2 "+lo+".1", "IN", "resistive divider midpoint")
    def led(ref):
        put(ref+".1","OUT","series resistor feeding local LED")
    def gate(fet, pull):
        put(fet+".1 "+pull+".1","OUT","N-channel gate with a pull resistor")
    def button(r,cap):
        put(r+".2 "+cap+".1 SW1.1 SW1.2","IN","debounced normally-open contact")
    def bus(chip):
        put(chip+".4","OUT","transceiver DI")
        put(chip+".1","IN","transceiver RO")
        put(chip+".2 "+chip+".3","OUT","transceiver RE/DE")
    def reserve(ref):
        put(ref+".1","RESERVED","pull-down only; no battery divider switch in the net")
    def twowire(q,r):
        for a in (q,r):
            put(a,"BI","open-drain bus, external endpoint plus pull-up")
    if board=="CareCore-Hub":
        adc("R5","R6")
        adc("R11","R12")
        for a,b in ((19,9),(20,10)):
            put(f"R{a}.2 C{b}.1","IN","CT filter output")
        for a,b,j in ((21,22,1),(23,24,2)):
            put(f"R{a}.2 R{b}.1 J6.{j}","IN","EOLR tap and terminal")
        twowire("J7.3 R25.2","J7.4 R26.2")
        bus("U4")
        gate("Q2","R27")
        gate("Q3","R28")
        led("R29")
        led("R30")
        reserve("R10")
        button("R9","C5")
    elif board=="CareSentinel-Wet":
        adc("R4","R5")
        put("R11.2 R12.1","IN","external radar logic divider, not a power rail")
        put("J4.2 R9.1","IN","water contact and bias")
        put("J3.1 R8.2","IN","dry-contact input with pull-up")
        twowire("U3.1 R6.2","U3.4 R7.2")
        gate("Q1","R10")
        led("R13")
        reserve("R3")
        button("R2","C4")
    elif board=="CarePager-Mate":
        adc("R5","R6")
        adc("R10","R11")
        bus("U3")
        gate("Q2","R13")
        gate("Q3","R14")
        for i in range(15,19):
            led("R"+str(i))
        reserve("R9")
        button("R8","C5")
    else:
        raise ValueError("unknown controller")
    return rules


def profile(board, pages, firmware, solved):
    rows = _circuit(board)
    by_ref, by_net, by_role = {},defaultdict(set),{}
    index=defaultdict(list)
    for sheet,s in pages.items():
        for r,v in s["devices"].items():
            need(r not in by_ref,"reused reference")
            by_ref[r]=v
        for ref,name in s["nets"].items():
            need(ref not in by_role,"repeated contact")
            by_net[name].add(ref)
            by_role[ref] = (name,sheet)
        for region in s["regions"]:
            contacts=sorted({s["pins"][p]["role"] for p in region["contacts"]})
            index[region["net"]].append((sheet,contacts,region["markers"]))
    chip,=[r for r,v in by_ref.items() if v["supplier"]=="C328062"]
    header=firmware/board.lower().replace("-","_")/"src/board_pins.h"
    macros={k[4:]:v for k,v in parse_firmware(header)["pin_macros"].items() if k.startswith("PIN_")}
    need(macros==PCB_GPIO[board]==solved["assignments"] and solved["status"]=="sat","pin table drift")
    by_signal={}
    for fn,gpio in macros.items():
        role=chip+"."+gpio_to_symbol_pin(gpio)
        need(by_role[role][0]==fn,"PCB / IR / firmware disagreement at "+role)
        contacts=frozenset(by_net[fn]-{role})
        need(contacts in rows, f"unrecognized source or sink on {role}: {sorted(contacts)}")
        mode,basis=rows.pop(contacts)
        by_signal[fn]=dict(gpio=gpio,controller=role,mode=mode,basis=basis,contacts=sorted(contacts))
    need(not rows,"incomplete contact coverage")
    extras={}
    for n,mode in ((34,"IN"),(35,"OUT")):
        contact=chip+"."+str(n)
        name=by_role[contact][0]
        other,=by_net[name]-{contact}
        need(by_ref[other.split(".")[0]]["supplier"]=="C146127" and
             other.endswith(".4" if n==34 else ".3"),"debug connector pin changed")
        extras[name]=dict(mode=mode,controller=contact,basis="module UART0 and debug header")
    for ref,v in by_ref.items():
        if v["supplier"]!="C8963":
            continue
        for n in (6,7):
            contact=ref+"."+str(n)
            name=by_role[contact][0]
            rest=by_net[name]-{contact}
            need(len(rest)==2 and {by_ref[q.split(".")[0]]["supplier"] for q in rest}
                 == {"C146126","C22787"}, "differential bus termination or header")
            extras[name]=dict(mode="BI",controller=contact,basis="transceiver line, 120 ohm termination, field header")
    detail=[]
    native=Counter()
    for net,islands in sorted(index.items()):
        cross=len({s for s,_,_ in islands})>1
        for s,contacts,markers in islands:
            for uid in markers:
                marker=pages[s]["ports"][uid]
                actual=marker["direction"]
                native[actual]+=1
                known=by_signal.get(net) or extras.get(net)
                if actual=="FLAG":
                    intended="GLOBAL_FLAG"
                elif not known:
                    intended="LOCAL_OR_UNCLASSIFIED"
                elif known["mode"] in ("BI","RESERVED"):
                    intended=known["mode"]
                elif known["controller"] in contacts:
                    intended=known["mode"] if len(contacts)==1 else "DIRECT_LOCAL"
                else:
                    intended={"IN":"OUT","OUT":"IN"}[known["mode"]]
                detail.append(dict(net=net,page=s,marker=uid,contacts=contacts,across_pages=cross,
                                   observed=actual,intent=intended,
                                   directional_symbol_confirmed=(actual==intended) if intended in ("IN","OUT") else None))
    return dict(header_sha256=sha256(header.read_bytes()).hexdigest(),controller=chip,
                gpio=by_signal,auxiliary=extras,markers=detail,native_kinds=dict(native),
                unresolved_directional_symbols=sum(row["directional_symbol_confirmed"] is False for row in detail))


def direction_report(graph: dict, firmware_root: Path):
    solved=solve_family_architecture()
    result={board:profile(board,s["pages"],firmware_root,solved[board]) for board,s in graph["boards"].items()}
    need(sum(len(row["gpio"]) for row in result.values())==40,"missing board function")
    return result
