from concurrent.futures import ThreadPoolExecutor

import requests


class LightDanceClient:
    def __init__(self, ips: list[str]):
        if not ips:
            raise ValueError("ips cannot be empty")

        self.ips = ips

    def _resolve_ips(self, ips: str | list[str] | None):
        if ips is None:
            return self.ips
        if isinstance(ips, str):
            return [ips]
        if not ips:
            raise ValueError("ips cannot be empty")
        return ips

    def _post(self, ip: str, endpoint: str, payload: dict | None = None):
        try:
            response = requests.post(
                f"http://{ip}/api/{endpoint}",
                json=payload,
                timeout=2,
            )
            response.raise_for_status()
            return response.json().get("ok") is True

        except (requests.RequestException, ValueError) as e:
            print(f"[{ip}] {e}")
            return False

    def _broadcast(
        self,
        endpoint: str,
        payload: dict | None = None,
        ips: str | list[str] | None = None,
    ):
        targets = self._resolve_ips(ips)

        with ThreadPoolExecutor(max_workers=len(targets)) as executor:
            results = list(
                executor.map(
                    lambda ip: self._post(ip, endpoint, payload),
                    targets,
                )
            )

        return dict(zip(targets, results))

    def get_status(self, ip: str | None = None):
        ip = ip or self.ips[0]

        response = requests.get(
            f"http://{ip}/api/status",
            timeout=2,
        )
        response.raise_for_status()
        return response.json()

    def get_time(self, ip: str | None = None) -> int:
        ip = ip or self.ips[0]

        response = requests.get(
            f"http://{ip}/api/time",
            timeout=2,
        )
        response.raise_for_status()
        return response.json()["tsf_us"]

    def play(
        self,
        delay_ms: int = 2000,
        ips: str | list[str] | None = None,
    ):
        targets = self._resolve_ips(ips)

        current_tsf = self.get_time(targets[0])
        if current_tsf <= 0:
            raise RuntimeError("Invalid TSF")

        play_at = current_tsf + delay_ms * 1000

        return self._broadcast(
            "play",
            {"play_at": play_at},
            targets,
        )

    def stop(self, ips: str | list[str] | None = None):
        return self._broadcast("stop", ips=ips)

    def test_solid(
        self,
        r: int,
        g: int,
        b: int,
        ips: str | list[str] | None = None,
    ):
        return self._broadcast(
            "test",
            {
                "mode": "solid",
                "color": {
                    "r": r,
                    "g": g,
                    "b": b,
                },
            },
            ips,
        )

    def test_rainbow(self, ips: str | list[str] | None = None):
        return self._broadcast(
            "test",
            {"mode": "rainbow"},
            ips,
        )

    def update(self, url, ips: str | list[str] | None = None):
        return self._broadcast(
            "update",
            {"url": url},
            ips,
        )
