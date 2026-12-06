from concurrent.futures import ThreadPoolExecutor

import requests


class LightDanceClient:
    def __init__(self, ips: list[str]):
        if not ips:
            raise ValueError("ips cannot be empty")

        self.ips = ips

    def _resolve_ips(
        self,
        ips: str | list[str] | None,
    ) -> list[str]:
        if ips is None:
            return self.ips

        if isinstance(ips, str):
            return [ips]

        if not ips:
            raise ValueError("ips cannot be empty")

        return ips

    def _get(
        self,
        ip: str,
        endpoint: str,
    ) -> dict | None:
        try:
            response = requests.get(
                f"http://{ip}/api/{endpoint}",
                timeout=2,
            )
            response.raise_for_status()

            data = response.json()

            if not isinstance(data, dict):
                raise TypeError("Invalid response format")

            return data

        except (requests.RequestException, ValueError) as e:
            print(f"[{ip}] {e}")
            return None

    def _post(
        self,
        ip: str,
        endpoint: str,
        payload: dict | None = None,
    ) -> bool:
        try:
            response = requests.post(
                f"http://{ip}/api/{endpoint}",
                json=payload,
                timeout=2,
            )
            response.raise_for_status()

            data = response.json()

            if not isinstance(data, dict):
                raise TypeError("Invalid response format")

            return data.get("ok") is True

        except (requests.RequestException, ValueError) as e:
            print(f"[{ip}] {e}")
            return False

    def _broadcast(
        self,
        endpoint: str,
        payload: dict | None = None,
        ips: str | list[str] | None = None,
    ) -> dict[str, bool]:
        targets = self._resolve_ips(ips)

        with ThreadPoolExecutor(max_workers=len(targets)) as executor:
            results = list(
                executor.map(
                    lambda ip: self._post(ip, endpoint, payload),
                    targets,
                )
            )

        return dict(zip(targets, results))

    def get_status(
        self,
        ip: str | None = None,
    ) -> dict | None:
        ip = ip or self.ips[0]

        return self._get(ip, "status")

    def get_time(
        self,
        ip: str | None = None,
    ) -> int | None:
        ip = ip or self.ips[0]

        result = self._get(ip, "time")

        if result is None:
            return None

        tsf = result.get("tsf_us")

        if type(tsf) is not int or tsf <= 0:
            print(f"[{ip}] Invalid TSF")
            return None

        return tsf

    def play(
        self,
        delay_ms: int = 2000,
        ips: str | list[str] | None = None,
    ) -> dict[str, bool]:
        targets = self._resolve_ips(ips)

        for ip in targets:
            current_tsf = self.get_time(ip)

            if current_tsf is not None:
                break
        else:
            raise RuntimeError("No valid TSF available")

        play_at = current_tsf + delay_ms * 1000

        return self._broadcast(
            "play",
            {"play_at": play_at},
            targets,
        )

    def stop(
        self,
        ips: str | list[str] | None = None,
    ) -> dict[str, bool]:
        return self._broadcast("stop", ips=ips)

    def test_solid(
        self,
        r: int,
        g: int,
        b: int,
        ips: str | list[str] | None = None,
    ) -> dict[str, bool]:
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

    def test_rainbow(
        self,
        ips: str | list[str] | None = None,
    ) -> dict[str, bool]:
        return self._broadcast(
            "test",
            {"mode": "rainbow"},
            ips,
        )

    def update(
        self,
        url: str,
        ips: str | list[str] | None = None,
    ) -> dict[str, bool]:
        return self._broadcast(
            "update",
            {"url": url},
            ips,
        )
