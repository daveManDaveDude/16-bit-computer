"""Compare the resident HDMI route, including pin settings, to the TV-tested designs."""
from pathlib import Path
import sys
import json

if "ctx" in globals():
    sys.path.insert(0,str(Path.cwd()))
    from d16 import audit

    def capture(path):
        return audit.capture(ctx,json.loads(Path(path).read_bytes())["modules"]["top"])

    audit.verify(capture("build/dock/routed.json"))
