"""Reproduce proxy-versus-coupon volume clash gate using OpenSCAD and exported STLs.
Clearance is a CAD fixture check only: actual board and printed tolerances unknown.
"""
import argparse
import json
from pathlib import Path
import struct
import subprocess
import tempfile

HERE=Path(__file__).parent
PARTS={"am2302":2.4,"bme-bmp280":5.4,"traffic-light":4.9}
# Small positive gap avoids coincident seating surfaces; fixture tests collision, not actual fit.
GAP=0.02

def signed_volume(path):
    data=path.read_bytes()
    n=struct.unpack_from("<I",data,80)[0]
    assert len(data)==84+50*n
    v=0
    for t in struct.iter_unpack("<12fH",data[84:]):
        a,b,c=t[3:6],t[6:9],t[9:12]
        v+=(a[0]*(b[1]*c[2]-b[2]*c[1])+a[1]*(b[2]*c[0]-b[0]*c[2])
             +a[2]*(b[0]*c[1]-b[1]*c[0]))/6
    return n, v

def check(part,z,source):
    with tempfile.TemporaryDirectory(prefix="classpi-clearance-",dir=HERE) as tmp:
        tmp=Path(tmp)
        spec=tmp/"check.scad"
        out=tmp/"overlap.stl"
        comp=source/"exports"/f"{part}-reference.stl"
        gauge=source/"exports"/f"{part}-fit-coupon.stl"
        assert comp.is_file() and gauge.is_file()
        spec.write_text(f'intersection() {{ import("{gauge.resolve()}"); '
                        f'translate([0,0,{z+GAP}]) import("{comp.resolve()}"); }}\n')
        p=subprocess.run(["openscad","--hardwarnings","--export-format","binstl",
                          "-o",str(out),str(spec)],capture_output=True,text=True,timeout=60)
        log=p.stdout+p.stderr
        n=0
        vol=0.
        outcome="execution error"
        if out.exists() and out.stat().st_size>84:
            n,vol=signed_volume(out)
            if p.returncode==0 and vol>1e-5:
                outcome="positive-volume intersection"
        elif not out.exists() and "Current top level object is empty" in log:
            outcome="empty intersection"
        return {"component":part,"pose_z_mm":round(z+GAP,4),"comparison_gap_mm":GAP,
                "result":outcome,"intersection_triangle_count":n,
                "signed_intersection_volume_mm3":round(vol,6),
                "openscad_rc":p.returncode,"proxy_clearance_pass":outcome=="empty intersection"}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,default=HERE)
    parser.add_argument("--part",choices=list(PARTS))
    args=parser.parse_args()
    parts=[args.part] if args.part else PARTS
    results=[check(p,PARTS[p],args.source) for p in parts]
    print(json.dumps(results,indent=2))
    raise SystemExit(0 if all(r["proxy_clearance_pass"] for r in results) else 1)

if __name__=="__main__":main()
