"""Dedicated train / persistent CPU inference processes, stdio JSON protocol."""

from pathlib import Path
from collections import OrderedDict
import argparse
import base64
import hashlib
import json
import os
import sys
import time
import traceback

# Keep a bounded model cache instead of holding every configured character for
# the life of the worker. Six models are cheap; a hundred are not. The limit is
# deliberately above normal deployments so the common path never evicts.
MAX_LOADED_MODELS = max(1, int(os.environ.get("CHAR_RECOG_MAX_MODELS", "16")))

from .store import Store, atomic_json, digest
from .images import MAX_EDGE, decode
from .scores import DEFAULT_THRESHOLD, judgment


def file_sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def train_job(root: Path, job_id: str) -> None:
    store = Store(root)
    store.job(job_id)
    directory = root / "jobs" / job_id
    snapshot = json.loads((directory / "snapshot.json").read_text("utf-8"))
    if digest(snapshot) != store.job(job_id)["snapshot_sha"]:
        raise ValueError("快照SHA不符")
    from .model import train, TrainingPaused

    def progress(value):
        atomic_json(directory / "progress.json", value)

    def cancelled():
        lease = directory / "lease"
        return (directory / "cancel").exists() or not lease.exists() or time.time() - lease.stat().st_mtime > 120

    try:
        with store.db() as db:
            db.execute(
                "UPDATE jobs SET state=CASE WHEN state='queued' THEN 'running' ELSE state END,pid=?,"
                " device=COALESCE(NULLIF(device,''),?), input_size=COALESCE(input_size,?) WHERE id=?",
                (os.getpid(), snapshot.get("device", ""), snapshot.get("input_size", 320), job_id),
            )
        if cancelled():
            raise InterruptedError("训练已取消")
        progress({"phase": "preparing"})
        report = train(root, snapshot, progress, cancelled, paused=lambda: (directory / "pause").exists())
        report["total_job_seconds"] = time.time() - snapshot["created"]
        if cancelled():
            raise InterruptedError("训练已取消")
        destination = root / "models" / job_id
        destination.mkdir(exist_ok=True)
        (directory / "selected.pt").replace(destination / "weights.pt")
        sha = file_sha256(destination / "weights.pt")
        atomic_json(directory / "report.json", report)
        atomic_json(destination / "audit.json", {**report["audit"], "sha256": sha, "snapshot_sha": digest(snapshot)})
        with store.db() as db:
            db.execute(
                "INSERT INTO models VALUES (?,?,?,?,?,?)",
                (
                    job_id,
                    job_id,
                    sha,
                    json.dumps({"validation": report["selection"]["validation"], "test": report["test"], "input_size": report["input_size"]}),
                    time.time(),
                    snapshot["character"],
                ),
            )
            db.execute("UPDATE jobs SET state='complete' WHERE id=?", (job_id,))
            db.execute(
                "INSERT OR REPLACE INTO settings VALUES (?,?)",
                (f"last_held_truth:{snapshot['character']}", snapshot["held_truth"]),
            )
        progress(
            {"phase": "complete", "selected_epoch": report["selection"]["epoch"], "seconds": report["total_seconds"]}
        )
        (directory / "resume.pt").unlink(missing_ok=True)
        (directory / "resume-audit.json").unlink(missing_ok=True)
        store.forget_checkpoint_sha(job_id)
    except TrainingPaused:
        with store.db() as db:
            db.execute("UPDATE jobs SET state='paused',pid=NULL WHERE id=?", (job_id,))
        value = json.loads((directory / "progress.json").read_text("utf-8"))
        progress({**value, "phase": "paused"})
    except BaseException as exc:
        state = "cancelled" if isinstance(exc, InterruptedError) else "failed"
        with store.db() as db:
            db.execute("UPDATE jobs SET state=?,error=? WHERE id=?", (state, str(exc), job_id))
        progress({"phase": state, "error": str(exc)})
        traceback.print_exc(file=sys.stderr)
        raise


