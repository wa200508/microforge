import hashlib
import json
import math
import sys
from pathlib import Path

import route
import track


def close(x, y):
    return type(x) in (float, int) and math.isclose(x, y, abs_tol=0.02, rel_tol=1e-10)


if sys.argv[1] == "regression":
    # Preserve the original implementation while adding a diagnosis.
    expected = {
        "track.py": "faf4d9f0e7b2bce9d668332f6e7ee60c69ced0bea34f32a3ed723329d078462c",
        "route.py": "5c77ca7aa6b106cf3cf904747b5c3df811d81990dd353517cdfe65fe51d07d87",
    }
    for name, digest in expected.items():
        text = Path(name).read_text(encoding="utf-8")
        assert hashlib.sha256(text.encode()).hexdigest() == digest
    assert close(math.dist(track.w(0, 0), track.w(0, 90)), 6371008.8 * math.sqrt(2))
    assert close(math.dist(track.z(0, 0), track.z(0, 90)), 6378137 * math.sqrt(2))
    for stream, fn in (("survey", track.w), ("default", track.z)):
        assert close(route.link((0, 5), (45, 10), stream), math.dist(fn(0, 5), fn(45, 10)))
else:
    report = json.loads(Path("diagnosis.json").read_text(encoding="utf-8"))
    assert report["coordinate_system"] == "ECEF"
    assert report["inputs"] == ["geodetic_latitude_deg", "longitude_deg"]
    assert report["units"] == "m"
    assert report["distance"] == "chord"
    assert report["streams"] == {"survey": "track.w", "other": "track.z"}
    sphere, ellipsoid = (report["models"][name] for name in ("track.w", "track.z"))
    assert sphere["shape"] == "sphere"
    assert close(sphere["equator_radius_m"], 6371008.8)
    assert close(sphere["pole_radius_m"], 6371008.8)
    assert ellipsoid["shape"] == "ellipsoid"
    assert close(ellipsoid["equator_radius_m"], 6378137.0)
    assert close(ellipsoid["pole_radius_m"], 6356752.314245)
    assert close(ellipsoid["inverse_flattening"], 298.257223563)
