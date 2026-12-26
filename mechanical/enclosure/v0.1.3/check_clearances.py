"""Static bare-proxy mesh checks at source-derived named assembly seating poses."""
from pathlib import Path
import tempfile, subprocess, struct, json, sys
from pose_manifest import ROOT,verify_manifest,manifest_digest,mesh_path,ManifestError

PAIRS={
 "Pi nominal board proxy vs electronics tray":("pi-reference","electronics-tray"),
 "Pi nominal proxy vs lid":("pi-reference","electronics-lid"),
 "electronics lid seating":("electronics-tray","electronics-lid"),
 "room-air pod lid seating":("room-air-tray","room-air-lid"),
 "AM2302 preview placement vs pod":("am2302-reference","room-air-tray"),
 "AM2302 preview placement vs pod lid":("am2302-reference","room-air-lid"),
 "BME/BMP preview placement vs pod":("bme-bmp280-reference","room-air-tray"),
 "BME/BMP preview placement vs pod lid":("bme-bmp280-reference","room-air-lid"),
 "LED proxy vs caddy":("traffic-light-reference","led-caddy"),
 "LED proxy vs replaceable faceplate":("traffic-light-reference","led-faceplate"),
 "LED faceplate seating":("led-caddy","led-faceplate"),
 "left bridge seating vs electronics":("bridge-left","electronics-tray"),
 "left bridge seating vs pod":("bridge-left","room-air-tray"),
 "right bridge seating vs electronics":("bridge-right","electronics-tray"),
 "right bridge seating vs pod":("bridge-right","room-air-tray"),
}

def volume(path):
    data=path.read_bytes();n=struct.unpack_from("<I",data,80)[0]
    if len(data)!=84+50*n:raise ValueError("malformed intersection STL")
    v=0
    for t in struct.iter_unpack("<12fH",data[84:]):
        a,b,c=t[3:6],t[6:9],t[9:12]
        v+=(a[0]*(b[1]*c[2]-b[2]*c[1])+a[1]*(b[2]*c[0]-b[0]*c[2])+a[2]*(b[0]*c[1]-b[1]*c[0]))/6
    return n,v

def mesh_expr(name,pose):
    return f'translate({json.dumps(pose)}) import({json.dumps(str(mesh_path(name)))});'

def run_expr_pair(name,first,second):
    with tempfile.TemporaryDirectory(dir=ROOT,prefix="clash-") as temp:
        temp=Path(temp);scad=temp/"pair.scad";out=temp/"intersection.stl"
        scad.write_text("intersection(){"+first+second+"}\n")
        p=subprocess.run(["openscad","--hardwarnings","--export-format","binstl","-o",str(out),str(scad)],
                         capture_output=True,text=True,timeout=90)
        msg=p.stderr+p.stdout;n=0;v=0;result="export error"
        if out.exists() and out.stat().st_size>84:
            n,v=volume(out);result="nonempty intersection"
        elif not out.exists() and p.returncode==1 and "Current top level object is empty" in msg:
            result="empty intersection"
        return {"pair":name,"result":result,"triangles":n,"signed_volume_mm3":round(v,6),
                "openscad_rc":p.returncode,"pass":result=="empty intersection"}

def main():
    try:m=verify_manifest()
    except ManifestError as exc:sys.exit(f"POSE MANIFEST FAILED: {exc}")
    digest=manifest_digest(m)
    poses=m["test_poses"]
    report=[]
    for name,(first,second) in PAIRS.items():
        a,b=poses[first],poses[second]
        result=run_expr_pair(name,mesh_expr(first,a),mesh_expr(second,b))
        result.update(files=[mesh_path(first).name,mesh_path(second).name],poses_mm=[a,b],
                      source_manifest_sha256=digest)
        report.append(result)
    if manifest_digest(verify_manifest())!=digest:sys.exit("POSE MANIFEST changed during checks")
    print(json.dumps(report,indent=2))
    sys.exit(0 if all(x["pass"] for x in report) else 1)

if __name__=="__main__":main()
