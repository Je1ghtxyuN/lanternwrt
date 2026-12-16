<p align="center"><img src="web/public/lantern.svg" width="76" alt=""></p>
<h1 align="center">LanternWrt</h1>

<p align="center">An OpenWrt dashboard for everyday changes and network troubleshooting.</p>

<p align="center"><a href="README.zh-CN.md">简体中文</a> · <a href="https://github.com/Je1ghtxyuN/lanternwrt/releases/latest">Download</a> · <a href="https://github.com/Je1ghtxyuN/lanternwrt/releases/latest/download/lanternwrt-demo.html">Offline demo</a> · <a href="docs/deployment.md">Deployment</a> · <a href="LICENSE">MIT</a></p>

![LanternWrt overview with traffic, link quality, Ethernet ports and system resources](docs/images/overview.png)

LanternWrt maps physical ports to logical interfaces, tracks network quality while your browser is closed and lets you review common configuration changes before applying them. It runs directly on OpenWrt or on a separate host. Keep LuCI available for advanced administration.

**Try it without a router.** Download [lanternwrt-demo.html](https://github.com/Je1ghtxyuN/lanternwrt/releases/latest/download/lanternwrt-demo.html) and open it locally. Switch between a wired router and a wireless relay. The demo uses simulated data and discards changes when you reload.

## Explore

| [Interfaces](docs/images/interfaces.png) | [Quality](docs/images/quality.png) |
| --- | --- |
| ![Ethernet ports and logical interfaces](docs/images/interfaces.png) | ![Probe timelines and network events](docs/images/quality.png) |

- **Overview** shows RX/TX, packet loss, system load, the default route and negotiated port speeds.
- **Devices** combines DHCP leases, neighbor entries and associated Wi-Fi stations. Inspect a client's signal and PHY rates, assign a browser-local alias or create an IPv4 reservation.
- **Quality** aligns checks from different sources on one timeline. Inspect high latency, timeouts, interface changes and recovery alongside traffic, CPU and wireless data.
- **Traffic** shows transfer totals and peak rates for the selected network device.
- **Network** groups Wi-Fi by radio and separates Ethernet ports, bridges, logical interfaces and system interfaces. Controls adapt to the reported capabilities.
- **Settings** includes English, Simplified Chinese, light and dark themes, and a 2–30 second status refresh interval. The interface respects reduced motion.

[Wi-Fi](docs/images/wifi.png) · [Devices](docs/images/devices.png) · [Mobile](docs/images/mobile.png) · [Dark theme](docs/images/dark.png)

## Choose an installation

| | Separate host | On the router |
| --- | --- | --- |
| Best fit | Server, NAS, VM or small router flash | A single router with room for the package and dependencies |
| Runtime | Docker Compose or Python 3.10+ and OpenSSH | uHTTPd, rpcd and ucode |
| Sign-in | Local dashboard administrator in setup mode | Existing router root account through rpcd |
| Sampling | Every 5 seconds by default | Every 10 seconds by default |
| History | SQLite in the data volume, up to 30 days | Last hour in RAM, optional 30-day archive on a mounted volume |
| Checks | ICMP, DNS, TCP, HTTP(S), optional traceroute | ICMP, DNS, TCP, optional traceroute |

### Docker Compose

```sh
git clone https://github.com/Je1ghtxyuN/lanternwrt.git
cd lanternwrt
docker compose up -d --build
```

Open [127.0.0.1:8787](http://127.0.0.1:8787/). For a remote host, first run `ssh -N -L 8787:127.0.0.1:8787 dashboard-host` on your computer. The default port is bound to loopback.

1. Create a dashboard password and enter the router's SSH address and port.
2. Verify the displayed host fingerprint through a trusted channel. For a scoped key, install the [restricted gateway](docs/deployment.md#restricted-ssh-gateway) before selecting it in the wizard.
3. Append the displayed authorization line to the router's authorized keys. Preserve existing keys. A plain root key grants full shell access even if dashboard edits are disabled.
4. Connect in read-only mode or opt into editing. Later, use **Settings → Connection → Change permissions** and confirm with the dashboard password.

The repository includes the built frontend. [Python, SSH profiles, remote access and upgrades](docs/deployment.md) are also supported.

### OpenWrt package

Get the package for your package manager and `SHA256SUMS` from the [same release](https://github.com/Je1ghtxyuN/lanternwrt/releases/latest). Check the file against its digest before copying it to `/tmp` on your router. Use **one** matching command.

```sh
# OpenWrt 24.10 with opkg
opkg install /tmp/lanternwrt_2.0.0-1_all.ipk

# OpenWrt 25.12 with apk
apk add --allow-untrusted /tmp/lanternwrt-2.0.0-r1.apk
```

These standalone packages are unsigned. The APK command permits the local artifact for that invocation. Use only a package you trust or [build your own](docs/development.md). Open `/lantern/` on the router's management origin over HTTPS or a trusted tunnel. Sign in with the router account. LuCI keeps its own URL. See [router prerequisites, storage and removal](docs/deployment.md#on-router-installation).

## Make a change

| Page | Supported edits |
| --- | --- |
| Interfaces | Existing static IPv4/IPv6, DHCP, DHCPv6 and PPPoE interfaces |
| Wi-Fi | Existing AP SSID, supported personal passphrases and enabled state |
| DHCP / DNS | IPv4 pools, lease time, upstream DNS addresses and single-MAC IPv4 reservations |
| Firewall | IPv4 TCP/UDP port forwards. Zones and other rules are viewable |
| Routes | IPv4 and IPv6 static routes |

Review the diff, apply, check connectivity and choose **Keep changes** or **Revert**. Unconfirmed changes use rpcd's 60-second rollback. Use a wired connection or another management path when changing the Wi-Fi or address you are using. Monitoring preferences and browser-local settings take effect separately.

## Interpreting the data

- A port can carry several interfaces. For example, `wan` and `wan6` may share one Ethernet socket. A Wi-Fi client can provide the default route without a cable in WAN.
- A gateway check measures that hop. It cannot establish whether a particular app or external service is healthy. Compare several targets and check the source of each measurement. Missing samples remain gaps.
- Signal, channel utilization, retries, station rates and physical port mappings depend on the firmware and driver. A Wi-Fi PHY rate is a radio link rate. Actual transfers are shown under **Traffic**.
- Monitoring stores interface counters, timings, event names and station metrics keyed by MAC. It does not record browsing history or packet payloads. Keep the data volume private.

See [monitoring and privacy](docs/monitoring.md) for sampling, retention and target restrictions.

## Compatibility and contributing

The on-router packages have been exercised in x86/64 OpenWrt 24.10.5 and 25.12.6 guests. The separate-host deployment has also been tested against Kwrt 25.12.0 on a 360 T7. Hardware-specific port mappings and radio counters vary. See the [test matrix and development guide](docs/development.md).

When reporting a problem, include the firmware, deployment mode and steps to reproduce. Redact network identifiers and credentials. For sensitive reports, use the repository's private security reporting option if available.

[MIT License](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.txt)
