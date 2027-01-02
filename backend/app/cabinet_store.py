from __future__ import annotations

import copy
import time
import uuid
from typing import Any, Protocol

from app.config import settings


def _now_ms() -> int:
    return int(time.time() * 1000)


MAX_AUDITS = 30  # for each person: a new audit removes the oldest one


class CabinetStore(Protocol):
    """Tenant-isolated persistence protocol (all queries strictly scoped by uid)."""

    async def list_sites(self, uid: str) -> list[dict[str, Any]]: ...
    async def get_site(self, uid: str, site_id: str) -> dict[str, Any] | None: ...
    async def create_site(self, uid: str, data: dict[str, Any]) -> dict[str, Any]: ...
    async def update_site(self, uid: str, site_id: str, patch: dict[str, Any]) -> dict[str, Any] | None: ...
    async def delete_site(self, uid: str, site_id: str) -> bool: ...

    async def list_runs(self, uid: str, site_id: str, limit: int = 20) -> list[dict[str, Any]]: ...
    async def add_run(self, uid: str, site_id: str, run: dict[str, Any]) -> dict[str, Any]: ...

    async def list_vcs(self, uid: str) -> list[dict[str, Any]]: ...
    async def get_vcs(self, uid: str, conn_id: str) -> dict[str, Any] | None: ...
    async def create_vcs(self, uid: str, data: dict[str, Any]) -> dict[str, Any]: ...
    async def update_vcs(self, uid: str, conn_id: str, patch: dict[str, Any]) -> dict[str, Any] | None: ...
    async def delete_vcs(self, uid: str, conn_id: str) -> bool: ...

    async def save_audit(self, uid: str, audit_id: str, facts: dict[str, Any], packed: bytes) -> None: ...
    async def list_audits(self, uid: str) -> list[dict[str, Any]]: ...
    async def get_audit(self, uid: str, audit_id: str) -> dict[str, Any] | None: ...
    async def get_audit_messages(self, uid: str, audit_id: str) -> bytes | None: ...
    async def delete_audit(self, uid: str, audit_id: str) -> bool: ...


