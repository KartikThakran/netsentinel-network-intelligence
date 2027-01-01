"""Deterministic synthetic fixtures, never presented as captured network traffic."""

from datetime import datetime, timedelta, timezone
import numpy as np


def flows(n=1500, seed=42, start=None):
    rng = np.random.default_rng(seed)
    start = start or datetime(2026, 1, 1, tzinfo=timezone.utc)
    for i in range(n):
        label = rng.choice(["Benign", "DDoS", "Port scan", "Brute force"], p=[0.72, 0.10, 0.09, 0.09])
        duration = float(rng.lognormal(0, 1.3))
        fp = float(rng.integers(2, 70))
        bp = float(rng.integers(1, 50))
        size = float(rng.uniform(40, 1400))
        if label == "DDoS":
            fp *= 80
            bp *= 0.1
            duration *= 0.15
        if label == "Port scan":
            fp = float(rng.integers(1, 4))
            bp = 0.0
            duration *= 0.01
            size = 40.0
        if label == "Brute force":
            fp *= 4
            duration *= 7
            size = 75.0
        yield dict(
            timestamp=(start + timedelta(seconds=i * 2)).isoformat(),
            src_ip=f"192.0.2.{int(rng.integers(1, 60))}",
            dst_ip=f"198.51.100.{int(rng.integers(1, 12))}",
            dst_port=int(rng.choice([22, 53, 80, 443, 8080])),
            protocol="TCP",
            duration=duration,
            fwd_packets=fp,
            bwd_packets=bp,
            fwd_bytes=fp * size,
            bwd_bytes=bp * size * 1.2,
            packet_rate=(fp + bp) / max(duration, 1e-6),
            label=label,
        )
