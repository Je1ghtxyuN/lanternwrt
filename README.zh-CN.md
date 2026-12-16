<p align="center"><img src="web/public/lantern.svg" width="76" alt=""></p>
<h1 align="center">LanternWrt</h1>

<p align="center">一个面向日常管理和网络排查的 OpenWrt 面板。</p>

<p align="center"><a href="README.md">English</a> · <a href="https://github.com/Je1ghtxyuN/lanternwrt/releases/latest">下载</a> · <a href="https://github.com/Je1ghtxyuN/lanternwrt/releases/latest/download/lanternwrt-demo.html">离线演示</a> · <a href="docs/deployment.md">部署指南</a> · <a href="LICENSE">MIT</a></p>

![LanternWrt 深色模式总览](docs/images/dark.png)

LanternWrt 可以查看每个网口关联的逻辑接口、回看网络波动、修改常用配置。关闭浏览器后仍会继续采样。可以直接安装在路由器上，也可以部署到独立主机。需要高级配置时，仍可使用 LuCI。

**无需连接路由器即可体验。** 下载 [lanternwrt-demo.html](https://github.com/Je1ghtxyuN/lanternwrt/releases/latest/download/lanternwrt-demo.html) 后在浏览器打开。演示可以切换有线路由和无线中继，所有数据和修改都在本地模拟，刷新后配置重置。

## 界面

| [接口](docs/images/zh.png) | [网络质量](docs/images/quality-zh.png) |
| --- | --- |
| ![物理网口与逻辑接口](docs/images/zh.png) | ![路径对比与网络事件](docs/images/quality-zh.png) |

- **总览**显示实时流量、网络质量、系统资源、默认路由和网口协商速率。
- **设备**合并 DHCP 租约、邻居表和已关联的 Wi-Fi 站点。可查看单台设备的信号及链路速率、设置本机别名、添加 IPv4 静态租约。
- **网络质量**将不同来源的探测对齐到同一时间轴。点开延迟升高、超时、接口断开和恢复事件，可以对照当时的流量、CPU 和无线信号。
- **流量**按网络设备显示收发总量和峰值速率。
- **网络**区分物理端口、网桥、逻辑接口和系统接口，Wi-Fi 按射频设备分组。可用功能由固件和硬件决定。
- **设置**支持英文和简体中文、浅色和深色外观、2–30 秒状态刷新间隔，并遵循系统的减少动态效果偏好。

[Wi-Fi](docs/images/wifi.png) · [设备列表](docs/images/devices.png) · [手机界面](docs/images/mobile.png) · [浅色总览](docs/images/overview.png)

## 选择安装方式

| | 独立主机版 | 路由器本机版 |
| --- | --- | --- |
| 适用场景 | 有服务器、NAS、虚拟机，或路由器闪存紧张 | 只有路由器，且有足够空间安装软件和依赖 |
| 运行环境 | Docker Compose，或 Python 3.10+ 和 OpenSSH | uHTTPd、rpcd、ucode |
| 登录 | 初始化向导创建的面板管理员 | 通过 rpcd 使用现有路由器 root 账户 |
| 采样 | 默认每 5 秒 | 默认每 10 秒 |
| 历史记录 | 数据卷内的 SQLite，可回看 30 天 | 默认用内存保留近 1 小时，外接存储可保留 30 天 |
| 探测 | ICMP、DNS、TCP、HTTP(S)，可选 traceroute | ICMP、DNS、TCP，可选 traceroute |

### Docker Compose

```sh
git clone https://github.com/Je1ghtxyuN/lanternwrt.git
cd lanternwrt
docker compose up -d --build
```

在浏览器打开 [127.0.0.1:8787](http://127.0.0.1:8787/)。默认只监听本机回环地址。如果部署在远程主机，先在电脑上运行 `ssh -N -L 8787:127.0.0.1:8787 dashboard-host`，将 `dashboard-host` 换成对应的 SSH 别名。

1. 创建面板管理员密码，输入路由器 SSH 地址和端口。
2. 通过可信渠道核对路由器的主机指纹。要限制面板密钥的权限，先安装[受限 SSH 网关](docs/deployment.md#restricted-ssh-gateway)，再勾选向导中的对应选项。
3. 把向导显示的**完整一行**追加到路由器已有的 SSH 授权密钥中，保留原有密钥。直接把普通公钥授权给 root，即使关闭面板编辑，密钥仍有完整的 shell 权限。
4. 连接时可以选只读或启用编辑。之后在「设置 → 连接 → 更改权限」输入面板密码即可切换。

仓库已包含编译好的前端。其他方式见 [Python、SSH 配置、远程访问与升级](docs/deployment.md)。

### OpenWrt 安装包

从[同一发布版本](https://github.com/Je1ghtxyuN/lanternwrt/releases/latest)下载对应的安装包和 `SHA256SUMS`，核对摘要后把安装包复制到路由器 `/tmp`。根据包管理器选择一条命令。

```sh
# OpenWrt 24.10，opkg
opkg install /tmp/lanternwrt_2.0.0-1_all.ipk

# OpenWrt 25.12，apk
apk add --allow-untrusted /tmp/lanternwrt-2.0.0-r1.apk
```

独立安装包未签名。上面的 APK 命令仅在本次安装时放行未签名包，请确认来源可信，也可[自行构建](docs/development.md)。通过 HTTPS 或可信隧道访问路由器管理地址下的 `/lantern/`，用现有路由器账户登录。LuCI 原入口保留。

默认历史记录位于 `/tmp` 中，路由器重启后清空。若已有独立挂载的 `/mnt/data`，可以开启外接存储归档。

```sh
uci set lanternwrt.monitor.mount='/mnt/data'
uci commit lanternwrt
/etc/init.d/lanternwrt restart
```

只有检测到该路径确实是挂载点才会写入归档。只读模式可通过 `uci set lanternwrt.main.write='0'` 和 `uci commit lanternwrt` 启用。详见[安装、存储与卸载](docs/deployment.md#on-router-installation)。

## 可编辑范围

| 页面 | 支持的操作 |
| --- | --- |
| 接口 | 编辑已有静态 IPv4／IPv6、DHCP、DHCPv6 和 PPPoE 接口 |
| Wi-Fi | 修改已有 AP 的 SSID、支持的个人模式密码和启用状态 |
| DHCP / DNS | IPv4 地址池、租期、上游 DNS 地址、单 MAC 的 IPv4 静态租约 |
| 防火墙 | 管理 IPv4 TCP／UDP 端口转发，查看区域与其他规则 |
| 路由 | 新增、编辑或删除 IPv4 和 IPv6 静态路由 |

检查差异后点击「应用」，确认连接正常再点「保留更改」，也可主动「回退」。未确认的配置由 rpcd 在 60 秒后自动回退。修改当前使用的 Wi-Fi 或管理地址时，建议保留有线或其他管理路径。监测偏好与浏览器设置单独生效。

## 怎样看数据

- 同一物理网口可对应多个逻辑接口。例如 `wan` 和 `wan6` 可以共用一个 WAN 口。使用无线客户端作为上游时，即使 WAN 没插网线也可能存在默认路由。
- 网关探测只反映到该网关的路径。分析具体应用卡顿时，先看探测来源，再对比不同目标和设备信号。缺少样本的时段保留为空白。
- 信号、信道占用、重试、站点速率和网口映射取决于驱动及固件。Wi-Fi PHY 速率是无线链路的物理层速率，实际收发请看「流量」。
- 历史库记录接口计数、探测耗时、事件和按 MAC 标识的站点指标。不会记录浏览历史或抓取数据包内容。请妥善保护数据卷。

详细说明见[监测与隐私](docs/monitoring.md)。

## 兼容性和开发

路由器本机版已在 OpenWrt 24.10.5 和 25.12.6 的 x86/64 虚拟机中验证。独立主机版另在运行 Kwrt 25.12.0 的 360 T7 上验证了真实采集和页面。不同硬件的网口映射和无线统计可能不同，详见[测试矩阵与开发指南](docs/development.md)。

反馈问题时请提供固件版本、部署方式和复现步骤，移除网络标识与凭据。涉及敏感信息时请使用仓库提供的私密报告渠道。

[MIT 许可证](LICENSE) · [第三方声明](THIRD_PARTY_NOTICES.txt)
