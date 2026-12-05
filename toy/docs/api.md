# LightDance ESP32 HTTP API

HTTP API exposed by each LightDance ESP32 device through ESP-IDF's `esp_http_server`.

This document describes the **current firmware implementation** in [`http_handler.c`](../main/http_handler.c) and [`app.c`](../main/app.c), including endpoints that are not yet implemented.

## Base URL

```text
http://<device-ip>[:<port>]
```

The port is determined by the firmware's HTTP server configuration. The examples below assume port `80` and device IP `192.168.1.101`.

Endpoints with JSON request bodies use `Content-Type: application/json`. Successful responses are JSON; GET error responses contain text, as documented below.

## Endpoints

| Method | Endpoint | Description | Implementation |
| --- | --- | --- | --- |
| `GET` | `/api/status` | Read the device's battery voltage | Implemented |
| `GET` | `/api/time` | Read the device's current Wi-Fi TSF time | Implemented |
| `POST` | `/api/play` | Schedule a playback command at a TSF timestamp | Implemented; scheduler result is not checked |
| `POST` | `/api/pause` | Pause playback | TODO (no action yet) |
| `POST` | `/api/stop` | Send a stop command | Implemented |
| `POST` | `/api/test` | Request a solid-color or rainbow LED test | Solid implemented; rainbow command has uninitialized RGB values |
| `POST` | `/api/reset` | Reset the device/application | TODO (no action yet) |
| `POST` | `/api/upload` | Request an upload using a URL | TODO (URL is parsed but no upload occurs) |
| `POST` | `/api/update` | Request an OTA firmware update using a URL | Implemented; runs asynchronously in the application task |

## Response conventions

Most POST endpoints return HTTP `200 OK` with:

```json
{"ok": true}
```

For an invalid JSON request body or a missing/wrong-type required field, the endpoints that parse JSON return HTTP `400 Bad Request` with:

```json
{"ok": false}
```

**Important:** `{"ok": true}` currently means the HTTP handler reached its success response. It does **not** guarantee that an application command was queued or executed, that an OTA update succeeded, or that a TODO endpoint performed its intended action. Application command senders do not check whether `xQueueSend()` succeeds.

`GET /api/status` and `GET /api/time` return different response schemas, documented below.

## API reference

### `GET /api/status`

Return the battery voltage measured by the device's ADC and adjusted for the voltage divider.

**Request**

```bash
curl http://192.168.1.101/api/status
```

**Response — `200 OK`**

```json
{
  "battery_mV": 7400
}
```

| Field | Type | Description |
| --- | --- | --- |
| `battery_mV` | integer (`uint32`) | Measured battery voltage in millivolts; this is not a battery percentage |

**Error response — `500 Internal Server Error`**

If `app_get_status()` returns an error, the handler sends `Failed to get status` using the HTTP server's error response helper. The current application implementation always returns `ESP_OK` and does not propagate ADC read errors, so a successful response does not guarantee a valid measurement.

### `GET /api/time`

Return the current Wi-Fi Timing Synchronization Function (TSF) timestamp from the device's station interface (`WIFI_IF_STA`).

**Request**

```bash
curl http://192.168.1.101/api/time
```

**Response — `200 OK`**

```json
{
  "tsf_us": 123456789
}
```

| Field | Type | Description |
| --- | --- | --- |
| `tsf_us` | integer (`int64`) | Current device Wi-Fi TSF timestamp, in microseconds |

The value is **not** a Unix timestamp. Its validity depends on the station's Wi-Fi/TSF state.

**Error response — `503 Service Unavailable`**

When the TSF value is `0`, the handler sends the following text body instead of JSON:

```text
TSF unavailable
```

### `POST /api/play`

Schedule a playback command using an absolute target TSF timestamp.

**Request body**

```json
{
  "play_at": 123556789
}
```

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `play_at` | JSON number | Yes | Target TSF timestamp in microseconds, in the same time base as the device's `tsf_us` |

**Example**

```bash
curl -X POST http://192.168.1.101/api/play \
  -H "Content-Type: application/json" \
  -d '{"play_at":123556789}'
```

**Responses**

- `200 OK` — `{"ok":true}`
- `400 Bad Request` — `{"ok":false}` if JSON is invalid or `play_at` is not a JSON number

**Behavior and limitations**

- The firmware calculates `delay_us = play_at - current_tsf` and passes it to `delayed_execute()`.
- The target must be **in the future**. The current implementation does not reject past timestamps, so a negative delay may be converted to an unexpectedly large unsigned value.
- The handler currently **ignores the return value** of `delayed_execute()`; `200 OK` does not guarantee successful scheduling.
- The scheduler supports only one pending playback timer. Another play request while the timer is active is acknowledged but not scheduled.
- Although documented as a timestamp, the handler only checks that `play_at` is a JSON number; it does not check integer precision or range.
- The current application play command sets all eight LED strips (100 LEDs each) to RGB `(31, 0, 0)`; it does not play uploaded animation data.

For client-side scheduling, retrieve `/api/time` first and calculate a future timestamp in that device's TSF time base. Do not assume timestamps taken from separate devices are interchangeable without verifying their synchronization.

### `POST /api/pause`

Reserved for pausing playback.

**Request**

```bash
curl -X POST http://192.168.1.101/api/pause
```

**Response — `200 OK`**

```json
{"ok": true}
```

