"""Refuse stale, malformed or contradictory concept-review evidence.

Recompute topology from the bound immutable mesh bytes and require exact result
fields. For CSG, validate every observed empty-intersection metric and named
input/pose against the manifest; independent rerun of CSG still required.
Not cryptographic fraud resistance or a physical-fit/print release.
"""
import json,sys,struct
from PIL import Image
from pose_manifest import (ROOT,verify_manifest,manifest_digest,ManifestError,
                           load_json,canonical,mesh_path)
from validate_meshes import ACCEPTED_BASELINE,check_mesh
from check_clearances import PAIRS as BARE_PAIRS
from check_plug_clearances import PAIRS as PLUG_PAIRS,comparison_metadata,local_sensor_poses

def require(test,reason):
    if not test:raise ManifestError(reason)

def read(name):
    # JSON's default decoder permits duplicate keys, bool-as-int comparisons,
    # NaN/Infinity and exponent overflow. Strict loader rejects duplicate keys
    # and special nonfinite tokens; canonical serialization also rejects
    # float overflow to infinity anywhere in report. Exact canonical match
    # below rejects inconsistent values/types, extra/missing fields.
    value=load_json((ROOT/name).read_text())
    canonical(value)
    return value

def keyed_rows(rows,ident,expected):
    require(type(rows) is list and len(rows)==len(expected),f"missing/unexpected {ident} report entries")
    output={}
    for row in rows:
        require(type(row) is dict and type(row.get(ident)) is str,f"malformed {ident} entry")
        name=row[ident]
        require(name in expected and name not in output,f"unexpected/duplicate {ident} entry")
        output[name]=row
    require(set(output)==set(expected),f"missing {ident} entry")
    return output

def exact(actual,expected,label):
    # JSON normalization, rather than Python dict equality (True==1 or False==0).
    require(canonical(actual)==canonical(expected),f"stale or inconsistent {label}")

def expected_empty(name,digest):
    return {"pair":name,"result":"empty intersection","triangles":0,
            "signed_volume_mm3":0,"openscad_rc":1,"pass":True,
            "source_manifest_sha256":digest}

def main():
    m=verify_manifest();digest=manifest_digest(m)
    topology=keyed_rows(read("validation.json"),"file",ACCEPTED_BASELINE)
    bare=keyed_rows(read("clearance.json"),"pair",BARE_PAIRS)
    plug=read("plug-clearance.json")
    for filename,row in topology.items():
        # Independent of the stored report's pass/digest, remeasure topology,
        # exact triangles, bounds/extents, volume and defects from the actual
        # hash-bound shipped mesh. No user editable stored metric is trusted.
        current=check_mesh(ROOT/"exports"/filename)
        current["source_manifest_sha256"]=digest
        current["accepted_baseline_geometry_pass"]=(
            current["canonical_geometry_sha256"]==ACCEPTED_BASELINE[filename])
        require(current["topology_pass"] is True and current["accepted_baseline_geometry_pass"] is True
                and current["sha256"]==m["provenance"]["export_sha256"][filename],
                f"failed/changed topology in actual mesh {filename}")
        exact(row,current,f"topology report {filename}")

    for name,row in bare.items():
        a,b=BARE_PAIRS[name]
        expected=expected_empty(name,digest)
        expected.update(files=[mesh_path(a).name,mesh_path(b).name],
                        poses_mm=[m["test_poses"][a],m["test_poses"][b]])
        exact(row,expected,f"bare comparison report {name}")

    require(type(plug) is dict and "results" in plug,"malformed plugged-proxy report")
    names={x[0] for x in PLUG_PAIRS}
    rows=keyed_rows(plug["results"],"pair",names)
    expected_header={"version":m["candidate"],"units":m["units"],
                     "source_manifest_sha256":digest,"sensor_local_poses_mm":local_sensor_poses(m),
                     "plug_boxes":m["plug_boxes"]}
    exact({k:v for k,v in plug.items() if k!="results"},expected_header,"plug comparison report header")
    for name,reference,other,other_is_plug in PLUG_PAIRS:
        expected=expected_empty(name,digest)
        expected.update(comparison_metadata(m,reference,other,other_is_plug))
        exact(rows[name],expected,f"plug comparison report {name}")

    with Image.open(ROOT/"preview.png") as preview:
        require(preview.info.get("PoseManifestSHA256")==digest and preview.info.get("Candidate")==m["candidate"],
                "preview not tied to current pose manifest")
        preview.verify()
    require(manifest_digest(verify_manifest())==digest,"manifest changed during report check")
    print(f"Concept review evidence eligible (8 topology / 15 bare / 9 plug + preview): {digest}")

if __name__=="__main__":
    try:main()
    except (OSError,ValueError,TypeError,KeyError,ManifestError,AssertionError,
            struct.error,OverflowError,IndexError) as exc:sys.exit(f"REPORT ELIGIBILITY FAILED: {exc}")
