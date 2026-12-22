"""Genera las claves secretas del archivo .env:  python -m app.generate_keys"""

import base64
import secrets

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric import ec


def main() -> None:
    private_value = (
        ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value
    )
    vapid_key = base64.urlsafe_b64encode(private_value.to_bytes(32, "big"))

    print(f"TOKEN_ENCRYPTION_KEY={Fernet.generate_key().decode()}")
    print(f"MARI_PANEL_KEY={secrets.token_urlsafe(32)}")
    print(f"VAPID_PRIVATE_KEY={vapid_key.decode().rstrip('=')}")


if __name__ == "__main__":
    main()
