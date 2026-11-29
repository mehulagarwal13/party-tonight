"""Make the key pair web push needs: python -m app.scripts.vapid

Put VAPID_PUBLIC_KEY and VAPID_PRIVATE_KEY in the server's env file. Keep the private one secret;
changing the pair later makes every phone sign up for alerts again."""

import base64

from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid


def b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def make() -> tuple[str, str]:
    v = Vapid()
    v.generate_keys()
    private = v.private_key.private_bytes(  # type: ignore[union-attr]
        serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    public = v.public_key.public_bytes(  # type: ignore[union-attr]
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return b64(public), b64(private)


if __name__ == "__main__":
    public, private = make()
    print(f"VAPID_PUBLIC_KEY={public}")
    print(f"VAPID_PRIVATE_KEY={private}")
