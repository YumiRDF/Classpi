"""Check source-derived approximate attached-plug envelopes against shell/other proxies.
No real cable bend, physical plug fit or axial insertion claim.
"""
import json,sys
from pose_manifest import verify_manifest,manifest_digest,ManifestError,mesh_path
from check_clearances import run_expr_pair,mesh_expr

# Test topology only: every origin, size and test pose is derived by OpenSCAD.
PAIRS=[
 ("AM2302 approximate attached plug vs pod","am2302-reference","room-air-tray",False),
 ("BME/BMP approximate attached plug vs pod","bme-bmp280-reference","room-air-tray",False),
 ("LED approximate attached plug vs cassette","traffic-light-reference","led-caddy",False),
 ("AM2302 approximate plug vs vented pod lid","am2302-reference","room-air-lid",False),
 ("BME/BMP approximate plug vs vented pod lid","bme-bmp280-reference","room-air-lid",False),
 ("AM2302 vs BME/BMP approximate plug envelopes","am2302-reference","bme-bmp280-reference",True),
 ("AM2302 approximate plug vs other bare PCB","am2302-reference","bme-bmp280-reference",False),
 ("BME/BMP approximate plug vs other bare package","bme-bmp280-reference","am2302-reference",False),
 ("LED approximate plug vs replaceable faceplate","traffic-light-reference","led-faceplate",False),
]

def box_expr(box):
    return f'translate({json.dumps(box["world_origin_mm"])}) cube({json.dumps(box["size_mm"])});'

def comparison_metadata(m,plug,other,other_is_plug):
    boxes=m["plug_boxes"];poses=m["test_poses"]
    first={"kind":"approximate_plug","reference":plug,"box":boxes[plug]}
    second=({"kind":"approximate_plug","reference":other,"box":boxes[other]} if other_is_plug else
            {"kind":"mesh","reference":other,"file":mesh_path(other).name,"pose_mm":poses[other]})
    return {"first":first,"second":second}

def local_sensor_poses(m):
    poses=m["test_poses"];pod=poses["room-air-tray"]
    return {name:[round(v-p,6) for p,v in zip(pod,poses[name])]
            for name in ("am2302-reference","bme-bmp280-reference")}

def main():
    try:m=verify_manifest()
    except ManifestError as exc:sys.exit(f"POSE MANIFEST FAILED: {exc}")
    digest=manifest_digest(m);boxes=m["plug_boxes"];poses=m["test_poses"]
    results=[]
    for name,plug,other,other_is_plug in PAIRS:
        expr2=box_expr(boxes[other]) if other_is_plug else mesh_expr(other,poses[other])
        result=run_expr_pair(name,box_expr(boxes[plug]),expr2)
        result["source_manifest_sha256"]=digest
        result.update(comparison_metadata(m,plug,other,other_is_plug))
        results.append(result)
    if manifest_digest(verify_manifest())!=digest:sys.exit("POSE MANIFEST changed during checks")
    local=local_sensor_poses(m)
    report={"version":m["candidate"],"units":m["units"],"source_manifest_sha256":digest,
            "sensor_local_poses_mm":local,"plug_boxes":boxes,"results":results}
    print(json.dumps(report,indent=2))
    sys.exit(0 if all(x["pass"] for x in results) else 1)
if __name__=="__main__":main()
