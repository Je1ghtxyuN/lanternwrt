# Development and verification

## Source layout

| Path | Responsibility |
| --- | --- |
| `web/src/` | Vue 3 and TypeScript UI, responsive layouts, navigation, device model, charts and simulated API |
| `lanternwrt/static/` | Generated assets served by Python and embedded into the native packages |
| `lanternwrt/server.py` and `access.py` | Same-origin API, operator enrollment, credential storage and pending changes |
| `lanternwrt/router.py`, `telemetry.py` and `configuration.py` | SSH adapter, field filtering and typed changes |
| `lanternwrt/monitor.py` and `probes.py` | SQLite history, time buckets, event transitions and bounded probes |
| `lanternwrt/gateway.sh` and `router-*.uc` | Optional Dropbear forced command, scoped RPC and router-side checks |
| `openwrt/` | Native CGI, rpcd transactions and procd sampler |
| `scripts/` | Archive assembly, structural checks and disposable guest testing |

The same UI uses three adapters. The service uses JSON over HTTP with GET reads and POST writes. The on-router build uses same-origin JSON POSTs under `/cgi-bin/lantern/`. The demo loads a local fixture. Each distribution sets its own `runtime.json`. Opening the standalone HTML selects the demo adapter without making any request.

## Build from source

Use Node.js 24, npm and Python with SQLite and scrypt support. The built frontend is checked in so a router or Python host does not need Node.js. Regenerate it after editing the UI. Never edit the hashed bundles by hand.

```sh
cd web
npm ci
npm run build
npm run offline
cd ..
python3 -m unittest discover -s tests
python3 scripts/package.py
python3 scripts/check_build.py
```

Run `python3 -m lanternwrt.server` for the local demo. During development, `npm run dev` in `web/` proxies the API to port 8787. Use a demo or disposable router as the development backend. Use `npm run format` to apply the checked-in Prettier preferences.

### Router packages

The package script writes an architecture-independent IPK, an APK input tree, the SSH gateway archive and a static demo ZIP under `build/`. It embeds the radio helper shared with the server deployment. Build the APK using an apk-tools v3 host with `mkpkg` installed.

```sh
mkdir -p build/apk
tar -xzf build/apk-input.tar.gz -C build/apk
(cd build/apk && sh package.sh)
cp build/apk/lanternwrt-*.apk build/
python3 scripts/check_build.py --release
(cd build && sha256sum -c SHA256SUMS)
```

The generated script supports `APK` for a custom executable and `SIGNING_KEY` for a locally managed signing key. Keep signing material outside the checkout. The release check validates the package tree and computes checksums. Test an actual APK install before distribution. Publishing a checksum helps detect a mismatched file. It does not replace a trusted signature.

### Browser tests

Run the demo in one terminal and Playwright in another. Tests use a locally installed Chrome by default. To use bundled Chromium set `CHROME_CHANNEL=chromium` and run `npx playwright install chromium` first.

```sh
# Terminal 1, from the repository root
python3 -m lanternwrt.server --port 18885

# Terminal 2
cd web
npm test -- demo.spec.ts offline.spec.ts
node screens.mjs
```

Screenshots use fictional network identifiers. Do not commit screenshots, fixtures or traces from a personal network. The opt-in live smoke test takes `LIVE_READONLY_URL` and blocks every non-GET API request. It expects a deployment with discoverable physical ports and Wi-Fi. Set `EXPECT_WRITES=1` to check that editors open without submitting changes. This test requires an authorized preconfigured backend.

### Disposable guest tests

The native regression helper uses two isolated x86/64 QEMU guests forwarded only to `127.0.0.1`. The HTTP ports are 22480 and 22580. Use throwaway snapshots, install the respective package, and provide a permission-restricted file containing the shared test password. Never use production credentials. The write test expects a default `lan` and no existing test entries. It rejects a non-QEMU board and tests reservation and route changes, manual rollback, confirmation, conflicts, removal and timeout recovery.

```sh
python3 scripts/openwrt_lab.py --secret-file "$LAB_SECRET_FILE" --exercise-writes
cd web
LAB_SECRET_FILE="$LAB_SECRET_FILE" npm test -- native.spec.ts
```

The native browser test expects an active ICMP target and the QEMU host reachable at `10.0.2.2`. The optional `setup.spec.ts` uses a separate disposable setup-mode instance on `127.0.0.1:18888` with a connected test router, editing enabled and `LAB_ADMIN_FILE` set. It exercises a failed re-authentication, read-only mode, re-enabling editing and logout.

## Release test matrix

| Environment | Verified coverage |
| --- | --- |
| OpenWrt 24.10.5 x86/64, QEMU | IPK installation, sampler, authentication, history, ICMP, DHCP reservation and route transactions, automatic rollback |
| OpenWrt 25.12.6 x86/64, QEMU | APK installation and removal, same native checks, SSH host pinning, restricted gateway and enrollment |
| Kwrt 25.12.0 on 360 T7 with a separate Linux Docker host | Physical ports, AP and STA telemetry, Wi-Fi survey data, host and router probes, stored history, authenticated private access and opening editors. No live network changes during release checks |
| Chrome | 320, 390, 768, 980 and 1440 px viewports, English and Simplified Chinese, themes, reduced motion, keyboard tabs, dialogs, fixture rollback and offline QR generation |

The package files contain no CPU-specific executable. This test matrix does not cover every ARM board, vendor fork, driver or package set. External storage fallback was exercised with a temporary mount on the guests. Long-term database behavior was checked with synthetic data.

## Design references

The [OpenWrt configuration generator](https://github.com/openwrt/openwrt/blob/main/package/base-files/files/bin/config_generate) illustrates how a device can back separate IPv4 and IPv6 interfaces. [UniFi port management](https://help.ui.com/hc/en-us/articles/33402927617047-UniFi-Switch-Settings) and [GL.iNet connection types](https://docs.gl-inet.com/router/en/4/interface_guide/internet/) informed the split between Ethernet hardware, logical interfaces and the active route. LanternWrt derives the visible topology from the current device. Its quality view compares time-aligned checks, with the source of each probe shown explicitly.
