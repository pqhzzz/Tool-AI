"""Prepare the pinned jsQR files for the static CK10 interface."""

from hashlib import sha256
from pathlib import Path
from tarfile import open as open_archive

VENDOR = Path(__file__).resolve().parents[1] / "web" / "vendor"
ARCHIVE = VENDOR / "jsqr-1.4.0.tgz"
SHA256 = "b5299b37917a1fe7a8cab9dd5cc6b8accf82663add80abe5bf7761a921cc6602"
FILES = {
    "package/dist/jsQR.js": "jsqr-1.4.0.js",
    "package/LICENSE": "jsqr-LICENSE.txt",
}


def main():
    if sha256(ARCHIVE.read_bytes()).hexdigest() != SHA256:
        raise SystemExit("Gói jsQR không khớp mã kiểm tra SHA-256.")
    with open_archive(ARCHIVE, "r:gz") as archive:
        contents = {target: archive.extractfile(member).read() for member, target in FILES.items()}
    for target, data in contents.items():
        (VENDOR / target).write_bytes(data)
    print("Đã chuẩn bị jsQR 1.4.0 cho giao diện CK10.")


if __name__ == "__main__":
    main()
