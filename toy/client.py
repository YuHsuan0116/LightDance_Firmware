import ipaddress
import socket
from concurrent.futures import ThreadPoolExecutor

import psutil
import requests


class LightDanceClient:
    SUBNETS = (
        "192.168.1.0/24",
        "192.168.50.0/24",
    )

    def __init__(
        self,
        ips: list[str] | None = None,
        timeout: float = 2.0,
        max_workers: int = 64,
    ):
        self.ips = ips or []
        self.timeout = timeout
        self.max_workers = max_workers

    @classmethod
    def get_subnets(cls) -> list[str]:
        subnets = set()
        interfaces = psutil.net_if_stats()

        for name, addresses in psutil.net_if_addrs().items():
            if name in interfaces and not interfaces[name].isup:
                continue

            for addr in addresses:
                if addr.family != socket.AF_INET:
                    continue

                ip = ipaddress.IPv4Address(addr.address)

                for subnet in cls.SUBNETS:
                    if ip in ipaddress.IPv4Network(subnet):
                        subnets.add(subnet)

        return sorted(subnets)

    def _resolve_ips(
        self,
        ips: str | list[str] | None,
    ) -> list[str]:
        if ips is None:
            return self.ips

        if isinstance(ips, str):
            return [ips]

        return list(dict.fromkeys(ips))

    def _request(
        self,
        ip: str,
        endpoint: str,
        method: str = "GET",
        payload: dict | None = None,
        timeout: float | None = None,
    ):
        try:
            with requests.Session() as session:
                session.trust_env = False

                response = session.request(
                    method=method,
                    url=f"http://{ip}/api/{endpoint}",
                    json=payload,
                    timeout=(self.timeout if timeout is None else timeout),
                    allow_redirects=False,
                )

                response.raise_for_status()

                if response.status_code != 200:
                    return None

                return response.json()

        except (requests.RequestException, ValueError) as e:
            print(f"[{ip}] {e}")
            return None

    def _broadcast(
        self,
        endpoint: str,
        method: str = "POST",
        payload: dict | None = None,
        ips: str | list[str] | None = None,
    ) -> dict:
        targets = self._resolve_ips(ips)

        if not targets:
            return {}

        def request(ip):
            return self._request(
                ip,
                endpoint,
                method,
                payload,
            )

        with ThreadPoolExecutor(
            max_workers=min(self.max_workers, len(targets))
        ) as pool:
            results = list(pool.map(request, targets))

        return dict(zip(targets, results))

    def scan(
        self,
        subnet: str | list[str] | None = None,
        timeout: float = 0.8,
        max_workers: int | None = None,
    ) -> list[str]:
        if subnet is None:
            subnet = self.get_subnets()

        if isinstance(subnet, str):
            subnet = [subnet]

        if not subnet:
            print("No matching subnet found.")
            return self.ips

        networks = [ipaddress.IPv4Network(net, strict=False) for net in subnet]

        ips = sorted(
            {str(ip) for network in networks for ip in network.hosts()},
            key=ipaddress.IPv4Address,
        )

        def probe(ip: str) -> str | None:
            try:
                with requests.Session() as session:
                    session.trust_env = False

                    response = session.get(
                        f"http://{ip}/api/status",
                        timeout=timeout,
                        allow_redirects=False,
                    )

                    if response.status_code == 200:
                        return ip

            except requests.RequestException:
                pass

            return None

        workers = self.max_workers if max_workers is None else max_workers

        with ThreadPoolExecutor(max_workers=workers) as pool:
            self.ips = [ip for ip in pool.map(probe, ips) if ip is not None]

        return self.ips

    def status(
        self,
        ips: str | list[str] | None = None,
    ) -> dict:
        return self._broadcast(
            "status",
            method="GET",
            ips=ips,
        )

    def get_time(
        self,
        ips: str | list[str] | None = None,
    ) -> dict:
        results = self._broadcast(
            "time",
            method="GET",
            ips=ips,
        )

        return {
            ip: (data.get("tsf_us") if isinstance(data, dict) else None)
            for ip, data in results.items()
        }

    def play(
        self,
        delay_ms: int = 2000,
        ips: str | list[str] | None = None,
    ) -> dict:
        if delay_ms < 0:
            raise ValueError("delay_ms must be non-negative")

        targets = self._resolve_ips(ips)

        times = self.get_time(targets)

        valid_times = {
            ip: tsf for ip, tsf in times.items() if type(tsf) is int and tsf > 0
        }

        if not targets:
            return {}

        if len(valid_times) != len(targets):
            print("Cannot obtain TSF from all devices.")
            return {}

        play_at = max(valid_times.values()) + delay_ms * 1000

        print(f"play_at: {play_at}")

        return self._broadcast(
            "play",
            payload={"play_at": play_at},
            ips=targets,
        )

    def pause(
        self,
        ips: str | list[str] | None = None,
    ) -> dict:
        return self._broadcast(
            "pause",
            payload={},
            ips=ips,
        )

    def stop(
        self,
        ips: str | list[str] | None = None,
    ) -> dict:
        return self._broadcast(
            "stop",
            payload={},
            ips=ips,
        )

    def reset(
        self,
        ips: str | list[str] | None = None,
    ) -> dict:
        return self._broadcast(
            "reset",
            payload={},
            ips=ips,
        )

    def test_solid(
        self,
        r: int,
        g: int,
        b: int,
        ips: str | list[str] | None = None,
    ) -> dict:
        if not all(0 <= x <= 255 for x in (r, g, b)):
            raise ValueError("RGB values must be between 0 and 255")

        return self._broadcast(
            "test",
            payload={
                "mode": "solid",
                "color": {
                    "r": r,
                    "g": g,
                    "b": b,
                },
            },
            ips=ips,
        )

    def test_rainbow(
        self,
        ips: str | list[str] | None = None,
    ) -> dict:
        return self._broadcast(
            "test",
            payload={"mode": "rainbow"},
            ips=ips,
        )

    def update(
        self,
        url: str,
        ips: str | list[str] | None = None,
    ) -> dict:
        return self._broadcast(
            "update",
            payload={"url": url},
            ips=ips,
        )
