import argparse
import itertools
import math
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack

import requests

from client import LightDanceClient

NUM_SAMPLES = 100
SAMPLE_INTERVAL = 0.05

SCAN_TIMEOUT = 0.1
SCAN_WORKERS = 64

MEASURE_TIMEOUT = 1.0
MEASURE_WORKERS = 5

TARGET_US = 5000


def measure_once(ip, session):
    try:
        t0 = time.monotonic_ns() // 1000

        response = session.get(
            f"http://{ip}/api/time",
            timeout=MEASURE_TIMEOUT,
            allow_redirects=False,
        )

        t1 = time.monotonic_ns() // 1000

        if response.status_code != 200:
            raise ValueError(f"HTTP {response.status_code}")

        tsf = int(response.json()["tsf_us"])

        if tsf <= 0:
            raise ValueError("Invalid TSF")

        rtt = t1 - t0
        offset = tsf - (t0 + t1) // 2

        return (rtt, offset), None

    except (
        requests.RequestException,
        KeyError,
        ValueError,
        TypeError,
    ) as e:
        return None, str(e)


def measure_all(
    ips: list[str],
    num_samples: int,
    workers: int,
):
    samples = {ip: [] for ip in ips}
    errors = {}

    with ExitStack() as stack:
        sessions = {ip: stack.enter_context(requests.Session()) for ip in ips}

        for session in sessions.values():
            session.trust_env = False

        def measure(ip):
            return measure_once(ip, sessions[ip])

        with ThreadPoolExecutor(max_workers=min(workers, len(ips))) as pool:
            for i in range(num_samples):
                results = pool.map(measure, ips)

                for ip, (sample, error) in zip(ips, results):
                    if sample is not None:
                        samples[ip].append(sample)
                    else:
                        errors[ip] = error

                print(
                    f"\rMeasuring: {i + 1}/{num_samples}",
                    end="",
                    flush=True,
                )

                time.sleep(SAMPLE_INTERVAL)

    print()

    return samples, errors


def analyze(ip, samples, num_samples):
    if not samples:
        return None

    rtts = sorted(rtt for rtt, _ in samples)
    offsets = [offset for _, offset in samples]

    best_rtt, best_offset = min(
        samples,
        key=lambda sample: sample[0],
    )

    p95 = rtts[math.ceil(len(rtts) * 0.95) - 1]

    return {
        "ip": ip,
        "samples": len(samples),
        "success_rate": len(samples) / num_samples,
        "min_rtt": best_rtt,
        "avg_rtt": statistics.mean(rtts),
        "median_rtt": statistics.median(rtts),
        "p95_rtt": p95,
        "max_rtt": max(rtts),
        "rtt_std": statistics.pstdev(rtts),
        "offset": best_offset,
        "offset_std": statistics.pstdev(offsets),
        "uncertainty": best_rtt / 2,
    }


def print_device(result):
    print(f"\n[{result['ip']}]")
    print("-" * 42)

    print(f"Samples:      {result['samples']}")
    print(f"Success rate: {result['success_rate']:.1%}")

    print(f"Min RTT:      {result['min_rtt'] / 1000:.3f} ms")
    print(f"Avg RTT:      {result['avg_rtt'] / 1000:.3f} ms")
    print(f"Median RTT:   {result['median_rtt'] / 1000:.3f} ms")
    print(f"P95 RTT:      {result['p95_rtt'] / 1000:.3f} ms")
    print(f"Max RTT:      {result['max_rtt'] / 1000:.3f} ms")
    print(f"RTT Std:      {result['rtt_std'] / 1000:.3f} ms")

    print(f"Clock offset: {result['offset']} us")
    print(f"Offset Std:   {result['offset_std'] / 1000:.3f} ms")
    print(f"Uncertainty:  ±{result['uncertainty'] / 1000:.3f} ms")


