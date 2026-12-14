"""Read-only EasyEDA library evidence for CAD-Q2 and exact-SKU BOM checks."""
from __future__ import annotations

from collections.abc import Iterable
from contextlib import closing
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3

DEFAULT_ELIB = Path("E:/lceda-pro/resources/app/assets/db/lceda-std.elib")
XH_LEGACY = {"C146125": 2, "C146126": 3, "C146127": 4}
XH_250 = {"C64520": 2, "C161860": 3, "C161861": 4}
_MIL_MM = 0.0254
_TOLERANCE_MM = 0.01
_ROLES = {
    "C82227": ("SDA", "GND", "NC", "NC", "VDD", "SCL", "EP"),
    "C77361": ("SDA", "ADDR", "ALERT", "SCL", "VDD", "nRESET", "R", "VSS", "EPAD"),
    "C485517": ("IN", "GND", "EN", "NC", "OUT"),
    "C82942": ("VIN", "VSS", "CE", "NC", "VOUT"),
    "C255316": ("+", "-", "3", "4"),
    "C255327": ("+", "-"),
}

# The elib carries the SMT class but no prices. These 2026-12-14 observations
# are keyed by SKU *and* MPN. Mainland product JSON-LD has one advertised CNY
# offer, with no quantity break implied. JLCPCB assembly tiers are separate USD
# prices (units of 0.0001 USD). The two hashes cover the UTF-8 JSON-LD script
# body and the decoded JLCPCB prices array respectively, before reformatting.
# MPN, mainland product ID, CNY, minBuyNumber, InStock, hash, tiers, hash.
_OFFERS = {
    "C82227": ("HDC1080DMBR", 83384, "12", 1, False,
        "8a6ed6c16cb33a8c7ade6c110568f5a1f7724f8c76c115a94c4fa0ed1278787e",
        ((1, 29361), (10, 25832), (30, 23348), (100, 21077), (500, 20032), (1000, 19607)),
        "80f19adfc6a5eccee348c0dcaf07cdbc514bc5588b7887f63fe0426d7be567c9"),
    "C77361": ("SHT30-DIS-B2.5KS", 78489, "10.14", 1, True,
        "adb1816188d31bb673f4c440433b1e85fa6e1fc5254dd7f14c43b39bcf613361",
        ((1, 28038), (10, 23757), (30, 21094), (100, 18349), (500, 17107), (1000, 16568)),
        "0c8f88bd1899e0b72d6214d084286c741af030c14b152d6b6444460d4859857d"),
    "C485517": ("TLV75733PDBVR", 493903, "0.64", 1, True,
        "edd6a4626bd16ca270e4985d306e484c5556cf3a62b4a5870a9493ce6f125bc3",
        ((1, 2038), (50, 1569), (150, 1340), (500, 1136), (3000, 1080), (6000, 1046)),
        "4c62c1ad84580c08a472f6c6677873b89af376a3b7400dcc804da7284272929a"),
    "C82942": ("ME6211C33M5G-N", 84106, "0.1723", 1, True,
        "f4a0656c38f84a3adb1fb8120fac09966bd2aa840de5da5a33c0751f7c24209a",
        ((1, 540), (100, 422), (300, 362), (3000, 311), (6000, 295), (9000, 282)),
        "02ad13e537b1f52630160064fdb5e61c2bce899c9b1048bf96119dfced96a3f2"),
    "C255316": ("GSC8530YA-16R2700", 249268, "1.557", 1, True,
        "427b921e830465015ed630960f62fc1dac6e8ba32b6ecdcd1469bc75d7f96d3a",
        ((1, 4281), (50, 3541), (150, 3222), (1000, 2827), (2000, 2651), (5000, 2544)),
        "207f774cf8522d42b7d3e2afb23d8ba9138a09b2696fd92ad2470c48001649ef"),
    "C255327": ("GSD9605YB-3V2800", 249279, "2.19", 1, True,
        "bd96d90a43ab6b375b90c1e20d0dccd8eba7c7a360ffa09d09c20f641feccdf4",
        ((1, 7059), (10, 5637), (30, 4935), (100, 4232), (600, 3791), (1200, 3579)),
        "a2aa67fba8abfa061aaaf4cfbb818723f235fddf9a13df59e1235fea1671ca05"),
    "C64520": ("XH-2PWB", 65587, "0.2016", 1, False,
        "273b0b84c72d465c26d541e5978968b1fb9fc7cbde65bf7eb6e50f6abc012945",
        ((1, 680), (290, 517), (870, 447), (2900, 394), (14500, 352), (29000, 331)),
        "38e7f3d3335ef3ad3509ef49a7c386d786dae078e8b686786e349007fd1fd8de"),
    "C161860": ("S3B-XH-SM4-TB(LF)(SN)", 173241, "1.243", 10, True,
        "c8fe3946a08182bc5e4eb64ab183edd0d8e385daa130f000a63097b96b197e4f",
        ((1, 4291), (50, 3477), (150, 3129), (500, 2438), (2500, 2245), (5000, 2129)),
        "93f7395ec4bcfa43e5e54dc454f8d5357bce298f5ebcd67dd5d4e65c296c2b25"),
    "C161861": ("S4B-XH-SM4-TB(LF)(SN)", 173242, "1.2", 1, True,
        "754494c873485f6598e30a6ad6f08b29a96a25b3a2706f8a99868bdb046a2fea",
        ((1, 4592), (10, 3660), (30, 3252), (100, 2762), (500, 2092), (800, 1961)),
        "27abd3151a376a3076cf16fe3e0c2d49a613548f9596b1814c31ec0ec1e8b7ec"),
    "C146125": ("XH-2P立贴", 157457, "0.2371", 1, True,
        "8b3f7b567e29c7244cca8d45e7ae986090591ec9c1ae77c06f2f97bef96bddd3",
        ((1, 697), (190, 563), (570, 489), (1900, 432), (9500, 388), (19000, 365)),
        "f5d1dbbc297e17e1e80412c3298bc6fb6d7d063e1a5aba30a8e676f4ed994e89"),
    "C146126": ("XH-3P立贴", 157458, "0.2785", 1, True,
        "4490349c9bd887d5638e369f31a4b8537a5d8bda4c76e3ce5d44101ef52ecc63",
        ((1, 754), (230, 600), (690, 517), (2300, 456), (11500, 406), (23000, 381)),
        "bcd72aeece2d8ada7331f6e21bb1137d70c291c3165f891317d781d132a3aebd"),
    "C146127": ("XH-4P立贴", 157459, "0.2719", 1, True,
        "57327284a6e18c0c9cbd41ae9465082d8f04ab62ab2f9a9ce3968b3ffd4b41f8",
        ((1, 822), (50, 641), (150, 566), (500, 499), (2500, 445), (5000, 417)),
        "d48ae350f522518f09ffd093778ed72dcfcb03e77ec258f48995d88dd06464bb"),
}


