"""Mesh topology checks for the six ClassPi prototype exports, stdlib-only."""
from collections import defaultdict
from pathlib import Path
import hashlib
import json
import math
import struct
import sys


EXPECTED_EXTENTS = {
    # Conservative mm intervals based on intentionally provisional dimensions.
    "am2302-reference.stl": [(15.3,15.5),(32.7,32.9),(7.7,7.9)],
    "bme-bmp280-reference.stl": [(11.4,11.6),(20.4,20.6),(4.9,5.3)],
    "traffic-light-reference.stl": [(20.9,21.1),(63.4,63.6),(11.6,12.0)],
    "am2302-fit-coupon.stl": [(23.3,23.5),(28.2,28.4),(3.5,3.7)],
    "bme-bmp280-fit-coupon.stl": [(19.4,19.6),(13.4,13.6),(6.5,6.7)],
    "traffic-light-fit-coupon.stl": [(28.9,29.1),(11.4,11.6),(6.0,6.2)],
}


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
    results=[check_mesh(directory/name) for name in sorted(EXPECTED_EXTENTS)]
    print(json.dumps(results,indent=2))
    return 0 if all(r["topology_pass"] for r in results) else 1


if __name__=="__main__":
    sys.exit(main())
