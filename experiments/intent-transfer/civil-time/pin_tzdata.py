"""Rebuild the pinned archive from the named system tzdata release (maintainer step)."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zone-root", type=Path, default=Path("/usr/share/zoneinfo"))
    args = parser.parse_args()
    source = args.zone_root
    version = (source / "tzdata.zi").read_text().splitlines()[0]
    if version != "# version 2026c":
        raise SystemExit(f"found {version!r}, expected IANA 2026c")
    names = set()
    for filename in ROOT.glob("*-cases.jsonl"):
        for line in filename.read_text().splitlines():
            context = json.loads(line)["context"]
            names.update(zone for zone in (context["origin_zone"], context["destination_zone"]) if zone)
    filename = ROOT / "tzif-2026c.zip"
    hashes = {}
    with ZipFile(filename, "w", compression=ZIP_STORED) as archive:
        for name in sorted(names):
            contents = (source / name).read_bytes()
            entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, contents)
            hashes[name] = hashlib.sha256(contents).hexdigest()
    metadata = {
        "iana_version": "2026c", "source": "https://www.iana.org/time-zones",
        "distribution": "TZif bytes from /usr/share/zoneinfo on the study host",
        "license": "public domain", "zones_sha256": hashes,
        "archive_sha256": hashlib.sha256(filename.read_bytes()).hexdigest(),
    }
    (ROOT / "tzdata.json").write_text(json.dumps(metadata, indent=2) + "\n")


if __name__ == "__main__":
    main()
