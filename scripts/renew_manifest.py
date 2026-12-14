from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit


FIELDS = {"product", "channel", "version", "notes", "url", "sha256", "size", "published", "expires"}
TAG_RE = re.compile(r"^v?(\d{1,6}\.\d{1,6}\.\d{1,6})(?:-r(\d{1,6}))?$")
SAFE_ASSET_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,180}$")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def canonical(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def openssl_verify(public_key: Path, message: bytes, signature: bytes) -> None:
    with tempfile.TemporaryDirectory(prefix="distribution-manifest-verify-") as folder:
        root = Path(folder)
        (root / "canonical").write_bytes(message)
        (root / "signature").write_bytes(signature)
        subprocess.run(
            ["openssl", "pkeyutl", "-verify", "-rawin", "-pubin", "-inkey", str(public_key),
             "-in", str(root / "canonical"), "-sigfile", str(root / "signature")],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )


def openssl_sign(private_key: Path, message: bytes) -> bytes:
    with tempfile.TemporaryDirectory(prefix="distribution-manifest-sign-") as folder:
        root = Path(folder)
        (root / "canonical").write_bytes(message)
        subprocess.run(
            ["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", str(private_key),
             "-in", str(root / "canonical"), "-out", str(root / "signature")],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return (root / "signature").read_bytes()


def parse_envelope(path: Path) -> dict:
    envelope = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    if set(envelope) != {"payload", "signature"} or not isinstance(envelope["payload"], dict):
        raise ValueError("manifest envelope is incompatible")
    return envelope


def payload_asset(payload: dict, *, repository: str, tag: str, expected_product: str) -> str:
    allowed_channels = {"beta", "stable"}
    if tag.startswith("synthetic-qualification-"):
        allowed_channels.add("qualification")
    if (set(payload) != FIELDS or payload["product"] != expected_product
            or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", payload["product"])
            or payload["channel"] not in allowed_channels):
        raise ValueError("manifest payload is incompatible")
    if not isinstance(payload["version"], str) or not isinstance(payload["notes"], str):
        raise ValueError("manifest version or notes are invalid")
    parsed_tag = TAG_RE.fullmatch(tag)
    if tag.startswith("synthetic-qualification-"):
        if payload["version"] != "0.0.0":
            raise ValueError("synthetic release must use the synthetic version")
    elif not parsed_tag or parsed_tag.group(1) != payload["version"]:
        raise ValueError("release tag and manifest version disagree")
    if any(type(payload[name]) is not int for name in ("published", "expires", "size")):
        raise ValueError("manifest numeric fields are invalid")
    if payload["size"] <= 0 or payload["expires"] <= payload["published"] or payload["expires"] - payload["published"] > 31 * 86400:
        raise ValueError("manifest size or validity interval is invalid")
    if not re.fullmatch(r"[0-9a-f]{64}", payload["sha256"]):
        raise ValueError("manifest digest is invalid")
    parts = urlsplit(payload["url"])
    expected_prefix = f"/{repository}/releases/download/{tag}/"
    if parts.scheme != "https" or parts.netloc != "github.com" or parts.query or parts.fragment or not parts.path.startswith(expected_prefix):
        raise ValueError("manifest URL is outside this repository release")
    asset = unquote(parts.path[len(expected_prefix):])
    if not SAFE_ASSET_RE.fullmatch(asset) or "/" in asset or "\\" in asset:
        raise ValueError("manifest asset name is invalid")
    return asset


def version_key(payload: dict) -> tuple[int, int, int, int]:
    match = TAG_RE.fullmatch(urlsplit(payload["url"]).path.split("/releases/download/", 1)[1].split("/", 1)[0])
    if not match:
        return (0, 0, 0, 0)
    return (*map(int, match.group(1).split(".")), int(match.group(2) or 0))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--public-key", type=Path, required=True)
    parser.add_argument("--private-key", type=Path, required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--expected-product", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--renew-within-days", type=int, default=0)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    current = parse_envelope(args.manifest)
    payload = current["payload"]
    asset = payload_asset(payload, repository=args.repository, tag=args.tag, expected_product=args.expected_product)
    signature = base64.b64decode(current["signature"], validate=True)
    openssl_verify(args.public_key, canonical(payload), signature)
    digest_state = hashlib.sha256()
    with args.package.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest_state.update(block)
    digest = digest_state.hexdigest()
    if args.package.stat().st_size != payload["size"] or digest != payload["sha256"] or args.package.name != asset:
        raise ValueError("release asset does not match the signed manifest")

    if args.previous and args.previous.exists() and not args.tag.startswith("synthetic-qualification-"):
        previous_envelope = parse_envelope(args.previous)
        previous = previous_envelope["payload"]
        openssl_verify(args.public_key, canonical(previous), base64.b64decode(previous_envelope["signature"], validate=True))
        if version_key(payload) < version_key(previous):
            raise ValueError("refusing to replace a newer signed offer")

    now = int(time.time())
    if payload["published"] > now:
        raise ValueError("manifest publication time is in the future")
    if not args.force and payload["expires"] - now > args.renew_within_days * 86400:
        print("renewed=false")
        output = os.environ.get("GITHUB_OUTPUT")
        if output:
            with open(output, "a", encoding="utf-8") as stream:
                stream.write("renewed=false\n")
        return 0

    renewed = dict(payload, published=now, expires=now + 30 * 86400)
    signed = base64.b64encode(openssl_sign(args.private_key, canonical(renewed))).decode("ascii")
    openssl_verify(args.public_key, canonical(renewed), base64.b64decode(signed, validate=True))
    envelope = {"payload": renewed, "signature": signed}
    args.output.write_text(json.dumps(envelope, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as stream:
            stream.write("renewed=true\n")
            stream.write(f"channel={renewed['channel']}\n")
    print("renewed=true")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