def _offer(sku: str, mpn: str) -> dict:
    expected, product, price, minimum, stock, digest, tiers, tier_digest = _OFFERS[sku]
    if mpn != expected:
        raise ValueError(f"{sku}: price evidence is for {expected}, found {mpn}")
    return {
        "observed_on": "2026-12-14", "price_rmb": price, "min_buy": minimum,
        "in_stock": stock, "url": f"https://item.szlcsc.com/{product}.html",
        "jsonld_sha256": digest, "jlcpcb_url": f"https://jlcpcb.com/partdetail/{sku}",
        "jlcpcb_prices_sha256": tier_digest,
        "jlcpcb_tiers_usd_1e4": [list(pair) for pair in tiers],
    }


def _connect(db: Path) -> sqlite3.Connection:
    return sqlite3.connect(db.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)


def _devices(con: sqlite3.Connection, ids: Iterable[str]) -> dict[str, dict]:
    # The bundled C15127 also has a generic symbol alias without a supplier,
    # manufacturer or SMT class. Only a unique LCSC device can attest a BOM row.
    sql = """
        SELECT d.uuid FROM attributes a JOIN devices d ON a.device_uuid=d.uuid
        JOIN attributes s ON s.device_uuid=d.uuid AND s.key='Supplier' AND s.value='LCSC'
        WHERE a.key='Supplier Part' AND a.value=?
    """
    devices = {}
    for sku in sorted(set(ids)):
        if not re.fullmatch(r"C[1-9][0-9]*", sku):
            raise ValueError(f"invalid LCSC number: {sku!r}")
        rows = con.execute(sql, (sku,)).fetchall()
        if len(rows) != 1:
            raise ValueError(f"{sku}: expected one LCSC device, found {len(rows)}")
        uuid = rows[0][0]
        attrs = dict(con.execute("SELECT key,value FROM attributes WHERE device_uuid=?", (uuid,)))
        if attrs.get("JLCPCB Part Class") not in ("Basic Part", "Extended Part"):
            raise ValueError(f"{sku}: missing or unsupported SMT class")
        if not all(attrs.get(k) for k in ("Manufacturer Part", "Footprint", "Symbol")):
            raise ValueError(f"{sku}: missing part, footprint or symbol identity")
        devices[sku] = {
            "lcsc_id": sku, "device_uuid": uuid, "manufacturer_part": attrs["Manufacturer Part"],
            "jlcpcb_class": attrs["JLCPCB Part Class"], "symbol_uuid": attrs["Symbol"],
            "footprint_uuid": attrs["Footprint"], "supplier_footprint": attrs.get("Supplier Footprint"),
            "datasheet": attrs.get("Datasheet"),
            "attributes": {k: attrs[k] for k in (
                "Reference Series", "Pitch", "Number of PINs Per Row", "Oscillator Circuit",
                "Technology Type", "Rated Voltage", "Operating Voltage", "Value",
                "Voltage-Supply", "Output Voltage", "Output Current", "Dropout Voltage",
                "Hold Current", "Trip Current",
            ) if k in attrs},
        }
        if sku in _OFFERS:
            devices[sku]["offer"] = _offer(sku, attrs["Manufacturer Part"])
    return devices