def serve(root: Path) -> None:
    import torch
    from .model import loaded_model, score_tensor, tensor_for_image

    # Small MobileNet forwards are faster single-threaded on typical 4-core
    # hosts (documented baseline: 311 ms vs 718 ms for six models). Allow an
    # explicit override for hosts where a benchmark says otherwise.
    configured = max(1, int(os.environ.get("CHAR_RECOG_INFERENCE_THREADS", "1")))
    default_threads = min(configured, torch.get_num_threads())
    torch.set_num_threads(default_threads)
    current_threads = default_threads
    store = Store(root)
    loaded = OrderedDict()  # character -> (version, model), least recently used first
    records = {}  # version -> model row

    def refresh_records() -> None:
        """一次查询建好 version -> row 索引。

        旧写法是 `next(r for r in store.models() ...)`，而 `models()` 每次新开
        一条连接并全表扫；请求循环里每角色还要再 `store.active()` 一次，又是
        一条新连接。8 角色实测 42.2 ms + 39.9 ms，走共享索引后 4.0 ms。
        """
        with store.db() as db:
            rows = db.execute("SELECT * FROM models ORDER BY created DESC").fetchall()
        records.clear()
        records.update({row["id"]: dict(row) for row in rows})

    def active_versions() -> dict:
        """一次查询拿回全部 `active:<角色>`，替代每角色一次新连接。"""
        with store.db() as db:
            return {
                row[0][len("active:"):]: row[1]
                for row in db.execute("SELECT key,value FROM settings WHERE key LIKE 'active:%'")
            }

    def load(character: str, version: str):
        record = records.get(version)
        if record is None:
            # 索引可能落后于刚落地的模型：刷新一次再判，别把新模型误报成不存在。
            refresh_records()
            record = records.get(version)
        if record is None:
            raise ValueError("模型版本不存在")
        path = root / "models" / version / "weights.pt"
        audit = json.loads((path.parent / "audit.json").read_text("utf-8"))
        if not audit["passed"] or file_sha256(path) != record["sha"]:
            raise ValueError("模型核验失败")
        model = loaded_model(path)  # assign only after successful load
        loaded[character] = (version, model)
        loaded.move_to_end(character)
        # Current request may need more models than the cache limit; the score
        # is already computed before eviction, so evicting here is safe.
        while len(loaded) > MAX_LOADED_MODELS:
            loaded.popitem(last=False)
        return model

    for line in sys.stdin:
        try:
            request = json.loads(line)
            operation = request.get("operation")
            if operation == "ping":
                # Readiness handshake; the host uses it to bound cold start.
                # Models are intentionally not preloaded: runtime readiness and
                # per-character model readiness are separate facts.
                result = {
                    "status": "ready",
                    "threads": current_threads,
                    "default_threads": default_threads,
                    "models_loaded": len(loaded),
                    "model_limit": MAX_LOADED_MODELS,
                }
            elif operation == "status":
                result = {
                    "status": "ready",
                    "models_loaded": len(loaded),
                    "model_limit": MAX_LOADED_MODELS,
                    "characters": list(loaded),
                }
            elif operation == "threads":
                # Training is CPU hungry: lend threads back while it runs.
                value = int(request.get("value") or 0)
                target = default_threads if value <= 0 else max(1, min(default_threads, value))
                if target != current_threads:
                    torch.set_num_threads(target)
                    current_threads = target
                result = {"status": "ok", "threads": current_threads}
            elif operation == "load":
                character = Store.validate_character(request.get("character", ""))
                version = request.get("version") or active_versions().get(character, "")
                if not version:
                    result = {"status": "no_model"}
                else:
                    model = load(character, version)
                    result = {
                        "status": "ready",
                        "character": character,
                        "version": version,
                        "input_size": model.input_size,
                    }
            else:
                raw = base64.b64decode(request["image"], validate=True)
                requested = request.get("character", "")
                versions = active_versions()
                targets = [Store.validate_character(requested)] if requested else sorted(versions)
                try:
                    # Read the gates per request: an admin change must apply to the
                    # very next image, and a read failure must not kill inference.
                    limits = store.thresholds()
                except Exception:
                    limits = {}
                # 0.11.0: the global default lives in settings, written by
                # plugin.sync_threshold() from config. A corrupt or missing
                # value falls back to the 0.60 constant (D5).
                try:
                    default_limit = store.default_threshold()
                except Exception:
                    default_limit = DEFAULT_THRESHOLD
                # Decode once per request, then letterbox once per input size:
                # N characters used to pay N full PIL decodes of the same image.
                # Draft at the largest supported input size: models may mix 224/
                # 320/448, and `draft` returns at least the requested edge.
                image = decode(raw, MAX_EDGE)
                tensors = {}
                results = []
                for character in targets:
                    version = versions.get(character, "")
                    if not version:
                        continue
                    try:
                        if loaded.get(character, ("", None))[0] != version:
                            load(character, version)
                        else:
                            loaded.move_to_end(character)
                        _, model = loaded[character]
                        size = model.input_size
                        tensor = tensors.get(size)
                        if tensor is None:
                            tensor = tensors[size] = tensor_for_image(image, size)
                        score = score_tensor(model, tensor)
                        limit = limits.get(character, default_limit)
                        results.append(
                            {
                                "status": "ok",
                                "character": character,
                                "version": version,
                                "input_size": size,
                                "score": score,
                                "threshold": limit,
                                "judgment": judgment(score, limit),
                                "score_is_calibrated_probability": False,
                            }
                        )
                    except Exception as exc:
                        loaded.pop(character, None)
                        results.append({"status": "model_error", "character": character, "error": str(exc)})
                result = {"status": "ok" if results else "no_model", "results": results}
        except Exception as exc:
            result = {"status": "model_error", "error": str(exc)}
        print(json.dumps(result, ensure_ascii=False), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["train", "serve"])
    parser.add_argument("root", type=Path)
    parser.add_argument("job", nargs="?")
    args = parser.parse_args()
    if args.operation == "train":
        train_job(args.root, args.job)
    else:
        serve(args.root)


if __name__ == "__main__":
    main()
