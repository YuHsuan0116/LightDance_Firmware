import ipaddress
import shlex
import time

from client import LightDanceClient

SCAN_TIMEOUT = 0.1
MAX_WORKERS = 64
PLAY_DELAY_MS = 2000

OTA_URL = "https://ota.yuhsuan.dev/toy.bin"


def parse_ips(args: list[str]) -> list[str] | None:
    if not args or args == ["all"]:
        return None

    return [str(ipaddress.IPv4Address(ip)) for ip in args]


def scan(
    client: LightDanceClient,
    args: list[str] | None = None,
):
    args = list(args or [])
    timeout = SCAN_TIMEOUT

    if args:
        try:
            timeout = float(args[-1])
            args.pop()
        except ValueError:
            pass

    if timeout <= 0:
        raise ValueError("Timeout must be positive")

    subnets = args or client.get_subnets()

    if not subnets:
        print("No matching subnet found.")
        return

    print(f"Scanning {', '.join(subnets)}...")

    start = time.monotonic()

    devices = client.scan(
        subnet=subnets,
        timeout=timeout,
    )

    elapsed = time.monotonic() - start

    print(f"Found {len(devices)} devices in {elapsed:.3f} s")
    print(devices)


def main():
    client = LightDanceClient(
        timeout=2.0,
        max_workers=MAX_WORKERS,
    )

    print("LightDance Client")

    # Automatic scan at startup
    scan(client)

    while True:
        try:
            line = input("lightdance> ").strip()

            if not line:
                continue

            parts = shlex.split(line)

            if not parts:
                continue

            cmd, *args = parts
            cmd = cmd.lower()

            match cmd:
                case "scan":
                    scan(client, args)

                case "ips":
                    print(client.ips)

                case "status":
                    print(client.status(parse_ips(args)))

                case "time":
                    print(client.get_time(parse_ips(args)))

                case "play":
                    print(
                        client.play(
                            delay_ms=PLAY_DELAY_MS,
                            ips=parse_ips(args),
                        )
                    )

                case "pause":
                    print(client.pause(parse_ips(args)))

                case "stop":
                    print(client.stop(parse_ips(args)))

                case "reset":
                    print(client.reset(parse_ips(args)))

                case "solid":
                    if len(args) < 3:
                        print("Usage: solid <r> <g> <b> [ips ...]")
                        continue

                    r, g, b = map(int, args[:3])

                    print(
                        client.test_solid(
                            r,
                            g,
                            b,
                            ips=parse_ips(args[3:]),
                        )
                    )

                case "rainbow":
                    print(client.test_rainbow(parse_ips(args)))

                case "update":
                    url = OTA_URL

                    if args and args[0].startswith(("http://", "https://")):
                        url = args.pop(0)

                    print(
                        client.update(
                            url,
                            ips=parse_ips(args),
                        )
                    )

                case "exit" | "quit":
                    break

                case _:
                    print(f"Unknown command: {cmd}")

        except KeyboardInterrupt, EOFError:
            print()
            break

        except ValueError as e:
            print(f"Error: {e}")


if __name__ == "__main__":
    main()
