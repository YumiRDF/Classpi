#!/usr/bin/env python3
"""Isolated TAK-ENC-SERVICE-001 v0.1.0, provisional geometry study only.

Replays frozen v0.1.3 nominal assembly and box assumptions. The approved
geometry is read-only: copy technical inputs into a private temp directory
before invoking the existing source/mesh validator. No printable STL output.
"""
import argparse
import hashlib
import importlib
import json
import math
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

VERSION = "TAK-ENC-SERVICE-001 v0.1.0"
BASE_COMMIT = "889a062bd39501de71688459a54fc502c3e36e2b"
REVIEWED_DIGEST = "70e30a03b027bc50730c42494ea3d294c4d846e0af84653aca2624ae82b3bed5"
SOURCE_SHA = {
 "COMPONENT-REFERENCES.sha256": "633c61a38b15074a9bcdfcd3a19abc9c26bc94ef862b7c21bb4498e4c17cc51d",
 "check_clearances.py": "211bbf98d2c43b299d4c5250426b7eb4f31c0ff0b3e684d0a2e0cac05e2b3e3b",
 "check_plug_clearances.py": "9f937913b8f39ad09aca8a46f626e757c83eca6c33dd3bf04f3b580685ebafb2",
 "check_reports.py": "fd1e226784e95a2376bcd68c1ff393da315e980e927a86ce06fbbdd66d1a9eb2",
 "enclosure.scad": "221502cd43db622d19a5bcfe596d479508ae3d7e8b0da5a23c0813f345933871",
 "export.sh": "c54632d69ca1ac4630f4c01e5841470ed19b8d2eb186fa9d40c6e1e080b4bf49",
 "parameters.scad": "5bf3398d4becffb7c6eda6e097970edcf98af606047ddb5d924cf0de3f3ea84c",
 "pose_manifest.py": "d6a4e6c6d0a21f29b4d39cd9fc4770b0cfbb44dcf7af71934b0aade53c94ec9e",
 "preview.py": "6b032460536d8e72c94f38d0d6c0b98dcbef7103e8c9f0412170272314728f6f",
 "test_pose_manifest.py": "45e698c3a008141799086a0270c448859f6a363293beb3717c3aa374608f1c65",
 "validate_meshes.py": "f48e8f61c195f911ff9398b142fed729f05afd805fb36ef92f423fd59a5ded6c",
}
DISTANCES = (0, 1, 3, 5, 8)
PLUG_NAMES = ("am2302-reference","bme-bmp280-reference","traffic-light-reference")
REFERENCE_AXES = {
 "am2302-reference": "Bare four straight leads; nominal exposed 7.5 +/- 0.5 mm.",
 "bme-bmp280-reference": "Modeled horizontal four-pin angle header, nominal proxy length 6 mm only.",
 "traffic-light-reference": "Modeled horizontal right-angle header, nominal proxy length 7.5 mm only.",
}

def require(condition, msg):
    if not condition: raise RuntimeError(msg)

def sha(path):
    require(path.is_file() and not path.is_symlink(), f"Regular file required: {path.name}")
    return hashlib.sha256(path.read_bytes()).hexdigest()

def box(origin, size):
    require(len(origin)==len(size)==3 and all(math.isfinite(x) for x in origin+size)
            and all(s>0 for s in size), "Invalid box")
    return {"origin_mm":[round(v,8) for v in origin],"size_mm":[round(v,8) for v in size]}

def end_box(b,d):
    x,y,z=b["origin_mm"]; return box([x,y-d,z],b["size_mm"])

def sweep_box(b,d):
    x,y,z=b["origin_mm"];a,h,c=b["size_mm"]
    return box([x,y-d,z],[a,h+d,c])

def box_bounds(b):
    return [[o,o+s] for o,s in zip(b["origin_mm"],b["size_mm"])]

def box_expr(b):
    return f'translate({json.dumps(b["origin_mm"])}) cube({json.dumps(b["size_mm"])});'

def separation(a,b):
    # Conservative broad phase: only strictly separated bounding boxes bypass CSG.
    # Includes binary STL precision and source translation error allowance.
    return max(max(a[j][0]-b[j][1],b[j][0]-a[j][1]) for j in range(3))