class InMemoryCabinetStore:
    """Fast deterministic store for unit & security tests."""

    def __init__(self) -> None:
        self._sites: dict[str, dict[str, dict[str, Any]]] = {}
        self._runs: dict[str, dict[str, list[dict[str, Any]]]] = {}
        self._vcs: dict[str, dict[str, dict[str, Any]]] = {}
        self._audits: dict[str, dict[str, tuple[dict[str, Any], bytes]]] = {}

    async def list_sites(self, uid: str) -> list[dict[str, Any]]:
        rows = list((self._sites.get(uid) or {}).values())
        rows.sort(key=lambda r: r.get("updated_at", 0), reverse=True)
        return copy.deepcopy(rows)

    async def get_site(self, uid: str, site_id: str) -> dict[str, Any] | None:
        doc = (self._sites.get(uid) or {}).get(site_id)
        return copy.deepcopy(doc) if doc else None

    async def create_site(self, uid: str, data: dict[str, Any]) -> dict[str, Any]:
        sid = data.get("id") or f"site_{uuid.uuid4().hex[:12]}"
        ts = _now_ms()
        doc = {**copy.deepcopy(data), "id": sid, "owner_uid": uid, "created_at": ts, "updated_at": ts}
        self._sites.setdefault(uid, {})[sid] = doc
        return copy.deepcopy(doc)

    async def update_site(self, uid: str, site_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        bucket = self._sites.get(uid) or {}
        if site_id not in bucket:
            return None
        doc = {**bucket[site_id], **copy.deepcopy(patch), "id": site_id, "owner_uid": uid, "updated_at": _now_ms()}
        bucket[site_id] = doc
        return copy.deepcopy(doc)

    async def delete_site(self, uid: str, site_id: str) -> bool:
        bucket = self._sites.get(uid) or {}
        if site_id not in bucket:
            return False
        del bucket[site_id]
        (self._runs.get(uid) or {}).pop(site_id, None)
        return True

    async def list_runs(self, uid: str, site_id: str, limit: int = 20) -> list[dict[str, Any]]:
        rows = list(((self._runs.get(uid) or {}).get(site_id) or []))
        rows.sort(key=lambda r: r.get("created_at", 0), reverse=True)
        return copy.deepcopy(rows[:limit])

    async def add_run(self, uid: str, site_id: str, run: dict[str, Any]) -> dict[str, Any]:
        rid = run.get("id") or f"run_{uuid.uuid4().hex[:12]}"
        doc = {**copy.deepcopy(run), "id": rid, "site_id": site_id, "created_at": _now_ms()}
        self._runs.setdefault(uid, {}).setdefault(site_id, []).append(doc)
        return copy.deepcopy(doc)

    async def list_vcs(self, uid: str) -> list[dict[str, Any]]:
        rows = list((self._vcs.get(uid) or {}).values())
        rows.sort(key=lambda r: r.get("created_at", 0), reverse=True)
        return copy.deepcopy(rows)

    async def get_vcs(self, uid: str, conn_id: str) -> dict[str, Any] | None:
        doc = (self._vcs.get(uid) or {}).get(conn_id)
        return copy.deepcopy(doc) if doc else None

    async def create_vcs(self, uid: str, data: dict[str, Any]) -> dict[str, Any]:
        cid = data.get("id") or f"vcs_{uuid.uuid4().hex[:12]}"
        ts = _now_ms()
        doc = {**copy.deepcopy(data), "id": cid, "owner_uid": uid, "created_at": ts, "updated_at": ts}
        self._vcs.setdefault(uid, {})[cid] = doc
        return copy.deepcopy(doc)

    async def update_vcs(self, uid: str, conn_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        bucket = self._vcs.get(uid) or {}
        if conn_id not in bucket:
            return None
        doc = {**bucket[conn_id], **copy.deepcopy(patch), "id": conn_id, "owner_uid": uid, "updated_at": _now_ms()}
        bucket[conn_id] = doc
        return copy.deepcopy(doc)

    async def delete_vcs(self, uid: str, conn_id: str) -> bool:
        bucket = self._vcs.get(uid) or {}
        if conn_id not in bucket:
            return False
        del bucket[conn_id]
        return True

    async def save_audit(self, uid: str, audit_id: str, facts: dict[str, Any], packed: bytes) -> None:
        bucket = self._audits.setdefault(uid, {})
        bucket[audit_id] = ({**copy.deepcopy(facts), "id": audit_id, "updated_at": _now_ms()}, packed)
        for old in (await self.list_audits(uid))[MAX_AUDITS:]:
            del bucket[old["id"]]

    async def list_audits(self, uid: str) -> list[dict[str, Any]]:
        rows = [copy.deepcopy(facts) for facts, _ in self._audits.get(uid, {}).values()]
        return sorted(rows, key=lambda r: r.get("created_at", 0), reverse=True)

    async def get_audit(self, uid: str, audit_id: str) -> dict[str, Any] | None:
        found = self._audits.get(uid, {}).get(audit_id)
        return copy.deepcopy(found[0]) if found else None

    async def get_audit_messages(self, uid: str, audit_id: str) -> bytes | None:
        found = self._audits.get(uid, {}).get(audit_id)
        return found[1] if found else None

    async def delete_audit(self, uid: str, audit_id: str) -> bool:
        return self._audits.get(uid, {}).pop(audit_id, None) is not None


class FirestoreCabinetStore:
    """Production Cloud Firestore store strictly scoped under users/{uid}/..."""

    def __init__(self, project_id: str | None = None) -> None:
        self._project_id = project_id or settings.gcp_project_id
        self._client: Any = None

    def _db(self) -> Any:
        if self._client is None:
            from google.cloud import firestore

            self._client = firestore.AsyncClient(project=self._project_id)
        return self._client

    def _sites_col(self, uid: str) -> Any:
        return self._db().collection("users").document(uid).collection("sites")

    def _vcs_col(self, uid: str) -> Any:
        return self._db().collection("users").document(uid).collection("vcs_connections")

    async def list_sites(self, uid: str) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        async for snap in self._sites_col(uid).stream():
            d = snap.to_dict() or {}
            d["id"] = snap.id
            rows.append(d)
        rows.sort(key=lambda r: r.get("updated_at", 0), reverse=True)
        return rows

    async def get_site(self, uid: str, site_id: str) -> dict[str, Any] | None:
        snap = await self._sites_col(uid).document(site_id).get()
        if not snap.exists:
            return None
        d = snap.to_dict() or {}
        d["id"] = snap.id
        return d

    async def create_site(self, uid: str, data: dict[str, Any]) -> dict[str, Any]:
        sid = data.get("id") or f"site_{uuid.uuid4().hex[:12]}"
        ts = _now_ms()
        doc = {**data, "id": sid, "owner_uid": uid, "created_at": ts, "updated_at": ts}
        await self._sites_col(uid).document(sid).set(doc)
        return doc

    async def update_site(self, uid: str, site_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        ref = self._sites_col(uid).document(site_id)
        snap = await ref.get()
        if not snap.exists:
            return None
        updated_patch = {**patch, "updated_at": _now_ms()}
        await ref.set(updated_patch, merge=True)
        merged = {**(snap.to_dict() or {}), **updated_patch, "id": site_id}
        return merged

    async def delete_site(self, uid: str, site_id: str) -> bool:
        ref = self._sites_col(uid).document(site_id)
        snap = await ref.get()
        if not snap.exists:
            return False
        async for r_snap in ref.collection("runs").stream():
            await r_snap.reference.delete()
        await ref.delete()
        return True

    async def list_runs(self, uid: str, site_id: str, limit: int = 20) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        async for snap in self._sites_col(uid).document(site_id).collection("runs").stream():
            d = snap.to_dict() or {}
            d["id"] = snap.id
            rows.append(d)
        rows.sort(key=lambda r: r.get("created_at", 0), reverse=True)
        return rows[:limit]

    async def add_run(self, uid: str, site_id: str, run: dict[str, Any]) -> dict[str, Any]:
        rid = run.get("id") or f"run_{uuid.uuid4().hex[:12]}"
        doc = {**run, "id": rid, "site_id": site_id, "created_at": _now_ms()}
        await self._sites_col(uid).document(site_id).collection("runs").document(rid).set(doc)
        return doc

    async def list_vcs(self, uid: str) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        async for snap in self._vcs_col(uid).stream():
            d = snap.to_dict() or {}
            d["id"] = snap.id
            rows.append(d)
        rows.sort(key=lambda r: r.get("created_at", 0), reverse=True)
        return rows

    async def get_vcs(self, uid: str, conn_id: str) -> dict[str, Any] | None:
        snap = await self._vcs_col(uid).document(conn_id).get()
        if not snap.exists:
            return None
        d = snap.to_dict() or {}
        d["id"] = snap.id
        return d

    async def create_vcs(self, uid: str, data: dict[str, Any]) -> dict[str, Any]:
        cid = data.get("id") or f"vcs_{uuid.uuid4().hex[:12]}"
        ts = _now_ms()
        doc = {**data, "id": cid, "owner_uid": uid, "created_at": ts, "updated_at": ts}
        await self._vcs_col(uid).document(cid).set(doc)
        return doc

    async def update_vcs(self, uid: str, conn_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        ref = self._vcs_col(uid).document(conn_id)
        snap = await ref.get()
        if not snap.exists:
            return None
        updated_patch = {**patch, "updated_at": _now_ms()}
        await ref.set(updated_patch, merge=True)
        merged = {**(snap.to_dict() or {}), **updated_patch, "id": conn_id}
        return merged

    async def delete_vcs(self, uid: str, conn_id: str) -> bool:
        ref = self._vcs_col(uid).document(conn_id)
        snap = await ref.get()
        if not snap.exists:
            return False
        await ref.delete()
        return True

    def _audit_docs(self, uid: str, audit_id: str) -> tuple[Any, Any]:
        """The facts for the list, and the large file with the messages and the pictures."""
        person = self._db().collection("users").document(uid)
        return person.collection("audits").document(audit_id), person.collection("audit_messages").document(audit_id)

    async def save_audit(self, uid: str, audit_id: str, facts: dict[str, Any], packed: bytes) -> None:
        facts_doc, messages_doc = self._audit_docs(uid, audit_id)
        is_new = not (await facts_doc.get()).exists
        await messages_doc.set({"packed": packed})
        await facts_doc.set({**facts, "id": audit_id, "updated_at": _now_ms()})
        if is_new:
            for old in (await self.list_audits(uid))[MAX_AUDITS:]:
                await self.delete_audit(uid, old["id"])

    async def list_audits(self, uid: str) -> list[dict[str, Any]]:
        rows = [{**(snap.to_dict() or {}), "id": snap.id} async for snap in self._db().collection("users").document(uid).collection("audits").stream()]
        return sorted(rows, key=lambda r: r.get("created_at", 0), reverse=True)

    async def get_audit(self, uid: str, audit_id: str) -> dict[str, Any] | None:
        snap = await self._audit_docs(uid, audit_id)[0].get()
        return {**(snap.to_dict() or {}), "id": snap.id} if snap.exists else None

    async def get_audit_messages(self, uid: str, audit_id: str) -> bytes | None:
        snap = await self._audit_docs(uid, audit_id)[1].get()
        return (snap.to_dict() or {}).get("packed") if snap.exists else None

    async def delete_audit(self, uid: str, audit_id: str) -> bool:
        facts_doc, messages_doc = self._audit_docs(uid, audit_id)
        if not (await facts_doc.get()).exists:
            return False
        await messages_doc.delete()
        await facts_doc.delete()
        return True
