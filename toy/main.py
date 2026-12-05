from client import LightDanceClient

ips = [
    "192.168.1.187",
]

client = LightDanceClient(ips)


def main():
    while True:
        try:
            args = input("lightdance> ").split()

            if not args:
                continue

            command = args[0]
            targets = args[1:] or None

            match command:
                case "play":
                    result = client.play(ips=targets)

                case "stop":
                    result = client.stop(ips=targets)

                case "solid":
                    if len(args) < 4:
                        print("Usage: solid <r> <g> <b> [ips...]")
                        continue

                    r, g, b = map(int, args[1:4])
                    targets = args[4:] or None

                    result = client.test_solid(r, g, b, ips=targets)

                case "rainbow":
                    result = client.test_rainbow(ips=targets)

                case "status":
                    if targets:
                        result = {ip: client.get_status(ip) for ip in targets}
                    else:
                        result = client.get_status()

                case "time":
                    if targets:
                        result = {ip: client.get_time(ip) for ip in targets}
                    else:
                        result = client.get_time()

                case "update":
                    result = client.update(
                        url="https://ota.yuhsuan.dev/toy.bin", ips=targets
                    )

                case "exit" | "quit":
                    break

                case _:
                    print("Unknown command")
                    continue

            print(result)

        except (ValueError, requests.RequestException, KeyError, RuntimeError) as e:
            print(f"Error: {e}")


if __name__ == "__main__":
    import requests

    main()