def lookup_bom(lcsc_ids: Iterable[str], db: Path = DEFAULT_ELIB) -> dict[str, dict]:
    """Resolve unique C numbers or raise if any SKU lacks unambiguous SMT evidence."""
    with closing(_connect(Path(db))) as con:
        return _devices(con, [lcsc_ids] if isinstance(lcsc_ids, str) else lcsc_ids)


def _component(con: sqlite3.Connection, uuid: str, kind: int) -> tuple[str, str]:
    row = con.execute("SELECT display_title,dataStr FROM components WHERE uuid=? AND docType=?",
                      (uuid, kind)).fetchone()
    if not row or not all(row):
        raise ValueError(f"missing component {uuid} of type {kind}")
    return row


def _pins(source: str) -> dict[str, str]:
    # NUMBER and NAME refer to PIN by primitive ID. The PIN flags are not numbers.
    ids = set()
    props = {}
    for line in source.splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row[0] == "PIN":
            if row[1] in ids:
                raise ValueError(f"duplicate PIN {row[1]}")
            ids.add(row[1])
        elif row[0] == "ATTR" and row[3] in ("NAME", "NUMBER"):
            fields = props.setdefault(row[2], {})
            if row[3] in fields or not row[4]:
                raise ValueError(f"invalid PIN attribute {row[2]} {row[3]}")
            fields[row[3]] = str(row[4])
    if not ids or ids != props.keys():
        raise ValueError("unbound PIN attributes")
    pins = {p["NUMBER"]: p["NAME"] for p in props.values()}
    if len(pins) != len(ids):
        raise ValueError("duplicate PIN number")
    return pins


def _pads(source: str) -> dict[str, dict]:
    pads = {}
    for line in source.splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row[0] != "PAD":
            continue
        layer, number, x, y, angle, hole, shape = row[4:11]
        if number in pads or not number:
            raise ValueError(f"invalid PAD number {number!r}")
        if layer != 1 or hole is not None:
            raise ValueError(f"PAD {number}: expected top SMD land without drill")
        if not all(math.isfinite(v) for v in (x, y, angle)):
            raise ValueError(f"PAD {number}: invalid geometry")
        pads[number] = {
            "primitive_id": row[1], "layer_id": layer, "hole": hole,
            "x_mil": x, "y_mil": y, "x_mm": round(x * _MIL_MM, 9), "y_mm": round(y * _MIL_MM, 9),
            "rotation_deg": angle, "shape": shape[0], "shape_mil": shape[1:],
        }
    return pads


