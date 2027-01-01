from __future__ import annotations

import asyncio
import base64
import json
import os
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import settings


def _b64e(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _b64d(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"))


class EnvelopeCrypto:
    """AES-256-GCM envelope encryption with per-record AAD binding (uid:resource_id).

    Production uses Google Cloud KMS (`cabinet-secrets` key in `wayfinder-vault` keyring)
    to wrap/unwrap per-record 32-byte DEKs. Offline unit tests can inject a 32-byte local KEK.
    """

    def __init__(self, *, local_kek: bytes | None = None) -> None:
        self._local_kek: bytes | None = None
        if local_kek is not None:
            if len(local_kek) != 32:
                raise ValueError("local_kek must be exactly 32 bytes for AES-256-GCM.")
            self._local_kek = local_kek
        elif settings.cabinet_local_fallback_key:
            raw = _b64d(settings.cabinet_local_fallback_key)
            if len(raw) == 32:
                self._local_kek = raw
        self._kms_client: Any = None

    @property
    def kms_key_name(self) -> str:
        return (
            f"projects/{settings.gcp_project_id}"
            f"/locations/{settings.kms_location}"
            f"/keyRings/{settings.kms_keyring}"
            f"/cryptoKeys/{settings.kms_key}"
        )

    def _get_kms_client(self) -> Any:
        if self._kms_client is None:
            from google.cloud import kms

            self._kms_client = kms.KeyManagementServiceClient()
        return self._kms_client

    def _wrap_dek(self, dek: bytes, aad: bytes) -> tuple[bytes, str]:
        if self._local_kek is not None:
            nonce = os.urandom(12)
            ct = AESGCM(self._local_kek).encrypt(nonce, dek, aad)
            return nonce + ct, "local-aesgcm"
        client = self._get_kms_client()
        resp = client.encrypt(
            request={
                "name": self.kms_key_name,
                "plaintext": dek,
                "additional_authenticated_data": aad,
            }
        )
        return bytes(resp.ciphertext), "gcp-kms"

    def _unwrap_dek(self, wrapped: bytes, aad: bytes, backend: str) -> bytes:
        if backend == "local-aesgcm":
            if self._local_kek is None:
                raise ValueError("Local KEK is not configured to decrypt local-aesgcm envelope.")
            nonce, ct = wrapped[:12], wrapped[12:]
            return AESGCM(self._local_kek).decrypt(nonce, ct, aad)
        client = self._get_kms_client()
        resp = client.decrypt(
            request={
                "name": self.kms_key_name,
                "ciphertext": wrapped,
                "additional_authenticated_data": aad,
            }
        )
        return bytes(resp.plaintext)

    def encrypt_dict_sync(self, payload: dict[str, Any], *, aad: str) -> dict[str, Any]:
        aad_bytes = aad.encode("utf-8")
        plaintext = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        dek = os.urandom(32)
        data_nonce = os.urandom(12)
        ciphertext = AESGCM(dek).encrypt(data_nonce, plaintext, aad_bytes)
        wrapped_dek, backend = self._wrap_dek(dek, aad_bytes)
        return {
            "v": 1,
            "backend": backend,
            "aad_hint": "bound",
            "wrapped_dek": _b64e(wrapped_dek),
            "nonce": _b64e(data_nonce),
            "ciphertext": _b64e(ciphertext),
        }

    def decrypt_dict_sync(self, envelope: dict[str, Any], *, aad: str) -> dict[str, Any]:
        if not isinstance(envelope, dict) or envelope.get("v") != 1:
            raise ValueError("Unsupported or corrupted secret envelope.")
        aad_bytes = aad.encode("utf-8")
        backend = str(envelope.get("backend") or "gcp-kms")
        wrapped_dek = _b64d(str(envelope["wrapped_dek"]))
        nonce = _b64d(str(envelope["nonce"]))
        ciphertext = _b64d(str(envelope["ciphertext"]))
        dek = self._unwrap_dek(wrapped_dek, aad_bytes, backend)
        plaintext = AESGCM(dek).decrypt(nonce, ciphertext, aad_bytes)
        return json.loads(plaintext.decode("utf-8"))

    async def encrypt_dict(self, payload: dict[str, Any], *, aad: str) -> dict[str, Any]:
        return await asyncio.to_thread(self.encrypt_dict_sync, payload, aad=aad)

    async def decrypt_dict(self, envelope: dict[str, Any], *, aad: str) -> dict[str, Any]:
        return await asyncio.to_thread(self.decrypt_dict_sync, envelope, aad=aad)
