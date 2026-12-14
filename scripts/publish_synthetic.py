from __future__ import annotations

import argparse
import base64
import hashlib
import json
import subprocess
import time
import zipfile
from pathlib import Path


def canonical(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--private-key", type=Path, required=True)
    args = parser.parse_args()
    if args.repository != "julianomnunes/roteirizador-distribution" or not args.tag.startswith("synthetic-qualification-"):
        raise SystemExit("Synthetic publisher is restricted to the qualification repository and tags.")
    args.out.mkdir(parents=True, exist_ok=True)
    package = args.out / "synthetic-package.zip"
    with zipfile.ZipFile(package, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("QUALIFICATION_ONLY.txt", "Synthetic test data. Not a product artifact.\n")
    materials = args.out / "materials-synthetic.zip"
    with zipfile.ZipFile(materials, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, body in {
            "manual/README.txt": "Synthetic manual placeholder.\n",
            "notices/NOTICE.txt": "Synthetic notices placeholder.\n",
            "sources/README.txt": "No product source included. Synthetic placeholder only.\n",
        }.items():
            archive.writestr(name, body)
    now = int(time.time())
    payload = {
        "product": "synthetic-distribution", "channel": "qualification", "version": "0.0.0",
        "notes": "Synthetic automated publication qualification only. Not a product offer.",
        "url": f"https://github.com/{args.repository}/releases/download/{args.tag}/{package.name}",
        "sha256": hashlib.sha256(package.read_bytes()).hexdigest(), "size": package.stat().st_size,
        "published": now, "expires": now + 7 * 86400,
    }
    signature_path = args.out / "signature.bin"
    canonical_path = args.out / "canonical.json"
    canonical_path.write_bytes(canonical(payload))
    subprocess.run(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", str(args.private_key), "-in", str(canonical_path), "-out", str(signature_path)], check=True)
    envelope = {"payload": payload, "signature": base64.b64encode(signature_path.read_bytes()).decode("ascii")}
    manifest = args.out / "manifest.json"
    manifest.write_text(json.dumps(envelope, indent=2, ensure_ascii=True) + "\n", encoding="ascii")
    checksums = args.out / "checksums.sha256"
    checksums.write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in (package, materials, manifest)), encoding="ascii")
    (args.out / "release-notes-synthetic.md").write_text(
        "Synthetic infrastructure qualification only. Contains no application, installer, production data, or product credential.\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
