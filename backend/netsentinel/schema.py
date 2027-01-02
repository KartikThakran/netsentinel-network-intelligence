"""Canonical, unit-consistent flow schema. Identifiers never enter the model."""

import hashlib
import json
import math
from datetime import datetime, timezone
from pydantic import BaseModel, Field, ConfigDict, IPvAnyAddress

FEATURES = ["duration", "fwd_packets", "bwd_packets", "fwd_bytes", "bwd_bytes", "packet_rate"]


class Flow(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, extra="forbid")
    timestamp: datetime
    src_ip: IPvAnyAddress = "192.0.2.1"
    dst_ip: IPvAnyAddress = "198.51.100.1"
    dst_port: int = Field(default=443, ge=0, le=65535)
    protocol: str = Field(default="TCP", max_length=12)
    duration: float = Field(ge=0, le=864000)
    fwd_packets: float = Field(ge=0, le=1e12)
    bwd_packets: float = Field(ge=0, le=1e12)
    fwd_bytes: float = Field(ge=0, le=1e15)
    bwd_bytes: float = Field(ge=0, le=1e15)
    packet_rate: float = Field(ge=0, le=1e15)
    label: str = Field(default="Unknown", max_length=100)

    def record(self):
        result = self.model_dump(mode="json")
        dt = self.timestamp
        result["timestamp"] = dt.replace(tzinfo=dt.tzinfo or timezone.utc).astimezone(timezone.utc).isoformat()
        return result


def category(label):
    label = label.lower()
    if label in ("benign", "normal"):
        return "Benign"
    if "ddos" in label:
        return "DDoS"
    if "dos" in label:
        return "DoS"
    if "scan" in label:
        return "Port scan"
    if any(x in label for x in ["brute", "patator"]):
        return "Brute force"
    if any(x in label for x in ["web", "xss", "sql"]):
        return "Web attack"
    if "bot" in label:
        return "Botnet"
    if "infil" in label:
        return "Infiltration"
    if "heart" in label:
        return "Heartbleed"
    return "Unknown"


def normalize(raw, source="canonical"):
    if not isinstance(raw, dict):
        raise ValueError("Flow must be an object")
    r = {str(k).strip().lower(): v for k, v in raw.items()}

    def get(*names, default=None):
        for name in names:
            if name in r and r[name] not in ("", "-", None):
                return r[name]
        return default

    if source == "canonical":
        return Flow.model_validate(raw).record()
    if source == "eve":
        if r.get("event_type") != "flow":
            raise ValueError("Only complete EVE flow events are supported")
        f = r["flow"]
        if not isinstance(f, dict) or not all(isinstance(f.get(k), str) for k in ("start", "end")):
            raise ValueError("Missing EVE flow timestamps")
        start = datetime.fromisoformat(f["start"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(f["end"].replace("Z", "+00:00"))
        dur = (end - start).total_seconds()
        fp, bp, fb, bb = (float(f[k]) for k in ["pkts_toserver", "pkts_toclient", "bytes_toserver", "bytes_toclient"])
        ts, src, dst, port = r["timestamp"], r["src_ip"], r["dest_ip"], r.get("dest_port", 0)
    elif source == "zeek":
        dur = float(get("duration", default=0))
        ts = datetime.fromtimestamp(float(r["ts"]), timezone.utc).isoformat()
        fp, bp, fb, bb = (float(get(k, default=0)) for k in ["orig_pkts", "resp_pkts", "orig_bytes", "resp_bytes"])
        src, dst, port = r["id.orig_h"], r["id.resp_h"], r["id.resp_p"]
    else:
        dur = float(get("flow duration")) / 1e6
        fp = float(get("total fwd packets", "tot fwd pkts"))
        bp = float(get("total backward packets", "tot bwd pkts"))
        fb = float(get("total length of fwd packets", "totlen fwd pkts"))
        bb = float(get("total length of bwd packets", "totlen bwd pkts"))
        ts = get("timestamp")
        if not ts:
            raise ValueError("Timestamp required: use GeneratedLabelledFlows, not timestamp-free ML CSV")
        try:
            ts = datetime.fromisoformat(ts).isoformat()
        except ValueError:
            for fmt in ["%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y %I:%M:%S %p", "%m/%d/%Y %H:%M:%S"]:
                try:
                    ts = datetime.strptime(ts, fmt).isoformat()
                    break
                except ValueError:
                    continue
        src, dst, port = (
            get("source ip", "src ip", default="192.0.2.1"),
            get("destination ip", "dst ip", default="198.51.100.1"),
            get("destination port", "dst port", default=0),
        )
    rate = (fp + bp) / max(dur, 1e-6)
    if not all(math.isfinite(v) for v in [dur, fp, bp, fb, bb, rate]):
        raise ValueError("Non-finite feature")
    return Flow(
        timestamp=ts,
        src_ip=src,
        dst_ip=dst,
        dst_port=int(port),
        protocol=str(get("protocol", "proto", default="TCP")),
        duration=dur,
        fwd_packets=fp,
        bwd_packets=bp,
        fwd_bytes=fb,
        bwd_bytes=bb,
        packet_rate=rate,
        label=category(str(get("label", default="Unknown"))),
    ).record()


def fingerprint(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
