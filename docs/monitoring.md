# Understanding network quality

A quality graph answers a specific question about one measurement path. Select a row in **Quality → Summary → Path comparison** to see that target's measurements. Hover the timeline, touch it, or focus a row and use the arrow keys to compare timestamps.

## Sources

| Source and target | What the measurement covers |
| --- | --- |
| Browser → Dashboard | An on-demand HTTP round trip from this browser, including tunnels and any proxy |
| Server → Router | ICMP between the separate host and the configured router IP |
| Router → Next hop | ICMP from the router to a gateway learned from an active interface |
| Router → Resolver | A DNS query from the router to a resolver advertised on an active interface |
| Server → Target | A check from the server's network namespace. Container routes, VPNs and policy routing can affect this path |
| Wi-Fi station | Signal and negotiated RX/TX rates reported by the access point for that MAC address |

The dashboard uses reported routes and netifd data. It does not assume that the interface named `wan` is active. Internet, Ethernet, Wi-Fi and tunnel interfaces may coexist. Missing or link-local next hops can leave a path unavailable. A label showing an interface identifies where an address was discovered. The operating system still decides the outgoing route.

**No fixed external test servers.** Default checks use the router and its discovered gateways and DNS servers. On the server, ICMP uses datagram sockets or the system ping utility where permitted. The router helper runs a fixed set of checks. It does not accept arbitrary remote command strings or client-selected router destinations. Overlapping container and upstream address ranges can break server-to-gateway checks even when a check from the router succeeds.

**Custom checks.** Enter a numeric address under **Quality → Targets**. Choose a system that you control or have permission to check. Separate-host custom targets originate on the server. Public unicast addresses and appropriate discovered targets are eligible. Add specific private addresses with `LANTERN_PROBE_ALLOW` when needed. Loopback, link-local and multicast destinations are excluded. Native targets originate on the router. The server allows up to eight custom targets, the router up to six.

- **ICMP** measures echo reply time. A target may rate-limit echo or ignore it.
- **DNS** measures a root NS query to the selected resolver. No browsing domains are used.
- **TCP** measures a connection to the selected port.
- **HTTP and HTTPS** send HEAD to `/` on the standard port. No redirect is followed. Responses of 400 or above count as failures. HTTPS checks the certificate against the entered IP, so a certificate valid only for a DNS name will fail.
- **Traceroute** is a short, on-demand path check when the installed tools support it. A missing hop alone is inconclusive.

## Reading an incident

1. Select the time window containing the interruption. Red indicates a failed check within that bucket, amber a successful check at or above 150 ms, green successful checks below the threshold and gray missing data.
2. Compare paths. If the host-to-router path stays steady while the router's next hop degrades, inspect the uplink. If one client struggles while those checks look healthy, inspect its station signal and PHY rates in **Devices**.
3. Compare the upstream Wi-Fi client with the downstream AP under **Quality → Wireless** when a radio is doing both jobs. Look for coincident signal dips, channel activity and TX retry bursts. A busy channel or a retry counter alone cannot establish packet loss.
4. Inspect events and the interface's RX/TX peaks. Test an appropriate application endpoint separately if the gateway is healthy. A browser check through a VPN also includes that VPN's route.

A server cannot directly measure an uninstrumented phone's application latency. It sees the paths it probes and the station information provided by the router. A station roaming to a different network may disappear from the router's view.

## Calculations

The status page refreshes every 2 seconds by default while visible. Its interval is independent of background history. Samples are scheduled every 5 seconds on a server and every 10 seconds on a router. Slow checks can extend the interval. A closed browser does not stop the collector.

- The failure fraction uses failed checks divided by all completed attempts. Unsupported probes and missing samples are excluded. Packet loss is the label for ICMP only.
- The latency graph uses each bucket's maximum. Averages are weighted by the number of successes. P50/P95/P99 and successive delay variation appear only when samples have not been combined. The 150 ms indicator is a simple threshold.
- Three consecutive failures, high latency readings or wireless client RSSI readings below −75 dBm trigger events. Interface state changes are recorded immediately. Recovery is recorded on a subsequent good observation. The UI returns up to 100 events per time window.
- Throughput comes from counter deltas over elapsed time. Large gaps, counter resets and reboots can leave gaps in totals. RX and TX follow the selected device's perspective. Summing a bridge and its members may double count traffic.
- A DHCP lease alone does not prove an active client. A current Wi-Fi association or a reachable neighbor is stronger evidence. Changing a randomized MAC can create a separate entry.

## Retention and privacy

| Deployment | Storage |
| --- | --- |
| Setup wizard / Compose | SQLite in the data directory with WAL. Recent raw samples, five-minute summaries after about an hour, 30-day metric retention, 90-day event cleanup. The UI displays windows up to 30 days |
| Preconfigured host without a database | In-process SQLite with about one hour of samples and events. Restart clears the data and probe preferences |
| On-router default | Rolling blocks in `/tmp/lanternwrt`. The visible history is one hour. A reboot clears it |
| On-router external mount | Completed five-minute summaries on the configured device with day-based cleanup and a 30-day viewing window |

Raw samples include network device identifiers and station metrics keyed by MAC. Probe identifiers can include IP addresses. Native probe preferences live in `/etc/lanternwrt/targets.json`. Browser aliases, language, theme and refresh interval use local storage. QR codes are generated in the browser from a manually entered passphrase. The dashboard does not read the saved Wi-Fi passphrase into the browser.

Keep backups and data volumes private. The history is local to the installation. Deleting a custom target stops future checks but does not erase older measurements already retained under that target's identifier.
