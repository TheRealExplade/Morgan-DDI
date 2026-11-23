"""Run the experimental saved P2 model or open the combined research viewer."""

import argparse
import json
import os
from pathlib import Path
from unittest.mock import patch

from ddi.data.cache import NetworkDisabled
from ddi.property_ml.web import create_app as property_app
from ui import readonly, server

from .runtime import Scorer


def services_for(db):
    with patch.dict(os.environ, {"DDI_DB": f"sqlite:///{db.resolve().as_posix()}"}):
        return readonly.services()


def create_app(db, p1_model):
    from flask import request

    app = property_app(db, p1_model, Path("."))
    scorer = Scorer(services_for(db))
    page = app.view_functions["index"]()
    app.view_functions["index"] = lambda: page.replace(
        "</head>", '<meta name="ddi-direct" content="enabled">\n</head>', 1)

    @app.post("/api/direct-ddi")
    def direct_ddi():
        body = request.get_json(silent=True)
        names = server.names_from({**body, "mode": "pair"}) if isinstance(body, dict) else None
        if names is None:
            return server.response({"error": "Enter two drug names."}), 400
        return server.response(scorer.check(names))

    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True, help="Read-only DDI database snapshot")
    parser.add_argument("--online", action="store_true", help="Enable uncached identity lookup in memory")
    modes = parser.add_subparsers(dest="command", required=True)
    check = modes.add_parser("check")
    check.add_argument("names", nargs=2)
    web = modes.add_parser("web")
    web.add_argument("--port", type=int, default=8002)
    web.add_argument("--p1-model", type=Path, default=Path("models/p1-chembl-cyp3a4-v1/model.joblib"))
    args = parser.parse_args()
    os.environ["DDI_OFFLINE"] = "0" if args.online else "1"
    if args.command == "check":
        try:
            result = Scorer(services_for(args.db)).check(args.names)
        except NetworkDisabled:
            parser.error("Identity lookup is missing from the local cache. Try an available name or use --online.")
        server.guard_view(result)
        print(json.dumps(result, indent=2))
        return
    app = create_app(args.db, args.p1_model)
    print(f"Experimental direct-DDI viewer at http://127.0.0.1:{args.port}", flush=True)
    app.run(host="127.0.0.1", port=args.port, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