def endpoint_and_sweep(b, d):
    return {"withdrawn_endpoint":end_box(b,d),"swept_interval":sweep_box(b,d)}

def intersect_csg(temp, name, first, second, first_bounds, second_bounds, force=False):
    gap=separation(first_bounds,second_bounds)
    if not force and gap>0.0001:
        return {"result":"aabb_strict_separation","max_axis_separation_mm":round(gap,6),
                "triangles":0,"signed_volume_mm3":0.0,"openscad_rc":None}
    # Each call uses a unique fresh temp directory, never the canonical input folder.
    with tempfile.TemporaryDirectory(dir=temp,prefix="intersection-") as p:
        p=Path(p); scad=p/"pair.scad"; out=p/"intersection.stl"
        scad.write_text("intersection(){"+first+second+"}\n",encoding="utf-8")
        run=subprocess.run(["openscad","--hardwarnings","--export-format","binstl",
                "-o",str(out),str(scad)],text=True,capture_output=True,timeout=90)
        msg=run.stderr+run.stdout
        if not out.exists() and run.returncode==1 and "Current top level object is empty" in msg:
            # Empty CSG intersection, not proof of positive clearance or absence of contact.
            return {"result":"empty_csg","triangles":0,"signed_volume_mm3":0.0,"openscad_rc":1}
        require(run.returncode==0 and out.is_file() and out.stat().st_size>84,
                f"CSG indeterminate/error at {name}: rc={run.returncode}, {msg[-350:]}")
        data=out.read_bytes(); n=struct.unpack_from("<I",data,80)[0]
        require(n>0 and len(data)==84+50*n,f"Malformed CSG STL at {name}")
        # Measure in a local origin to minimize cancellation, preserving signed volume.
        anchor=None; vv=[]
        for t in struct.iter_unpack("<12fH",data[84:]):
            vertices=[t[i:i+3] for i in (3,6,9)]
            require(all(math.isfinite(v) for vert in vertices for v in vert),"Nonfinite CSG vertex")
            if anchor is None: anchor=vertices[0]
            a,b,c=[tuple(v-i for v,i in zip(vert,anchor)) for vert in vertices]
            vv.append((a[0]*(b[1]*c[2]-b[2]*c[1])+a[1]*(b[2]*c[0]-b[0]*c[2])+a[2]*(b[0]*c[1]-b[1]*c[0]))/6)
        vol=math.fsum(vv)
        require(vol>1e-8,f"CSG returned nonempty but nonpositive/tiny volume at {name}")
        return {"result":"positive_volume_intersection","triangles":n,
                "signed_volume_mm3":round(vol,9),"openscad_rc":0}

def is_obstruction(row):
    return row["result"]=="positive_volume_intersection"

def control_tests(temp):
    # Travel longer than moving-box Y width is necessary for an interior-only obstacle.
    # 2 mm synthetic block and 8 mm stroke: endpoints Y=[0,2] and [-8,-6].
    b=box([0,0,0],[2,2,2]); d=8
    controls=[]
    for name, obstacle, expected in (
        ("unobstructed synthetic control",box([3,-4,.5],[1,1,1]),(False,False,False)),
        ("interior-only synthetic obstruction",box([.5,-4,.5],[1,1,1]),(False,False,True)),
        ("seated synthetic collision",box([.5,.5,.5],[1,1,1]),(True,False,True)),
    ):
        shapes={"seated":b,**endpoint_and_sweep(b,d)}
        results={}
        for phase, shape in shapes.items():
            results[phase]=intersect_csg(temp,name+"/"+phase,box_expr(shape),box_expr(obstacle),
                                         box_bounds(shape),box_bounds(obstacle),force=True)
        measured=tuple(is_obstruction(r) for r in results.values())
        require(measured==expected,f"Control failed {name}: {measured} != {expected}")
        if expected[2]: require(abs(results["swept_interval"]["signed_volume_mm3"]-1)<1e-6,
                                 f"Control expected 1 mm^3 intersection: {name}")
        controls.append({"control":name,"moving_box":b,"obstacle":obstacle,"stroke_mm":d,
                         "results":results,"expected_obstructions":list(expected)})
    return controls

