import gzip
import json
import uuid
from contextlib import contextmanager, suppress

import pandas as pd
from cryptography.fernet import Fernet, InvalidToken
from redis import Redis
from redis.exceptions import LockError, RedisError

from fastapi import HTTPException

CHUNK_SIZE = 512 * 1024


def pack(dataset):
    versions = []
    positions = {}

    def version(pair):
        identity = id(pair)
        if identity not in positions:
            df, schema = pair
            positions[identity] = len(versions)
            versions.append([schema, df.index.tolist(), df.to_numpy().tolist()])
        return positions[identity]

    pending = dataset.pending
    body = {
        "name": dataset.name,
        "original": version(dataset.original),
        "current": version(dataset.current),
        "history": [version(pair) for pair in dataset.history],
        "pending": [pending[0], version(pending[1]), pending[2]] if pending else None,
        "labels": sorted(dataset.labels) if dataset.labels is not None else None,
        "revision": dataset.revision,
        "sensitivity": dataset.sensitivity,
        "quality": dataset.quality,
        "baseline": dataset.baseline,
        "detection": dataset.detection,
        "versions": versions,
    }
    return gzip.compress(json.dumps(body, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode(), compresslevel=3)


def unpack(payload, dataset_type):
    body = json.loads(gzip.decompress(payload))
    versions = [
        (pd.DataFrame(data, columns=list(schema), index=index, dtype=object), schema)
        for schema, index, data in body["versions"]
    ]
    # These server-generated snapshots already contain the profile and model results.
    dataset = dataset_type.__new__(dataset_type)
    for name in ("name", "revision", "sensitivity", "quality", "baseline", "detection"):
        setattr(dataset, name, body[name])
    dataset.original = versions[body["original"]]
    dataset.current = versions[body["current"]]
    dataset.history = [versions[i] for i in body["history"]]
    dataset.labels = None if body["labels"] is None else set(body["labels"])
    pending = body["pending"]
    dataset.pending = (pending[0], versions[pending[1]], pending[2]) if pending else None
    return dataset


class RedisSessions:
    def __init__(self, url, encryption_key, ttl, dataset_type):
        self.client = Redis.from_url(url, socket_connect_timeout=4, socket_timeout=6)
        self.cipher = Fernet(encryption_key)
        self.ttl = ttl
        self.dataset_type = dataset_type

    def key(self, dataset_id):
        return "datamedic:v1:{" + dataset_id + "}"

    def chunk_keys(self, root, generation, count):
        return [f"{root}:{generation}:{i}" for i in range(count)]

    def read(self, root):
        manifest = self.client.get(root)
        if not manifest:
            return None
        generation, count = json.loads(manifest)
        keys = self.chunk_keys(root, generation, count)
        with self.client.pipeline() as pipe:
            for key in keys:
                pipe.getex(key, ex=self.ttl)
            pipe.expire(root, self.ttl)
            *chunks, _ = pipe.execute()
        if None in chunks:
            return None
        return unpack(self.cipher.decrypt(b"".join(chunks)), self.dataset_type)

    def write(self, root, dataset):
        payload = self.cipher.encrypt(pack(dataset))
        chunks = [payload[start:start + CHUNK_SIZE] for start in range(0, len(payload), CHUNK_SIZE)]
        generation = uuid.uuid4().hex
        previous = self.client.get(root)
        with self.client.pipeline(transaction=False) as pipe:
            for key, chunk in zip(self.chunk_keys(root, generation, len(chunks)), chunks):
                pipe.set(key, chunk, ex=self.ttl)
            pipe.execute()
        self.client.set(root, json.dumps([generation, len(chunks)]), ex=self.ttl)
        if previous:
            old_generation, old_count = json.loads(previous)
            with suppress(RedisError):
                self.client.delete(*self.chunk_keys(root, old_generation, old_count))

    @contextmanager
    def access(self, dataset_id, *, write=False):
        root = self.key(dataset_id)
        try:
            with self.client.lock(root + ":lock", timeout=180, blocking_timeout=4):
                dataset = self.read(root)
                yield dataset
                if write and dataset is not None:
                    self.write(root, dataset)
        except LockError as exc:
            raise HTTPException(409, "The dataset is busy. Retry in a moment.") from exc
        except (RedisError, InvalidToken) as exc:
            raise HTTPException(503, "Dataset storage is temporarily unavailable.") from exc

    def create(self, dataset_id, dataset):
        try:
            self.write(self.key(dataset_id), dataset)
        except RedisError as exc:
            raise HTTPException(503, "Dataset storage is temporarily unavailable.") from exc

    def delete(self, dataset_id):
        root = self.key(dataset_id)
        try:
            with self.client.lock(root + ":lock", timeout=180, blocking_timeout=4):
                manifest = self.client.get(root)
                if manifest:
                    generation, count = json.loads(manifest)
                    self.client.delete(root, *self.chunk_keys(root, generation, count))
        except LockError as exc:
            raise HTTPException(409, "The dataset is busy. Retry in a moment.") from exc
        except RedisError as exc:
            raise HTTPException(503, "Dataset storage is temporarily unavailable.") from exc
