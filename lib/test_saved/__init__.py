from __future__ import annotations

import json


def rewritten(text: str, **fields: object) -> str:
    document = json.loads(text)
    document.update(fields)
    return json.dumps(document)


def relinked(text: str, libclang: str) -> str:
    document = json.loads(text)
    document["options"]["--libclang"] = [libclang]
    return json.dumps(document)
