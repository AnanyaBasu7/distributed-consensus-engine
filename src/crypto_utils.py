import os
import json
import base64

from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import serialization, hashes


KEY_DIR = "/app/keys"


def generate_key_pair(node_id: str):
    os.makedirs(KEY_DIR, exist_ok=True)

    private_path = f"{KEY_DIR}/{node_id}_private.pem"
    public_path = f"{KEY_DIR}/{node_id}_public.pem"

    if os.path.exists(private_path) and os.path.exists(public_path):
        return

    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048
    )

    public_key = private_key.public_key()

    with open(private_path, "wb") as f:
        f.write(
            private_key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption()
            )
        )

    with open(public_path, "wb") as f:
        f.write(
            public_key.public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo
            )
        )


def load_private_key(node_id: str):
    with open(f"{KEY_DIR}/{node_id}_private.pem", "rb") as f:
        return serialization.load_pem_private_key(
            f.read(),
            password=None
        )


def load_public_key(node_id: str):
    with open(f"{KEY_DIR}/{node_id}_public.pem", "rb") as f:
        return serialization.load_pem_public_key(f.read())


def canonical_message(message: dict) -> bytes:
    clean = {k: v for k, v in message.items() if k != "signature"}
    return json.dumps(clean, sort_keys=True).encode()


def sign_message(node_id: str, message: dict) -> str:
    private_key = load_private_key(node_id)

    signature = private_key.sign(
        canonical_message(message),
        padding.PSS(
            mgf=padding.MGF1(hashes.SHA256()),
            salt_length=padding.PSS.MAX_LENGTH
        ),
        hashes.SHA256()
    )

    return base64.b64encode(signature).decode()


def verify_signature(sender_id: str, message: dict, signature: str) -> bool:
    try:
        public_key = load_public_key(sender_id)

        public_key.verify(
            base64.b64decode(signature),
            canonical_message(message),
            padding.PSS(
                mgf=padding.MGF1(hashes.SHA256()),
                salt_length=padding.PSS.MAX_LENGTH
            ),
            hashes.SHA256()
        )

        return True

    except Exception:
        return False