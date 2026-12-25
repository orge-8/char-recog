"""0.11.0 (D11/D12): chat captures only ever train.

Captured images are sampled because the model itself was unsure about them,
so they must never become an exam paper: the fixed eval set (and the val/test
holdout) excludes capture groups, while fresh capture groups are forced into
the training split. Already-assigned groups stay untouched (D12).
"""

import time

import numpy as np
from PIL import Image

from recog.store import Store

CHAR = "洛天依"


def add(store, seed, label, size=(120, 96), source=""):
    pixels = np.random.default_rng(seed).integers(0, 256, (size[1], size[0], 3), dtype=np.uint8)
    path = store.root / "uploads" / f"{seed}-{time.time_ns()}.png"
    Image.fromarray(pixels).save(path)
    return store.ingest(path, label, CHAR, source)


def capture(store, seed, label="self", size=(200, 200), score=0.7):
    """A confirmed chat capture: ingested unlabelled, then confirmed with a label."""
    pixels = np.random.default_rng(seed).integers(0, 256, (size[1], size[0], 3), dtype=np.uint8)
    path = store.root / "uploads" / f"cap-{seed}-{time.time_ns()}.png"
    Image.fromarray(pixels).save(path)
    result = store.ingest(path, None, CHAR, "chat", score)
    store.confirm_capture(result["id"], CHAR, label)
    with store.db() as db:
        group = db.execute("SELECT group_id FROM images WHERE id=?", (result["id"],)).fetchone()[0]
    return {"id": result["id"], "group_id": group}


def seed_corpus(store, count=10, start=1000):
    """Three non-capture batches per label, each of `count` images."""
    seed = start
    for size in ((100, 100), (110, 110), (120, 120)):
        for _ in range(count):
            add(store, seed, "self", size)
            seed += 1
    for size in ((140, 90), (150, 100), (160, 110)):
        for _ in range(count):
            add(store, seed, "other", size)
            seed += 1


def rows(store):
    with store.db() as db:
        return [
            dict(row)
            for row in db.execute(
                "SELECT i.*,g.split FROM images i JOIN groups g ON g.id=i.group_id "
                "WHERE i.character=? AND i.removed=0 AND i.reason='' ORDER BY i.id",
                (CHAR,),
            )
        ]


def freeze(store, job="job"):
    with store.db() as db:
        return store.freeze(db, job, "fresh", "cpu", CHAR)


def test_eval_set_never_picks_capture_groups(tmp_path):
    store = Store(tmp_path)
    seed_corpus(store, count=12)

    # 4 capture groups per label with a smaller batch size than the corpus:
    # _pick_eval_groups prefers small batches, so without the exclusion they
    # would be picked first.
    seed = 5000
    for label in ("self", "other"):
        for _ in range(4):
            capture(store, seed, label, size=(200, 200))
            seed += 1

    plan = store.eval_plan(CHAR)
    assert plan["groups"] > 0

    snapshot = freeze(store)
    eval_rows = [r for r in rows(store) if r["split"] == "eval"]
    assert eval_rows, "the eval set should still be built from non-capture groups"
    assert all(r["source"] != "chat" for r in eval_rows)
    assert {r["source"] for r in eval_rows} <= {"", "webui"}
    # the build still succeeded and matches what the plan promised
    assert snapshot["eval_build"]["built"] is True


def test_eval_plan_and_rebuild_eval_ignore_capture_groups(tmp_path):
    store = Store(tmp_path)
    seed_corpus(store, count=12)
    for seed in range(5000, 5004):
        capture(store, seed, "self", size=(200, 200))
    for seed in range(6000, 6004):
        capture(store, seed, "other", size=(200, 200))
    plan = store.eval_plan(CHAR)
    rebuilt = store.rebuild_eval(CHAR)
    assert rebuilt["groups"] == plan["groups"]
    eval_rows = [r for r in rows(store) if r["split"] == "eval"]
    assert eval_rows and all(r["source"] != "chat" for r in eval_rows)


def test_freeze_forces_unassigned_capture_groups_into_train(tmp_path):
    store = Store(tmp_path)
    seed_corpus(store, count=10)
    captured = []
    seed = 5000
    for label in ("self", "other"):
        for _ in range(3):
            captured.append(capture(store, seed, label, size=(200, 200))["group_id"])
            seed += 1
    snapshot = freeze(store)
    captured_rows = [r for r in snapshot["images"] if r["group_id"] in captured]
    assert len(captured_rows) == 6
    assert {r["split"] for r in captured_rows} == {"train"}
    # non-capture groups still get their val/test holdout
    non_capture = [r for r in snapshot["images"] if r["group_id"] not in captured]
    for label in ("self", "other"):
        splits = [r["split"] for r in non_capture if r["label"] == label]
        assert splits.count("val") >= 2 and splits.count("test") >= 2
        assert splits.count("train") >= 20 - 6


def test_existing_capture_split_is_not_migrated(tmp_path):
    store = Store(tmp_path)
    seed_corpus(store, count=10)
    legacy = capture(store, 5000, "self", size=(200, 200))
    with store.db() as db:
        db.execute("UPDATE groups SET split='val' WHERE id=?", (legacy["group_id"],))
    snapshot = freeze(store)
    kept = [r for r in snapshot["images"] if r["group_id"] == legacy["group_id"]]
    assert kept and kept[0]["split"] == "val"


def test_captures_alone_cannot_fill_every_split(tmp_path):
    store = Store(tmp_path)
    # 20 trainable non-capture groups per label, plus captures: the non-capture
    # pool still has to supply the val/test holdouts.
    seed_corpus(store, count=7)
    for seed in range(5000, 5010):
        capture(store, seed, "self", size=(200, 200))
    for seed in range(6000, 6010):
        capture(store, seed, "other", size=(200, 200))
    snapshot = freeze(store)
    captured = {r["group_id"] for r in snapshot["images"] if r["source"] == "chat"}
    for row in snapshot["images"]:
        if row["group_id"] in captured:
            assert row["split"] == "train"
    non_capture = [r for r in snapshot["images"] if r["group_id"] not in captured]
    for label in ("self", "other"):
        splits = [r["split"] for r in non_capture if r["label"] == label]
        assert splits.count("val") >= 2 and splits.count("test") >= 2