def bounds_from_stl(path, pose):
    data=path.read_bytes();n=struct.unpack_from("<I",data,80)[0]
    require(n>0 and len(data)==84+50*n,f"Malformed source STL: {path.name}")
    lo=[math.inf]*3;hi=[-math.inf]*3
    for t in struct.iter_unpack("<12fH",data[84:]):
        for i in (3,6,9):
            for j in range(3):
                v=t[i+j]+pose[j]
                require(math.isfinite(v),f"Nonfinite source STL: {path.name}")
                lo[j]=min(lo[j],v);hi[j]=max(hi[j],v)
    return [[a,b] for a,b in zip(lo,hi)]

def isolate_inputs(src, dest):
    # Only exact technical inputs are copied; no private photos, logs or archive.
    dest.mkdir()
    for name,digest in SOURCE_SHA.items():
        path=src/name
        require(sha(path)==digest,f"Source differs from published v0.1.3: {name}")
        shutil.copyfile(path,dest/name)
    shutil.copyfile(src/"pose-manifest.json",dest/"pose-manifest.json")
    for folder in ("exports","component-references"):
        (dest/folder).mkdir()
        for path in (src/folder).glob("*.stl"):
            require(path.is_file() and not path.is_symlink(),f"Invalid source mesh: {path.name}")
            shutil.copyfile(path,dest/folder/path.name)

def validated_inputs(isolate):
    # Load exact copied scripts only after their published hash pins are confirmed.
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(isolate))
    pm=importlib.import_module("pose_manifest")
    vm=importlib.import_module("validate_meshes")
    manifest=pm.verify_manifest()
    require(manifest["provenance"]["source_sha256"]==SOURCE_SHA,"Unexpected source provenance")
    require(manifest["candidate"]=="TAK-ENC-001 v0.1.3" and manifest["units"]=="mm",
            "Wrong concept or units")
    rows=[vm.check_mesh(isolate/"exports"/name) for name in sorted(vm.ACCEPTED_BASELINE)]
    require(len(rows)==8 and all(r["topology_pass"] and
            r["canonical_geometry_sha256"]==vm.ACCEPTED_BASELINE[r["file"]] for r in rows),
            "Canonical accepted enclosure geometry mismatch")
    return pm,manifest,rows