def analyze_pair(a, b):
    diff = abs(a["offset"] - b["offset"])

    uncertainty = a["uncertainty"] + b["uncertainty"]

    lower_bound = max(0, diff - uncertainty)
    upper_bound = diff + uncertainty

    if upper_bound <= TARGET_US:
        status = "PASS"
    elif lower_bound > TARGET_US:
        status = "FAIL"
    else:
        status = "INCONCLUSIVE"

    return {
        "a": a["ip"],
        "b": b["ip"],
        "diff": diff,
        "uncertainty": uncertainty,
        "lower_bound": lower_bound,
        "upper_bound": upper_bound,
        "status": status,
    }


def print_synchronization(results, total_devices):
    if len(results) < 2:
        print("\nAt least two measured devices are required.")
        return

    print("\n=== Pairwise Synchronization ===")

    pairs = [analyze_pair(a, b) for a, b in itertools.combinations(results, 2)]

    for pair in pairs:
        print(f"\n{pair['a']} <-> {pair['b']}")

        print(f"Clock difference: {pair['diff'] / 1000:.3f} ms")

        print(f"Uncertainty:      ±{pair['uncertainty'] / 1000:.3f} ms")

        print(
            f"Possible range:   "
            f"{pair['lower_bound'] / 1000:.3f} - "
            f"{pair['upper_bound'] / 1000:.3f} ms"
        )

        print(f"Result:           {pair['status']}")

    worst = max(
        pairs,
        key=lambda pair: pair["upper_bound"],
    )

    passed = sum(p["status"] == "PASS" for p in pairs)
    failed = sum(p["status"] == "FAIL" for p in pairs)
    inconclusive = len(pairs) - passed - failed

    print("\n=== Synchronization Summary ===")

    print(f"Devices measured: {len(results)}/{total_devices}")
    print(f"Total pairs:      {len(pairs)}")
    print(f"Passed:           {passed}")
    print(f"Failed:           {failed}")
    print(f"Inconclusive:     {inconclusive}")

    print(f"Max clock diff:   {max(p['diff'] for p in pairs) / 1000:.3f} ms")

    print(f"Max upper bound:  {worst['upper_bound'] / 1000:.3f} ms")

    print(f"Worst pair:       {worst['a']} <-> {worst['b']}")

    if failed:
        print("Target (5 ms):    FAIL")
    elif inconclusive or len(results) != total_devices:
        print("Target (5 ms):    INCONCLUSIVE")
    else:
        print("Target (5 ms):    PASS")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--samples",
        type=int,
        default=NUM_SAMPLES,
    )

    parser.add_argument(
        "--workers",
        type=int,
        default=MEASURE_WORKERS,
    )

    args = parser.parse_args()

    if args.samples <= 0 or args.workers <= 0:
        parser.error("samples and workers must be positive")

    client = LightDanceClient()

    subnets = client.get_subnets()

    if not subnets:
        print("No matching local subnet found.")
        return

    print("=== Device Discovery ===")
    print(f"Scanning: {', '.join(subnets)}")

    start = time.monotonic()

    ips = client.scan(
        subnet=subnets,
        timeout=SCAN_TIMEOUT,
        max_workers=SCAN_WORKERS,
    )

    print(f"Found {len(ips)} devices")
    print(f"Scan time: {time.monotonic() - start:.3f} s")

    for ip in ips:
        print(f"  {ip}")

    if not ips:
        return

    print("\n=== Measurement ===")
    print(f"Devices: {len(ips)}")
    print(f"Samples per device: {args.samples}")
    print(f"Workers: {args.workers}")

    start = time.monotonic()

    samples, errors = measure_all(
        ips,
        args.samples,
        args.workers,
    )

    results = []

    for ip in ips:
        result = analyze(
            ip,
            samples[ip],
            args.samples,
        )

        if result is None:
            print(f"\n[{ip}] Measurement failed.")
            print(errors.get(ip, "No valid sample"))
            continue

        results.append(result)
        print_device(result)

        if ip in errors:
            print(f"Last error:   {errors[ip]}")

    print_synchronization(results, len(ips))

    elapsed = time.monotonic() - start

    print(f"\nMeasurement time: {elapsed:.3f} s")


if __name__ == "__main__":
    main()
