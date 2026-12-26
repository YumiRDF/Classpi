"""Mesh topology checks for the eight ClassPi concept exports, stdlib-only."""
from collections import defaultdict
from pathlib import Path
import hashlib
import json
import math
import struct
import sys
from pose_manifest import verify_manifest,manifest_digest,ManifestError


EXPECTED_EXTENTS = {
 "electronics-tray.stl": [(97.7,97.9),(75.7,75.9),(39.5,39.7)],
 "electronics-lid.stl": [(97.7,97.9),(68.7,68.9),(2.7,2.9)],
 "room-air-tray.stl": [(75.9,76.1),(59.9,60.1),(21.9,22.1)],
 "room-air-lid.stl": [(75.9,76.1),(52.9,53.1),(2.5,2.7)],
 "airgap-bridge.stl": [(9.9,10.1),(23.1,23.3),(2.9,3.1)],
 "led-caddy.stl": [(31.9,32.1),(78.9,79.1),(13.9,14.1)],
 "led-faceplate.stl": [(31.9,32.1),(78.9,79.1),(2.7,2.9)],
 "pi-reference.stl": [(89.9,90.1),(57.9,58.1),(19.5,19.7)],
}

# Reliability-only patch must preserve independently accepted v0.1.1 shapes.
ACCEPTED_BASELINE = {'airgap-bridge.stl': 'fb8b2d8a843078f53943ee83fdc9539775dc8a611168362b1c730ee19c358e71', 'electronics-lid.stl': '78141d52039fa9ceb7f37623ac7f234951403716959d40794629d11f57ffc955', 'electronics-tray.stl': '50ddcdd920e399caaa06ad18c15e776dcdcfc785e5e369674ce1306bfc37fe5f', 'led-caddy.stl': '20f538e4d6b5df35f2d93d4c17cfd0d7398477b00fbcf6612f1224683021d8d8', 'led-faceplate.stl': '5f05f6db7b39fa81f0956de2b2b866349194d1349dbf54760b6ac47e18ee430d', 'pi-reference.stl': '7767ace604ead3efa1c0b71b3cc556aa57ca17077da6f811c394c8c83d5b9bdb', 'room-air-lid.stl': '6c8935481ee1511e6510f67d5c367d52ca3cc4878a8aa1eab60c93f62c35ff50', 'room-air-tray.stl': '20314a7b63b402c0f560b2c06477a16c98db77181877775f4051491227641201'}


def cross(a,b):
    return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])

def minus(a,b):
    return tuple(x-y for x,y in zip(a,b))

def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def check_mesh(path):
    b = path.read_bytes()
    n = struct.unpack_from("<I",b,80)[0]
    assert len(b)==84+50*n and n>0, f"{path.name}: malformed binary STL"
    edges=defaultdict(list)
    vertex_faces=defaultdict(set)
    tris=[]
    vertices=set()
    volume=0.0
    degenerate=0
    for i,rec in enumerate(struct.iter_unpack("<12fH",b[84:])):
        tri=tuple(tuple(round(v,5) or 0.0 for v in rec[3+j:6+j]) for j in (0,3,6))
        assert all(math.isfinite(v) for p in tri for v in p), f"{path}: nonfinite vertex"
        a,c,d=tri
        area2=cross(minus(c,a),minus(d,a))
        if len(set(tri))<3 or dot(area2,area2)<1e-14:
            degenerate+=1
        volume+=dot(a,cross(c,d))/6
        vertices.update(tri)
        tris.append(tri)
        for v in tri:
            vertex_faces[v].add(i)
        for u,v in ((a,c),(c,d),(d,a)):
            edge=tuple(sorted((u,v)))
            edges[edge].append((i,(u,v)==edge))
    boundary=sum(len(e)==1 for e in edges.values())
    nonmanifold=sum(len(e)>2 for e in edges.values())
    mismatched=sum(len(e)==2 and e[0][1]==e[1][1] for e in edges.values())
    adj=defaultdict(set)
    local_adj=defaultdict(lambda:defaultdict(set))
    for (u,v), e in edges.items():
        if len(e)==2:
            a,d=e[0][0],e[1][0]
            adj[a].add(d);adj[d].add(a)
            for vertex in (u,v):
                local_adj[vertex][a].add(d);local_adj[vertex][d].add(a)
    def reachable(start,graph):
        visited=set(); stack=[start]
        while stack:
            i=stack.pop()
            if i not in visited:
                visited.add(i);stack.extend(graph[i]-visited)
        return visited
    remain=set(range(n));components=0
    while remain:
        components+=1
        remain-=reachable(next(iter(remain)),adj)
    split_fan=sum(reachable(next(iter(faces)),local_adj[v])!=faces for v,faces in vertex_faces.items())
    bounds=[[min(p[j] for p in vertices),max(p[j] for p in vertices)] for j in range(3)]
    extent=[round(hi-lo,4) for lo,hi in bounds]
    within=all(lo<=e<=hi for e,(lo,hi) in zip(extent,EXPECTED_EXTENTS[path.name]))
    no_duplicates=len({tuple(sorted(t)) for t in tris})==len(tris)
    ok=(not any((degenerate,boundary,nonmanifold,mismatched,split_fan))
        and components==1 and volume>0 and within and no_duplicates)
    return {
        "file":path.name,"triangles":n,"bounds_mm":bounds,"extents_mm":extent,
        "signed_volume_mm3":round(volume,4),"components":components,
        "degenerate_triangles":degenerate,"boundary_edges":boundary,
        "nonmanifold_edges":nonmanifold,"inconsistent_orientations":mismatched,
        "split_vertex_fans":split_fan,"duplicate_triangles":not no_duplicates,
        "expected_bounds_pass":within,"sha256":hashlib.sha256(b).hexdigest(),
        "canonical_geometry_sha256":hashlib.sha256(json.dumps(
            sorted(tuple(sorted(t)) for t in tris),separators=(",",":")
        ).encode()).hexdigest(),
        "topology_pass":ok,
    }


def main():
    directory=Path(__file__).parent/"exports"
    try:m=verify_manifest()
    except ManifestError as exc:sys.exit(f"POSE MANIFEST FAILED: {exc}")
    digest=manifest_digest(m)
    results=[check_mesh(directory/name) for name in sorted(EXPECTED_EXTENTS)]
    for row in results:
        row["source_manifest_sha256"]=digest
        row["accepted_baseline_geometry_pass"]=row["canonical_geometry_sha256"]==ACCEPTED_BASELINE[row["file"]]
    if manifest_digest(verify_manifest())!=digest:sys.exit("POSE MANIFEST changed during validation")
    print(json.dumps(results,indent=2))
    return 0 if all(r["topology_pass"] and r["accepted_baseline_geometry_pass"] for r in results) else 1


if __name__=="__main__":
    sys.exit(main())