**Status:** Not implemented. The handler currently logs `pause` and returns success without calling an application pause function.

### `POST /api/stop`

Send a stop command to the application via `app_send_stop()`. When processed, it turns off all eight LED strips (100 LEDs each).

This command does not cancel a pending playback timer. A previously scheduled play command can turn the LEDs on again after a stop.

**Request**

```bash
curl -X POST http://192.168.1.101/api/stop
```

**Response — `200 OK`**

```json
{"ok": true}
```

### `POST /api/test`

Request an LED test pattern. The handler accepts `solid` and `rainbow`; only `solid` currently produces a defined color.

#### Solid-color test

**Request body**

```json
{
  "mode": "solid",
  "color": {
    "r": 255,
    "g": 0,
    "b": 0
  }
}
```

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `mode` | string | Yes | Must be `"solid"` for this operation |
| `color` | object | Yes | RGB color object |
| `color.r` | JSON number | Yes | Red component |
| `color.g` | JSON number | Yes | Green component |
| `color.b` | JSON number | Yes | Blue component |

RGB values are normally integers in the range `0`–`255`, but the **current handler does not enforce this range or integer-only values**; it passes `valueint` to `app_send_test_solid()`.

When the command is processed, the same color is applied to all eight LED strips (100 LEDs each).

**Example**

```bash
curl -X POST http://192.168.1.101/api/test \
  -H "Content-Type: application/json" \
  -d '{"mode":"solid","color":{"r":255,"g":0,"b":0}}'
```

#### Rainbow test

**Status:** The handler calls `app_send_test_rainbow()`, but that function queues the same test command as `solid` without initializing its RGB fields. The application reads those fields as a solid color, so the resulting color is undefined and no rainbow animation is implemented.

**Request body**

```json
{
  "mode": "rainbow"
}
```

**Example**

```bash
curl -X POST http://192.168.1.101/api/test \
  -H "Content-Type: application/json" \
  -d '{"mode":"rainbow"}'
```

**Responses**

- `200 OK` — `{"ok":true}`
- `400 Bad Request` — `{"ok":false}` if the JSON is invalid, `mode` is not a string, or a required RGB component for `solid` is not numeric

**Known limitation:** An unknown string `mode` currently returns `200 OK` without running a test, because the handler does not reject unsupported mode names.

### `POST /api/reset`

Reserved for device/application reset.

**Request**

```bash
curl -X POST http://192.168.1.101/api/reset
```

**Response — `200 OK`**

```json
{"ok": true}
```

**Status:** Not implemented. The handler currently only logs `reset` and returns success.

### `POST /api/upload`

Reserved for an upload operation using a supplied URL.

**Request body**

```json
{
  "url": "http://192.168.1.10:8000/firmware.bin"
}
```

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `url` | string | Yes | URL accepted by the handler for a future upload operation |

**Example**

```bash
curl -X POST http://192.168.1.101/api/upload \
  -H "Content-Type: application/json" \
  -d '{"url":"http://192.168.1.10:8000/firmware.bin"}'
```

**Responses**

- `200 OK` — `{"ok":true}` if a valid JSON string `url` is provided
- `400 Bad Request` — `{"ok":false}` if the body is invalid JSON or `url` is not a string

**Status:** Not implemented. The handler currently logs the URL; it does not download or install a file. The URL above is illustrative.

### `POST /api/update`

Request an OTA firmware update. The handler calls `app_send_update()`, which copies the URL and attempts to queue an update command. The application task then downloads and installs the firmware using `esp_https_ota()`.

**Request body**

```json
{
  "url": "https://ota.example.com/toy.bin"
}
```

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `url` | string | Yes | URL of an ESP32 application firmware image; use an HTTPS URL reachable by the device |

**Example**

```bash
curl -X POST http://192.168.1.101/api/update \
  -H "Content-Type: application/json" \
  -d '{"url":"https://ota.example.com/toy.bin"}'
```

**Responses**

- `200 OK` — `{"ok":true}` if `url` is a JSON string; this acknowledges the request, not completion of the update
- `400 Bad Request` — `{"ok":false}` if the body is invalid JSON or `url` is not a string

**Behavior and limitations**

- Supply an application image such as the built `toy.bin`, not a merged flash image such as `merged.bin`.
- The handler only checks that `url` is a string. It does not reject empty strings or validate the URL scheme, reachability, or firmware image before returning success.
- The OTA HTTP client uses the ESP certificate bundle for TLS verification and a `10000` ms HTTP client timeout; this is not an overall update deadline.
- The OTA operation runs synchronously inside the application task, so other queued application commands wait until it finishes.
- On success, the device calls `esp_restart()`. On failure, it logs the error and continues processing commands without restarting.
- The HTTP response does not include the OTA result. Neither `/api/status` nor another registered endpoint reports update progress or completion; inspect device logs for the result.

## Current implementation notes

- JSON requests are buffered in a `char buf[256]`. A JSON request body must be **1–255 bytes**; empty or larger bodies are rejected with `400 Bad Request` for the endpoints that call `recv_json()`.
- No authentication or authorization is implemented in the shown HTTP handlers; restrict device network access as appropriate.
- The shown handlers do not explicitly validate the request `Content-Type` header.
- `POST /api/pause`, `/api/reset`, and `/api/upload` acknowledge requests but do not perform their named operations yet.
- `POST /api/play` does not verify scheduler success. Error handling and request validation may change in later versions.
