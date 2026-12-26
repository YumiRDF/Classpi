"""Generate and validate the source-derived ClassPi enclosure pose contract.

Only 'build' writes a manifest, after all eight meshes have been freshly exported
to staging. 'check' rederives the exact canonical payload from OpenSCAD and hashes
the current sources and all mesh bytes; any stale/missing/tampered data fails
before preview, mesh validation or clash consumers can use it.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
CANDIDATE = "TAK-ENC-001 v0.1.3"
MANIFEST = ROOT / "pose-manifest.json"
EXPORTS = ("electronics-tray","electronics-lid","room-air-tray","room-air-lid",
           "airgap-bridge","led-caddy","led-faceplate","pi-reference")
FROZEN_REFS = {
 "am2302-reference.stl":"abaded8a05518b846d05e81559223238d2968f50a81447ba664a8fff3b3e5a2c",
 "bme-bmp280-reference.stl":"08de72acdfa601481bb2ef7fb4c49da0fdbabcb7defe2d3aed5b47e829d7f9b1",
 "traffic-light-reference.stl":"85d7a045cde994a98c45ecff9c17da947be4150638c6caadc771b6126b30f844",
}
REFERENCE_PACKAGE = "89d272f31c3f2a08fa1b4f6de60c1e3fbd0f7ec0bedd566368630f67b8b3a191"
NAMES = (set(EXPORTS) - {"airgap-bridge"}) | {p[:-4] for p in FROZEN_REFS} | {"bridge-left","bridge-right"}
SOURCES = ("parameters.scad","enclosure.scad","pose_manifest.py","validate_meshes.py",
           "check_clearances.py","check_plug_clearances.py","check_reports.py","preview.py",
           "export.sh","COMPONENT-REFERENCES.sha256","test_pose_manifest.py")
DIMENSION_VECTORS = {"electronics_bay","room_air_pod","indicator_cassette","bridge","pi_pcb"}
DIMENSION_NUMBERS = {
 "electronics_lid_t","room_air_lid_t","indicator_face_t","air_gap","led_service_gap",
 "wall","pi_mount_d","pi_standoff","cooler_wire_envelope"
}
SEATING_KEYS={"fit_seating_gap","bridge_preview_lift","exploded_lid_lift"}
TOP_KEYS={"schema_version","candidate","units","dimensions","seating","poses","test_poses","plug_boxes","preview_markers"}
REF_NAMES={p[:-4] for p in FROZEN_REFS}

class ManifestError(RuntimeError): pass

def require(condition, message):
    if not condition: raise ManifestError(message)

def sha(path):
    path=Path(path)
    require(path.is_file() and not path.is_symlink(),f"missing or nonregular input: {path.name}")
    return hashlib.sha256(path.read_bytes()).hexdigest()

def canonical(data):
    return json.dumps(data,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")

def manifest_digest(data):
    return hashlib.sha256(canonical(data)).hexdigest()

def reject_constant(token):
    raise ManifestError(f"non-finite JSON token {token}")

def unique_object(rows):
    out={}
    for key,value in rows:
        require(key not in out,f"duplicate JSON key {key}")
        out[key]=value
    return out

def load_json(text):
    return json.loads(text,object_pairs_hook=unique_object,parse_constant=reject_constant)

def named_rows(rows,keys,field):
    require(type(rows) is list, f"{field}: expected array")
    result={}
    for row in rows:
        require(type(row) is list and len(row)==2 and type(row[0]) is str, f"{field}: malformed row")
        name,val=row
        require(name not in result,f"{field}: duplicate row {name}")
        result[name]=val
    require(set(result)==set(keys),f"{field}: missing or unexpected entries")
    return result

def num(x, label, positive=False):
    require(type(x) in (float,int) and math.isfinite(x),f"{label}: expected finite number")
    require(not positive or x>0,f"{label}: must be positive")
    return x

def vec(x,label,n=3,positive=False):
    require(type(x) is list and len(x)==n,f"{label}: expected vector of length {n}")
    return [num(v,label,positive) for v in x]

def validated_payload(rows):
    m=named_rows(rows,TOP_KEYS,"source echo")
    require(type(m["schema_version"]) is int and m["schema_version"]==1,"unsupported manifest schema")
    require(m["candidate"]==CANDIDATE and m["units"]=="mm","candidate or coordinate-unit mismatch")
    d=named_rows(m["dimensions"],DIMENSION_VECTORS|DIMENSION_NUMBERS|{"pi_mounts"},"dimensions")
    for key in DIMENSION_VECTORS: vec(d[key],key,positive=True)
    for key in DIMENSION_NUMBERS: num(d[key],key,positive=True)
    require(type(d["pi_mounts"]) is list and len(d["pi_mounts"])==4,"need four Pi mounts")
    for xy in d["pi_mounts"]: vec(xy,"Pi mount",2,positive=True)
    seating=named_rows(m["seating"],SEATING_KEYS,"seating")
    for key in SEATING_KEYS:num(seating[key],key,positive=True)
    poses=named_rows(m["poses"],NAMES,"poses")
    tested=named_rows(m["test_poses"],NAMES,"test_poses")
    for name in NAMES:
        vec(poses[name],f"{name} pose")
        vec(tested[name],f"{name} test pose")
    # Explicit invariant: x/y are identical; only documented comparison seating
    # gaps differ from nominal assembly. No invented placement from Python.
    gap=seating["fit_seating_gap"]
    raised={"electronics-lid","pi-reference","room-air-lid","led-faceplate"}
    bridges={"bridge-left","bridge-right"}
    for name in NAMES:
        expected=list(poses[name])
        if name in raised: expected[2]+=gap
        elif name in bridges: expected[2]+=gap-seating["bridge_preview_lift"]
        require(all(math.isclose(a,b,abs_tol=1e-4,rel_tol=0) for a,b in zip(expected,tested[name])),
                f"{name}: nominal/test seating mismatch")
    plug={}
    require(type(m["plug_boxes"]) is list,"plug_boxes: expected array")
    for row in m["plug_boxes"]:
        require(type(row) is list and len(row)==4 and type(row[0]) is str,"malformed plug box")
        name,local,size,world=row
        require(name in REF_NAMES and name not in plug,"unexpected or duplicate plug box")
        vec(local,name+" relative plug origin")
        vec(size,name+" plug dimensions",positive=True)
        vec(world,name+" world plug origin")
        require(all(math.isclose(a+b,c,abs_tol=1e-4,rel_tol=0)
                    for a,b,c in zip(poses[name],local,world)),f"{name}: plug world pose mismatch")
        plug[name]={"local_origin_mm":local,"size_mm":size,"world_origin_mm":world}
    require(set(plug)==REF_NAMES,"missing plug boxes")
    markers=named_rows(m["preview_markers"],{"1","2","3","4"},"preview_markers")
    for xyz in markers.values():vec(xyz,"preview marker")
    m.update(dimensions=d,seating=seating,poses=poses,test_poses=tested,plug_boxes=plug,preview_markers=markers)
    return m

def command(args,timeout):
    try:
        p=subprocess.run(args,cwd=ROOT,capture_output=True,text=True,timeout=timeout)
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise ManifestError(f"OpenSCAD unavailable or timed out: {exc}") from exc
    return p

def openscad_version():
    p=command(["openscad","--version"],15)
    require(p.returncode==0,"cannot identify OpenSCAD")
    version=(p.stdout+p.stderr).strip()
    require(version.startswith("OpenSCAD version "),"unexpected OpenSCAD version output")
    return version

def derive_source():
    with tempfile.TemporaryDirectory(dir=ROOT,prefix="pose-echo-") as temp:
        out=Path(temp)/"poses.echo"
        p=command(["openscad","--hardwarnings","-D",'part="manifest"',"-o",str(out),"enclosure.scad"],60)
        require(p.returncode==0 and out.is_file(),"source failed to emit contract: "+(p.stdout+p.stderr).strip()[:500])
        rows=[]
        for line in out.read_text().splitlines():
            require(line.startswith("ECHO: "),f"source contract error: {line[:250]}")
            rows.append(load_json(line[6:]))
        return validated_payload(rows)

def source_hashes():
    return {name:sha(ROOT/name) for name in SOURCES}

def reference_hashes():
    current={name:sha(ROOT/"component-references"/name) for name in FROZEN_REFS}
    require(current==FROZEN_REFS,"frozen accepted component mesh changed")
    return current

def export_hashes(directory):
    require(set(p.name for p in Path(directory).glob("*.stl"))=={name+".stl" for name in EXPORTS},
            "complete exact eight STL output set required")
    return {name+".stl":sha(Path(directory)/(name+".stl")) for name in EXPORTS}

def derive_bound(directory):
    # Detect a source or dependency edit while OpenSCAD is deriving the contract.
    before=source_hashes()
    refs=reference_hashes()
    version=openscad_version()
    payload=derive_source()
    require(before==source_hashes() and refs==reference_hashes(),"source changed during derivation")
    payload["provenance"]={
      "source_sha256":before,
      "openscad_version":version,
      "component_reference_package_sha256":REFERENCE_PACKAGE,
      "component_reference_sha256":refs,
      "export_sha256":export_hashes(directory),
    }
    return payload

def verify_manifest():
    require(MANIFEST.is_file() and not MANIFEST.is_symlink(),"pose manifest missing; rebuild with ./export.sh")
    try:
        saved=load_json(MANIFEST.read_text())
        actual=derive_bound(ROOT/"exports")
        require(canonical(saved)==canonical(actual),
                "pose manifest stale or tampered; source or mesh bytes differ. Rebuild with ./export.sh")
    except (OSError,ValueError,TypeError) as exc:
        raise ManifestError(f"cannot validate pose manifest: {exc}") from exc
    return actual

def build():
    # Build uses fresh meshes, never blesses pre-existing exports against a new source hash.
    before=source_hashes();refs=reference_hashes()
    derive_source()  # fail invalid/unsafe candidate before touching owned exports
    with tempfile.TemporaryDirectory(dir=ROOT,prefix="pose-build-") as temp:
        stage=Path(temp)
        for part in EXPORTS:
            p=command(["openscad","--hardwarnings","--export-format","binstl",
                       "-D",f'part="{part}"',"-o",str(stage/(part+".stl")),"enclosure.scad"],120)
            require(p.returncode==0 and (stage/(part+".stl")).is_file(),
                    f"failed to build {part}: {(p.stdout+p.stderr).strip()[:400]}")
            print(f"Built {part}",file=sys.stderr)
        require(before==source_hashes() and refs==reference_hashes(),"source changed during build")
        payload=derive_bound(stage)
        require(payload["provenance"]["source_sha256"]==before,"source changed before manifest bind")
        candidate=stage/"manifest.json"
        candidate.write_text(json.dumps(payload,indent=2,sort_keys=True,allow_nan=False)+"\n")
        dest=ROOT/"exports";dest.mkdir(exist_ok=True)
        for name in EXPORTS:
            os.replace(stage/(name+".stl"),dest/(name+".stl"))
        os.replace(candidate,MANIFEST)
    return verify_manifest()

def mesh_path(name):
    if name in REF_NAMES:return ROOT/"component-references"/(name+".stl")
    if name in {"bridge-left","bridge-right"}:return ROOT/"exports"/"airgap-bridge.stl"
    require(name in EXPORTS,"unknown mesh part "+name)
    return ROOT/"exports"/(name+".stl")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("build","check","inspect-source"))
    args=parser.parse_args()
    try:
        if args.action=="inspect-source":
            data=derive_source()
            print(json.dumps(data,indent=2,sort_keys=True,allow_nan=False))
            return
        data=build() if args.action=="build" else verify_manifest()
        print(f"Source-derived pose manifest verified: {manifest_digest(data)}")
    except (ManifestError,OSError,ValueError,TypeError) as exc:
        sys.exit(f"POSE MANIFEST FAILED: {exc}")

if __name__=="__main__":main()
