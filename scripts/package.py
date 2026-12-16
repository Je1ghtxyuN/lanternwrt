"""Assemble a portable IPK, the APK input tree and the static public demo."""

import gzip
import hashlib
import io
import shutil
import sys
import tarfile
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "lanternwrt/static"
OUT = ROOT / "build"
NATIVE = ROOT / "openwrt"
VERSION = "2.0.0"
DEPENDS = "uhttpd rpcd ucode ucode-mod-fs ucode-mod-ubus ucode-mod-uci"
POST = """#!/bin/sh
[ -n "$IPKG_INSTROOT" ] && exit 0
/etc/init.d/lanternwrt enable
/etc/init.d/lanternwrt running && /etc/init.d/lanternwrt restart || /etc/init.d/lanternwrt start
"""
PRE = """#!/bin/sh
[ -n "$IPKG_INSTROOT" ] && exit 0
/etc/init.d/lanternwrt stop
/etc/init.d/lanternwrt disable
exit 0
"""


def write(path, content, executable=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    path.chmod(0o755 if executable else 0o644)


def archive(root):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w", format=tarfile.GNU_FORMAT) as tar:
        for file in sorted(root.rglob("*")):
            info = tar.gettarinfo(str(file), "./" + file.relative_to(root).as_posix())
            info.uid = info.gid = info.mtime = 0
            info.uname = info.gname = "root"
            if file.is_dir():
                tar.addfile(info)
            else:
                with file.open("rb") as src:
                    tar.addfile(info, src)
    return gzip.compress(data.getvalue(), mtime=0)


def build(work):
    OUT.mkdir(exist_ok=True)
    sys.path.insert(0, str(ROOT))
    from lanternwrt.router import restricted_read_script

    helpers = work / "helpers"
    for dest, source in (
        ("gateway", "gateway.sh"),
        ("rpc.uc", "router-gateway.uc"),
        ("probe.uc", "router-probe.uc"),
    ):
        write(helpers / ("lanternwrt-" + dest), (ROOT / "lanternwrt" / source).read_text())
    write(helpers / "lanternwrt-status", restricted_read_script())
    for path in helpers.iterdir():
        path.chmod(0o600)
    write(helpers / "lanternwrt-LICENSE", (ROOT / "LICENSE").read_text())
    (OUT / "lanternwrt-gateway.tar.gz").write_bytes(archive(helpers))
    tree = work / "apk"
    data = tree / "data"
    assets = data / "www/lantern"
    notices = (ROOT / "LICENSE").read_text() + "\n" + (ROOT / "THIRD_PARTY_NOTICES.txt").read_text()
    write(data / "usr/share/lanternwrt/NOTICE", notices)
    assert (STATIC / "assets").is_dir(), "Build web first"
    shutil.copytree(STATIC, assets)
    # Never ship demo fixtures on flash.
    for item in (assets / "assets").glob("demo-*.js"):
        item.unlink()
    write(assets / "runtime.json", '{"mode":"native"}\n')
    probe = (ROOT / "lanternwrt/router-probe.uc").read_text()
    radio = probe[probe.index("function command") : probe.index("function router_metrics")]
    parts = [(NATIVE / "core.uc").read_text(), radio]
    parts.extend((NATIVE / (name + ".uc")).read_text() for name in ("change", "monitor", "main"))
    write(data / "www/cgi-bin/lantern", "\n".join(parts), True)
    write(data / "etc/init.d/lanternwrt", (NATIVE / "lanternwrt.init").read_text(), True)
    write(data / "etc/config/lanternwrt", (NATIVE / "config").read_text())
    write(data / "usr/libexec/lanternwrt-sampler", (NATIVE / "sampler.sh").read_text(), True)
    write(tree / "postinst", POST, True)
    write(tree / "prerm", PRE, True)
    write(
        tree / "package.sh",
        f"""#!/bin/sh
set -eu
set -- mkpkg --files data --info name:lanternwrt --info version:{VERSION}-r1 \\
  --info arch:noarch --info "description:Local OpenWrt dashboard and network monitor" \\
  --info license:MIT --info "depends:{DEPENDS}" \\
  --script post-install:postinst --script post-upgrade:postinst --script pre-deinstall:prerm \\
  -o lanternwrt-{VERSION}-r1.apk
if [ -n "${{SIGNING_KEY:-}}" ]; then set -- "$@" --sign-key "$SIGNING_KEY"; fi
"${{APK:-apk}}" "$@"
""",
        True,
    )
    (OUT / "apk-input.tar.gz").write_bytes(archive(tree))
    control = work / "control"
    total = sum(p.stat().st_size for p in data.rglob("*") if p.is_file())
    write(
        control / "control",
        f"""Package: lanternwrt
Version: {VERSION}-1
Depends: {DEPENDS.replace(" ", ", ")}
Architecture: all
Installed-Size: {total}
Section: net
Priority: optional
Maintainer: LanternWrt
Description: Local OpenWrt dashboard and network monitor
""",
    )
    write(control / "conffiles", "/etc/config/lanternwrt\n")
    write(control / "postinst", POST, True)
    write(control / "prerm", PRE, True)
    ipk = work / "ipk"
    write(ipk / "debian-binary", "2.0\n")
    (ipk / "control.tar.gz").write_bytes(archive(control))
    (ipk / "data.tar.gz").write_bytes(archive(data))
    (OUT / f"lanternwrt_{VERSION}-1_all.ipk").write_bytes(archive(ipk))
    with ZipFile(OUT / "lanternwrt-demo.zip", "w", compression=ZIP_DEFLATED) as z:
        for p in sorted(STATIC.rglob("*")):
            if p.is_file() and p.name != "runtime.json":
                z.write(p, p.relative_to(STATIC))
        z.writestr("NOTICE.txt", notices)
        z.writestr("runtime.json", '{"mode":"demo"}\n')
    print(f"Router install, before filesystem compression and dependencies: {total:,} bytes")
    for name in (f"lanternwrt_{VERSION}-1_all.ipk", "lanternwrt-demo.zip", "lanternwrt-gateway.tar.gz"):
        print(hashlib.sha256((OUT / name).read_bytes()).hexdigest(), name)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        build(Path(tmp))
