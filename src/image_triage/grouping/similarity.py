"""Similarity grouping: duplicates, bursts and visually similar series."""

from __future__ import annotations

import imagehash
import numpy as np

from image_triage.core.models import Photo
from image_triage.core.settings import SimilaritySettings


def _hash(photo: Photo) -> imagehash.ImageHash | None:
    if not photo.phash:
        return None
    try:
        return imagehash.hex_to_hash(photo.phash)
    except (ValueError, TypeError):
        return None


def group_photos(photos: list[Photo], settings: SimilaritySettings) -> list[int]:
    """Return a deterministic 1-based group id for each input photo.

    Photos are grouped when they are byte-identical, or when they were captured close
    together and either their perceptual hashes are close or their YOLO embeddings are
    similar. Grouping is transitive (union-find) and group ids follow the chronological
    order of each group's first photo, with path as the final tie-break.
    """
    count = len(photos)
    if count == 0:
        return []
    parent = list(range(count))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        left_root, right_root = find(left), find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    first_by_digest: dict[str, int] = {}
    for index, photo in enumerate(photos):
        first = first_by_digest.get(photo.digest)
        if first is None:
            first_by_digest[photo.digest] = index
        else:
            union(first, index)

    hashes = [_hash(photo) for photo in photos]

    # Pre-normalize embeddings once: (vector, norm) per photo, or None when the
    # photo has no embedding. The pair guard keeps the exact
    # `norm_a * norm_b > 1e-9` semantics of the previous per-pair computation,
    # so zero/near-zero norms behave identically (norm is computed once instead
    # of once per candidate pair).
    embeddings: list[tuple[np.ndarray, float] | None] = []
    for photo in photos:
        if photo.embedding is None:
            embeddings.append(None)
        else:
            vector = np.asarray(photo.embedding, dtype=np.float32)
            embeddings.append((vector, float(np.linalg.norm(vector))))

    order = sorted(
        range(count),
        key=lambda index: (photos[index].taken or photos[index].path, photos[index].path),
    )
    for position, index in enumerate(order):
        current_time = photos[index].taken
        if current_time is None:
            continue
        current_root = find(index)
        current_hash = hashes[index]
        current_embedding = embeddings[index]
        for previous_index in reversed(order[:position]):
            previous_time = photos[previous_index].taken
            if previous_time is None:
                continue
            if (current_time - previous_time).total_seconds() > settings.max_time_gap_s:
                break
            # Union-find is transitive and idempotent, so comparing two photos
            # already in the same component cannot change the grouping outcome.
            if find(previous_index) == current_root:
                continue
            similar = False
            previous_hash = hashes[previous_index]
            if current_hash is not None and previous_hash is not None:
                similar = (current_hash - previous_hash) <= settings.max_hash_distance
            if not similar and current_embedding is not None:
                previous_embedding = embeddings[previous_index]
                if previous_embedding is not None:
                    norms = current_embedding[1] * previous_embedding[1]
                    if norms > 1e-9:
                        similarity = float(current_embedding[0] @ previous_embedding[0]) / norms
                        similar = similarity >= settings.min_embedding_similarity
            if similar:
                union(index, previous_index)

    ids: dict[int, int] = {}
    for index in order:
        root = find(index)
        ids.setdefault(root, len(ids) + 1)
    return [ids[find(index)] for index in range(count)]
