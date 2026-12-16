"""Check public artifacts using only the standard library. Write sums after APK assembly."""

import argparse
import hashlib
import io
import json
import re
import tarfile
from zipfile import ZipFile

from package import OUT, STATIC, VERSION


def verify(value, message):
    if not value:
        raise RuntimeError(message)


def check():
    ipk = OUT / f"lanternwrt_{VERSION}-1_all.ipk"
    preview = OUT / "lanternwrt-demo.html"
    demo = OUT / "lanternwrt-demo.zip"
    gateway = OUT / "lanternwrt-gateway.tar.gz"
    verify(json.loads((STATIC / "runtime.json").read_text()) == {"mode": "server"}, "Invalid server manifest")
    for source in re.findall(r'(?:href|src)="\./([^"]+)"', (STATIC / "index.html").read_text()):
        verify((STATIC / source).is_file(), f"Missing {source}")
    with tarfile.open(ipk) as package:
        data = package.extractfile("./data.tar.gz").read()
    with tarfile.open(fileobj=io.BytesIO(data)) as files:
        names = files.getnames()
        verify(
            not any("demo-" in f or ".." in f or f.startswith("/") for f in names), "Unsafe IPK or fixture"
        )
        for filename in ("www/cgi-bin/lantern", "etc/init.d/lanternwrt", "usr/libexec/lanternwrt-sampler"):
            entry = files.getmember("./" + filename)
            verify(entry.mode & 0o111 and entry.uid == 0, filename)
        verify(
            json.load(files.extractfile("./www/lantern/runtime.json")) == {"mode": "native"},
            "Invalid router runtime",
        )
        for f in STATIC.rglob("*"):
            if f.is_file() and f.name != "runtime.json" and not f.name.startswith("demo-"):
                verify(
                    files.extractfile("./www/lantern/" + f.relative_to(STATIC).as_posix()).read()
                    == f.read_bytes(),
                    f.name,
                )
    with ZipFile(demo) as files:
        verify(files.testzip() is None, "Corrupt demo ZIP")
        verify(json.loads(files.read("runtime.json")) == {"mode": "demo"}, "Invalid demo runtime")
        verify(any(n.startswith("assets/demo-") for n in files.namelist()), "Missing demo chunk")
    with tarfile.open(gateway) as files:
        expected = {"./lanternwrt-" + k for k in ("gateway", "rpc.uc", "probe.uc", "status", "LICENSE")}
        verify(set(files.getnames()) == expected, "Unexpected gateway content")
        verify(all(f.isfile() and f.uid == 0 for f in files), "Invalid gateway metadata")
    html = preview.read_text()
    verify(
        'src="./assets/' not in html and 'href="./assets/' not in html and 'id="licenses"' in html,
        "Invalid offline preview",
    )
    print("IPK, runtime manifests, SSH helpers, demo ZIP and single-file preview verified")
    return [ipk, preview, demo, gateway]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", action="store_true", help="Include the tested APK and create SHA256SUMS")
    args = parser.parse_args()
    items = check()
    if args.release:
        apk = OUT / f"lanternwrt-{VERSION}-r1.apk"
        verify(apk.read_bytes()[:3] == b"ADB", "Missing APK v3 artifact")
        items.append(apk)
        (OUT / "SHA256SUMS").write_text(
            "".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in sorted(items))
        )
        print("Wrote SHA256SUMS for", len(items), "release files")
