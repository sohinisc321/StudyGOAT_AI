"""Process-local admission controls for authentication and study generation."""

from __future__ import annotations

import os
from collections import OrderedDict
from dataclasses import dataclass
from hashlib import blake2b
from ipaddress import IPv6Address, ip_address
from math import ceil
from secrets import token_bytes
from time import monotonic
from typing import Annotated, TYPE_CHECKING

from fastapi import HTTPException, status
from pydantic import BaseModel, Field, PositiveInt

if TYPE_CHECKING:
    from backend.schemas.session import RunSessionResponse


class RequestLimits(BaseModel):
    auth_login_limit: PositiveInt = 10
    auth_register_limit: PositiveInt = 5
    generation_max_concurrent: PositiveInt = 2
    generation_timeout_seconds: Annotated[float, Field(gt=0, allow_inf_nan=False)] = 45

    @classmethod
    def from_env(cls) -> RequestLimits:
        overrides = {
            field: os.environ[field.upper()]
            for field in cls.model_fields
            if field.upper() in os.environ
        }
        return cls.model_validate(overrides)


@dataclass
class _AuthBucket:
    expires_at: float
    attempts: int = 0


class AuthRateLimiter:
    window_seconds = 60
    max_buckets = 4096
    overflow_slots = 128

    def __init__(self, limits: RequestLimits):
        self._limits = {"login": limits.auth_login_limit, "register": limits.auth_register_limit}
        self._buckets: OrderedDict[tuple[str, str], _AuthBucket] = OrderedDict()
        self._overflow: dict[tuple[str, int], _AuthBucket] = {}
        self._overflow_key = token_bytes(16)

    def check(self, endpoint: str, peer: str) -> None:
        now = monotonic()
        while self._buckets and next(iter(self._buckets.values())).expires_at <= now:
            self._buckets.popitem(last=False)

        peer = self._peer_group(peer)
        key = (endpoint, peer)
        bucket = self._buckets.get(key)
        if bucket is None:
            if len(self._buckets) >= self.max_buckets:
                digest = blake2b(peer.encode(), key=self._overflow_key, digest_size=8).digest()
                slot = (endpoint, int.from_bytes(digest) % self.overflow_slots)
                bucket = self._overflow.get(slot)
                if bucket is None or bucket.expires_at <= now:
                    bucket = self._overflow[slot] = _AuthBucket(now + self.window_seconds)
            else:
                bucket = self._buckets[key] = _AuthBucket(now + self.window_seconds)

        if bucket.attempts >= self._limits[endpoint]:
            self._reject(bucket.expires_at - now)
        bucket.attempts += 1

    @staticmethod
    def _peer_group(peer: str) -> str:
        try:
            address = ip_address(peer)
        except ValueError:
            return peer
        if isinstance(address, IPv6Address):
            if address.ipv4_mapped is not None:
                return str(address.ipv4_mapped)
            return str(IPv6Address((int(address) >> 64) << 64))
        return str(address)

    @staticmethod
    def _reject(seconds: float) -> None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts. Try again later.",
            headers={"Retry-After": str(ceil(seconds))},
        )


@dataclass(frozen=True)
class GenerationLease:
    user_id: int
    fingerprint: str
    key: str | None


@dataclass(frozen=True)
class _CompletedGeneration:
    fingerprint: str
    response: RunSessionResponse
    expires_at: float


class GenerationGate:
    replay_seconds = 300
    max_replays = 64

    def __init__(self, limits: RequestLimits):
        self.timeout_seconds = limits.generation_timeout_seconds
        self._capacity = limits.generation_max_concurrent
        self._active: dict[int, GenerationLease] = {}
        self._completed: OrderedDict[tuple[int, str], _CompletedGeneration] = OrderedDict()

    def reserve(self, lease: GenerationLease) -> GenerationLease | RunSessionResponse:
        now = monotonic()
        while self._completed and next(iter(self._completed.values())).expires_at <= now:
            self._completed.popitem(last=False)

        if lease.key is not None:
            completed = self._completed.get((lease.user_id, lease.key))
            if completed:
                if completed.fingerprint != lease.fingerprint:
                    self._key_conflict()
                return completed.response

        active = self._active.get(lease.user_id)
        if active:
            if lease.key is not None and lease.key == active.key and lease.fingerprint != active.fingerprint:
                self._key_conflict()
            if lease.fingerprint == active.fingerprint:
                raise HTTPException(status_code=409, detail="This study request is already running.")
            raise HTTPException(status_code=429, detail="You already have a study request running.")

        if len(self._active) >= self._capacity:
            raise HTTPException(status_code=429, detail="Study generation is busy. Try again shortly.")

        # All admission checks and the reservation run together on the app's event loop.
        self._active[lease.user_id] = lease
        return lease

    def complete(self, lease: GenerationLease, response: RunSessionResponse) -> None:
        if lease.key is None:
            return
        self._completed[(lease.user_id, lease.key)] = _CompletedGeneration(
            lease.fingerprint, response, monotonic() + self.replay_seconds
        )
        if len(self._completed) > self.max_replays:
            self._completed.popitem(last=False)

    def release(self, lease: GenerationLease) -> None:
        del self._active[lease.user_id]

    @staticmethod
    def _key_conflict() -> None:
        raise HTTPException(status_code=409, detail="This idempotency key was used for different study inputs.")
