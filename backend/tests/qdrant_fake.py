"""Atmintyje veikianti „Qdrant“ REST API dalis, kurią naudoja kortų ir būsenų atnaujinimas bei paieška."""

import json
from urllib.parse import unquote

import httpx


class FakeQdrant:
    """The small part of the Qdrant REST API the updater uses, kept in memory."""

    def __init__(self):
        self.collections: dict[str, dict] = {}
        self.aliases: dict[str, str] = {}
        self.fail_upserts = False
        self.queries: list[dict] = []
        self.scrolls: list[dict] = []

    def add(self, name: str, metadata: dict, points: list[dict], vectors: dict | None = None):
        self.collections[name] = {"metadata": metadata, "vectors": vectors or {},
                                  "points": {p["id"]: p for p in points}}

    def points(self, alias: str) -> dict[str, dict]:
        return self.collections[self.aliases[alias]]["points"]

    def metadata(self, alias: str) -> dict:
        return self.collections[self.aliases[alias]]["metadata"]

    def client(self) -> httpx.Client:
        return httpx.Client(base_url="http://qdrant", transport=httpx.MockTransport(self))

    def __call__(self, request: httpx.Request) -> httpx.Response:
        method, path = request.method, unquote(request.url.path)
        body = json.loads(request.content) if request.content else {}
        if path == "/aliases":
            rows = [{"alias_name": a, "collection_name": c} for a, c in self.aliases.items()]
            return self.ok({"aliases": rows})
        if path == "/collections" and method == "GET":
            return self.ok({"collections": [{"name": name} for name in self.collections]})
        if path == "/collections/aliases":
            for action in body["actions"]:
                if "delete_alias" in action:
                    del self.aliases[action["delete_alias"]["alias_name"]]
                else:
                    row = action["create_alias"]
                    self.aliases[row["alias_name"]] = row["collection_name"]
            return self.ok(True)
        _, _, name, *rest = path.split("/")
        if rest[:1] == ["points"]:
            name = self.aliases.get(name, name)     # paieška ir skaitymas veikia ir per alias
        if rest == ["exists"]:
            return self.ok({"exists": name in self.collections})
        if not rest and method == "PUT":
            self.add(name, body["metadata"], [], body.get("vectors"))
            return self.ok(True)
        if not rest and method == "DELETE":
            del self.collections[name]
            return self.ok(True)
        if not rest and method == "GET":
            return self.ok({"config": {"metadata": self.collections[name]["metadata"]}})
        if rest == ["index"]:
            return self.ok({})
        if rest == ["points"] and method == "PUT":
            if self.fail_upserts:
                return httpx.Response(500, json={"status": {"error": "disk full"}})
            for point in body["points"]:
                self.collections[name]["points"][point["id"]] = point
            return self.ok({})
        if rest == ["points"] and method == "POST":
            points = self.collections[name]["points"]
            return self.ok([points[i] for i in body["ids"] if i in points])
        if rest == ["points", "delete"]:
            for point_id in body["points"]:
                self.collections[name]["points"].pop(point_id, None)
            return self.ok({})
        if rest == ["points", "scroll"]:
            self.scrolls.append(body)
            must = (body.get("filter") or {}).get("must") or []
            points = sorted((p for p in self.collections[name]["points"].values()
                             if all(self.matches(p["payload"].get(m["key"]), m["match"]) for m in must)),
                            key=lambda p: p["id"])
            start = body.get("offset") or 0
            page = points[start:start + body["limit"]]
            end = start + len(page)
            return self.ok({"points": page, "next_page_offset": end if end < len(points) else None})
        if rest == ["points", "query"]:
            self.queries.append(body)
            filters = body.get("filter") or {}
            found = []
            for point in self.collections[name]["points"].values():

                payload = point["payload"]
                if not all(self.matches(payload.get(m["key"]), m["match"]) for m in filters.get("must", [])):
                    continue
                if any(self.matches(payload.get(m["key"]), m["match"]) for m in filters.get("must_not", [])):
                    continue
                score = sum(a * b for a, b in zip(body["query"], point["vector"], strict=True))
                if score >= body.get("score_threshold", float("-inf")):
                    found.append({"id": point["id"], "score": score, "payload": payload})
            found.sort(key=lambda p: -p["score"])
            start = body.get("offset", 0)
            return self.ok({"points": found[start:start + body["limit"]]})
        raise AssertionError(f"Unexpected Qdrant call {method} {path}")

    @staticmethod
    def matches(value, match: dict) -> bool:
        if "text" in match:
            return isinstance(value, str) and match["text"].casefold() in value.casefold()
        values = value if isinstance(value, list) else [value]
        wanted = match["any"] if "any" in match else [match["value"]]
        return any(v in wanted for v in values)

    @staticmethod
    def ok(result):
        return httpx.Response(200, json={"result": result})
