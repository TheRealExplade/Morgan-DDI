"""Check the shipped inference profile against the documented demo cases over HTTP."""

from __future__ import annotations

import argparse
import json
import math
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def smoke(base_url: str) -> None:
    def call(path, payload=None, expected=200):
        headers = {"Content-Type": "application/json"} if payload is not None else {}
        request = Request(base_url + path, data=payload, headers=headers)
        started = time.monotonic()
        try:
            response = urlopen(request, timeout=65)
        except HTTPError as error:
            response = error
        with response:
            body = response.read()
            assert response.status == expected, (path, response.status, body[:160])
            assert response.headers.get("X-Content-Type-Options") == "nosniff", path
            print(f"{path}: {response.status}, {len(body):,} bytes, {time.monotonic()-started:.2f}s")
            return json.loads(body) if response.headers.get_content_type() == "application/json" else body

    def analyse(names):
        result = call("/api/analyse", json.dumps({"drugs": names}).encode())
        statuses = {sub["name"]: sub["status"] for sub in result["subsystems"]}
        assert statuses["baseline-p1-r2"] == "available", statuses
        assert statuses["drug-groups"] == "available", statuses
        assert statuses["direct-p2"] == "unavailable", statuses
        for pair in result["pairs"]:
            assert pair["p2"]["status"] == "subsystem_unavailable", pair
            assert pair["documented"]["status"] == "unavailable", pair
            assert len(pair["trace"]) == 10, pair
        return result

    assert call("/api/health") == {"ok": True}
    assert b"Unified DDI research dashboard" in call("/")
    assert b"api/analyse" in call("/static/app.js")
    assert len(call("/api/evaluation")["groups"]["per_class"]) == 6
    for preset in call("/api/presets"):
        result = analyse(preset["drugs"])
        assert len(result["pairs"]) == math.comb(len(preset["drugs"]), 2)
        evidence_classes = {entry for pair in result["pairs"] for entry in pair["evidence_classes"]}
        assert set(preset["expect"]).issubset(evidence_classes), (preset["id"], evidence_classes)
        if preset["id"] == "p1-hypothesis":
            assert any(f["rule_id"] == "R-007" for f in result["pairs"][0]["r2_findings"])
            econazole = next(d for d in result["drugs"] if d["canonical_name"] == "econazole")
            assert econazole["p1"]["status"] == "accepted"
            assert math.isclose(econazole["p1"]["probability"], 0.9608704787477416, abs_tol=1e-10)
            assert econazole["p1"]["threshold"] == 0.6443414492336824
            assert econazole["fingerprint"]["on_bits"]
        if preset["id"] == "group-hypothesis":
            assert any(c["id"] == "DG-002" for c in result["pairs"][0]["group_candidates"])
            meclizine = next(d for d in result["drugs"] if d["canonical_name"] == "meclizine")
            rows = {row["group"]: row for row in meclizine["groups"]}
            assert len(rows) == 6 and rows["sert"]["gate_outcome"] == "excluded"
            assert rows["herg"]["gate_outcome"] == "eligible"
            assert math.isclose(rows["herg"]["probability"], 0.8102675135189906, abs_tol=1e-10)

    unknown = analyse(["fluoxetine", "ondansetron", "zz-not-an-offline-drug"])
    assert len(unknown["pairs"]) == 1
    assert unknown["unresolved"][0]["status"] == "not_in_offline_registry"
    call("/api/analyse", b'["not-an-object"]', expected=400)
    call("/api/analyse", json.dumps({"drugs": ["a" * 101, "caffeine"]}).encode(), expected=400)
    call("/api/analyse", b" " * 4097, expected=413)
    call("/deployment/public.sqlite", expected=404)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url", help="Use the actual Render HTTPS URL or http://127.0.0.1:5055")
    smoke(parser.parse_args().base_url.rstrip("/"))
