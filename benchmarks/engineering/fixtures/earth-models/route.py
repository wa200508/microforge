from math import dist

import track


def link(p, q, stream):
    v = track.w if stream == "survey" else track.z
    return dist(v(*p), v(*q))