def experiment(src, working):
    with tempfile.TemporaryDirectory(dir=working,prefix="isolated-service-study-") as tmp:
        tmp=Path(tmp); isolate=tmp/"inputs"
        isolate_inputs(src,isolate)
        pm,m,geometry=validated_inputs(isolate)
        digest=pm.manifest_digest(m)
        controls=control_tests(tmp)
        poses=m["test_poses"]
        plug_boxes={name:box(m["plug_boxes"][name]["world_origin_mm"],m["plug_boxes"][name]["size_mm"])
                    for name in PLUG_NAMES}
        fixed={}
        for name,pose in sorted(poses.items()):
            path=pm.mesh_path(name)
            fixed[name]={"kind":"fixed_mesh","file":path.name,"pose_mm":pose,
                         "bounds":bounds_from_stl(path,pose),
                         "expr":f'translate({json.dumps(pose)}) import({json.dumps(str(path))});'}
        for name,b in plug_boxes.items():
            fixed["plug:"+name]={"kind":"other_assumed_seated_plug","box":b,
                                 "bounds":box_bounds(b),"expr":box_expr(b)}
        comparisons=[];summary=[]
        for name,b in plug_boxes.items():
            obstacles={n:o for n,o in fixed.items() if n not in (name,"plug:"+name)}
            # All other fixed shell/board meshes and other seated plug boxes.
            # Own mating proxy necessarily contains the male pins and its body;
            # own body/pin/housing contact is deliberately not validated.
            cache={}
            for d in DISTANCES:
                interval=endpoint_and_sweep(b,d)
                shapes={"seated":b,**interval}
                phases={}
                for phase,shape in shapes.items():
                    rows=[]
                    for obstacle,o in obstacles.items():
                        key=(obstacle,tuple(shape["origin_mm"]),tuple(shape["size_mm"]))
                        if key not in cache:
                            cache[key]=intersect_csg(tmp,f"{name}/{d}/{phase}/{obstacle}",
                                                    box_expr(shape),o["expr"],box_bounds(shape),o["bounds"])
                        rows.append({"obstacle":obstacle,"kind":o["kind"],
                                     **cache[key]})
                    phases[phase]=rows
                blocks={phase:[r["obstacle"] for r in rows if is_obstruction(r)]
                        for phase,rows in phases.items()}
                require(not blocks["seated"],f"Prior accepted seated pose clash in expanded obstacle set: {name}")
                # Both endpoint boxes fill the entire axial swept cuboid for
                # every tested actual proxy because its Y extent exceeds 8 mm.
                # This does not hold for the synthetic narrow-moving-box control.
                require(d<=b["size_mm"][1],"Proxy stroke exceeds Y extent: note control model")
                require(set(blocks["swept_interval"])==set(blocks["seated"])|set(blocks["withdrawn_endpoint"]),
                        f"Swept/endpoint obstruction relation inconsistent: {name}/{d}")
                comparisons.append({"reference":name,"stroke_mm":d,"boxes":shapes,"results":phases})
                summary.append({"reference":name,"stroke_mm":d,"seated_obstructions":blocks["seated"],
                                "withdrawn_obstructions":blocks["withdrawn_endpoint"],
                                "swept_obstructions":blocks["swept_interval"],
                                "sweep_result":"modeled_obstruction" if blocks["swept_interval"]
                                      else "no_positive_volume_intersection_in_assumed_path",
                                "physical_serviceability":"UNVERIFIED"})
        require(pm.manifest_digest(pm.verify_manifest())==digest,"Isolated input changed during experiment")
        return {"version":VERSION,"scope":"PROVISIONAL RIGID CAD BOX STUDY ONLY",
                "base_commit":BASE_COMMIT,"source_manifest_sha256":digest,
                "exact_reviewed_binary_set":digest==REVIEWED_DIGEST,
                "openscad_version":m["provenance"]["openscad_version"],
                "source_sha256":m["provenance"]["source_sha256"],
                "reference_sha256":m["provenance"]["component_reference_sha256"],
                "mesh_sha256":m["provenance"]["export_sha256"],
                "preserved_canonical_geometry":{r["file"]:r["canonical_geometry_sha256"] for r in geometry},
                "coordinate_units":"mm",
                "assumption":{"direction_withdrawal":[0,-1,0],"direction_insertion":[0,1,0],
                 "stroke_trials_mm":list(DISTANCES),
                 "trial_limit_basis":"8 mm only an illustrative trial inspired by AM2302 nominal exposed lead upper value; BME/LED actual stroke unmeasured, not physical maximum or connector range.",
                 "proxy_axis_evidence":REFERENCE_AXES,"own_mating_reference":"excluded; own pin/housing/body fit unverified",
                 "other_plugs":"fixed at seated example poses; simultaneous movement unverified",
                 "contact":"intersection volume only; exact contact, tolerances, rotation, finger/tool access, alternate assembly steps, separate wires, flex/bend/strain relief and actual mating engagement UNVERIFIED",
                 "sweep_validity":"moving axis-aligned box, pure axial translation, constant orientation; continuously covers all translations; endpoint union equals swept cube for studied actual box extents and distances.",
                 "unsupported_routes":"UNVERIFIED"},
                "controls":controls,"summary":summary,"comparisons":comparisons,
                "physical_serviceability":"UNVERIFIED","physical_fit":"UNVERIFIED","print_authorized":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline",required=True,type=Path,help="Exact or fresh reproducible v0.1.3 directory; read-only")
    parser.add_argument("--work-dir",type=Path,default=Path(__file__).parent,help="Writable scratch only for temporary isolated input copies")
    args=parser.parse_args()
    src=args.baseline.resolve();working=args.work_dir.resolve()
    require(src!=working and src not in working.parents,"Work dir cannot write in input baseline directory")
    result=experiment(src,working)
    print(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))

if __name__=="__main__":
    main()