def _xh_geometry(pads: dict, n: int) -> dict:
    # Number order is the mating order. Include both hold-downs in the archive,
    # never in pitch or span. Check every gap, even when opposing errors cancel.
    conductors = [str(i) for i in range(1, n + 1)]
    points = [(pads[k]["x_mil"], pads[k]["y_mil"]) for k in conductors]
    gaps = [math.dist(a, b) * _MIL_MM for a, b in zip(points, points[1:])]
    span = math.dist(points[0], points[-1]) * _MIL_MM

    def matches(pitch: float) -> bool:
        return (all(abs(d - pitch) <= _TOLERANCE_MM + 1e-12 for d in gaps)
                and abs(span - pitch * (n - 1)) <= _TOLERANCE_MM * (n - 1) + 1e-12)

    return {
        "conductor_pins": conductors, "hold_down_pins": [str(n + 1), str(n + 2)],
        "adjacent_mm": [round(g, 9) for g in gaps], "span_mm": round(span, 9),
        "pitch_250_ok": matches(2.50), "pitch_254_ok": matches(2.54),
    }


def _qualify(con: sqlite3.Connection, part: dict) -> None:
    sku, attrs = part["lcsc_id"], part["attributes"]
    part["symbol_name"], symbol = _component(con, part["symbol_uuid"], 2)
    part["footprint_name"], footprint = _component(con, part["footprint_uuid"], 4)
    pins, pads = _pins(symbol), _pads(footprint)
    part.update(pins=pins, pads=pads, symbol_sha256=hashlib.sha256(symbol.encode()).hexdigest(),
                footprint_sha256=hashlib.sha256(footprint.encode()).hexdigest())
    if pins.keys() != pads.keys():
        raise ValueError(f"{sku}: symbol and footprint pin numbers disagree")
    if sku in _ROLES:
        expected = {str(i): role for i, role in enumerate(_ROLES[sku], 1)}
    else:
        n = XH_250.get(sku) or XH_LEGACY[sku]
        expected = {str(i): str(i) for i in range(1, n + 3)}
        if attrs["Reference Series"] != "XH" or attrs["Number of PINs Per Row"] != str(n):
            raise ValueError(f"{sku}: XH conductor count mismatch")
        geometry = part["geometry"] = _xh_geometry(pads, n)
        if not geometry["pitch_250_ok" if sku in XH_250 else "pitch_254_ok"]:
            raise ValueError(f"{sku}: XH conductor spacing mismatch")
    if pins != expected:
        raise ValueError(f"{sku}: wrong symbol pin roles")
    if sku == "C82227":
        ep = pads["7"]
        if (ep["x_mil"], ep["y_mil"], ep["shape"], ep["shape_mil"]) != (0, 0, "RECT", [59.1, 94.5]):
            raise ValueError("C82227: unexpected exposed pad geometry")
        # TI ZHCSET2A §6 p.3: DAP should be left floating, unlike legacy EP_GND.
        part["exposed_pad"] = {"number": "7", "name": pins["7"], "datasheet_name": "DAP",
                               "connection": "floating", "source": part["datasheet"] + "#page=3"}
    if sku in ("C255316", "C255327"):
        passive = sku == "C255316"
        oscillator = "无源(外部驱动)" if passive else "有源(内含驱动线路)"
        if attrs["Oscillator Circuit"] != oscillator or attrs["Technology Type"] != "电磁式":
            raise ValueError(f"{sku}: unexpected transducer type")
        if passive:
            match = re.fullmatch(r"([0-9]+)Hz", attrs["Value"])
            if not match or not 2000 <= int(match[1]) <= 4000:
                raise ValueError(f"{sku}: resonance outside carrier range")
            part["resonant_hz"] = int(match[1])


def elib_qualification(db: Path = DEFAULT_ELIB) -> dict:
    """Recompute CAD-Q2 offline evidence. No editor invocation or database writes."""
    db = Path(db)
    report = {"schema": "wish2care.elib-qualification/v3", "library": db.name,
              "read_only": True, "tolerance_mm": _TOLERANCE_MM, "ok": False, "parts": {}}
    try:
        before = db.stat()
        sha = hashlib.sha256()
        with db.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                sha.update(block)
        report["sha256"] = sha.hexdigest()
        with closing(_connect(db)) as con:
            parts = report["parts"] = _devices(con, (*_ROLES, *XH_LEGACY, *XH_250))
            for part in parts.values():
                _qualify(con, part)
        after = db.stat()
        if (before.st_mtime_ns, before.st_size) != (after.st_mtime_ns, after.st_size):
            raise ValueError("elib changed during qualification")
        report["ok"] = True
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, IndexError) as error:
        report["error"] = str(error)
    return report
