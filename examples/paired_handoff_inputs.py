from pathlib import Path
from tempfile import TemporaryDirectory
import json

from tests.support import LocalService


def seed_inputs(request):
    def post(path, **body):
        status, result = request("POST", path, body=body)
        if status != 201:
            raise RuntimeError(f"{path} returned {status}: {result}")
        return result

    base = post("/manuscripts", manuscript_id="paired-lesson", segments=["甲", "乙"], breakpoint_positions=[])
    full = post("/proofs", version_id=base["version_id"])
    revision = post("/edits", manuscript_id="paired-lesson", parent_version_id=base["version_id"],
                    op="delete", segment_ids=[base["segments"][0]["segment_id"]])
    easy = post("/proofs", version_id=revision["version_id"])
    if [[item["text"] for item in proof["items"]] for proof in (full, easy)] != [["甲", "乙"], ["乙"]]:
        raise RuntimeError("unexpected proof contents")

    pair_id = "lesson-pair"
    pair = {"pair_id": pair_id, "editions": [
        {"proof_id": proof["proof_id"], "segments": [[item["item_id"] for item in proof["items"]]]}
        for proof in (full, easy)
    ]}

    def grant(proof, start, end):
        return {"proof_id": proof["proof_id"], "segment_no": 1, "start": start, "end": end}

    def source(source_id, texts, *authorizations):
        return {"pair_id": pair_id, "source_id": source_id, "texts": texts,
                "authorizations": list(authorizations)}

    return {
        "pair": pair,
        "sources": [
            source("X", ["甲", "乙"], grant(full, 0, 2), grant(easy, 1, 2)),
            source("Y", ["甲", "乙"], grant(full, 0, 2)),
            source("Z", ["乙"], grant(easy, 0, 1)),
        ],
        "touching_source": source("S", ["甲", "乙", "乙"], grant(full, 0, 2), grant(easy, 2, 3)),
        "invalid_source": source("W", ["乙", "甲"], grant(easy, 0, 1), grant(full, 0, 2)),
    }


def main():
    with TemporaryDirectory(prefix="paired-handoff-inputs-") as directory:
        service = LocalService(Path(directory) / "studio.sqlite3")
        service.start()
        try:
            inputs = seed_inputs(service.request)
            print(json.dumps(inputs, ensure_ascii=False, indent=2))
        finally:
            service.stop()


if __name__ == "__main__":
    main()
