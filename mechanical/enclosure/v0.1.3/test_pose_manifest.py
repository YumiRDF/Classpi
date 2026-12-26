"""Reproducible, isolated negative tests. Never modify/rebuild the accepted original."""
import json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
from pose_manifest import ROOT,verify_manifest,manifest_digest

def require(test,reason):
    if not test:raise AssertionError(reason)

def run(directory,*cmd):
    p=subprocess.run([sys.executable,"-B",*cmd],cwd=directory,capture_output=True,text=True,timeout=120)
    return p

def fail_closed(directory,*cmd,reason=None):
    p=run(directory,*cmd)
    require(p.returncode!=0,f"unexpected success: {cmd}")
    msg=(p.stdout+p.stderr).strip()
    require(("POSE MANIFEST FAILED" in msg or "REPORT ELIGIBILITY FAILED" in msg),
            f"nonzero exit without explicit eligibility failure: {cmd}: {msg[-400:]}")
    if reason:require(reason in msg,f"wrong failure reason: {cmd}: {msg[-400:]}")
    return {"command":list(cmd),"rc":p.returncode,"rejected":True,"message":msg[-420:]}

def clone(sibling,name):
    target=sibling/name
    shutil.copytree(ROOT,target,ignore=shutil.ignore_patterns(
        "__pycache__","pose-build-*","pose-echo-*","clash-*","plug-clash-*","source-contract.echo"))
    return target

def replace_once(path,old,new):
    s=path.read_text()
    require(s.count(old)==1,f"mutation anchor changed: {old}")
    path.write_text(s.replace(old,new,1))

def mutate_report_case(directory,name,edit,raw=False):
    """Temporarily mutate a report in a private cloned candidate only."""
    path=directory/name;original=path.read_text()
    try:
        if raw:
            revised=edit(original)
        else:
            report=json.loads(original)
            edit(report)
            revised=json.dumps(report,indent=2,allow_nan=True)+"\n"
        require(revised!=original,"report mutation made no change")
        path.write_text(revised)
        return fail_closed(directory,"check_reports.py")
    finally:path.write_text(original)

def duplicate_pass(text):
    old='"pass": true'
    require(old in text,"no pass key for duplicate-key mutation")
    return text.replace(old,old+', "pass": true',1)

def exponent_overflow(text):
    old='"signed_volume_mm3": 0'
    require(old in text,"no zero intersection volume for exponent mutation")
    return text.replace(old,'"signed_volume_mm3": 1e309',1)

def main():
    baseline=verify_manifest();digest=manifest_digest(baseline)
    report={"baseline_manifest_sha256":digest,"mutants":{}}
    with tempfile.TemporaryDirectory(dir=ROOT.parent,prefix="classpi-pose-mutation-") as temp:
        temp=Path(temp)
        tamper=clone(temp,"tamper")
        manifest=tamper/"pose-manifest.json"; original=json.loads(manifest.read_text())
        original["poses"]["am2302-reference"][1]+=1
        manifest.write_text(json.dumps(original))
        preview_hash=(tamper/"preview.png").read_bytes()
        checks=[("pose_manifest.py","check"),("validate_meshes.py",),("check_clearances.py",),
                ("check_plug_clearances.py",),("preview.py",),("check_reports.py",)]
        report["mutants"]["hand_edited_pose"]=[fail_closed(tamper,*cmd,reason="stale or tampered") for cmd in checks]
        require((tamper/"preview.png").read_bytes()==preview_hash,"rejected preview modified output")
        y20=clone(temp,"returned-y20")
        params=y20/"parameters.scad"
        replace_once(params,"am_pose=[17,23,","am_pose=[17,20,")
        replace_once(params,"bme_pose=[52,23,","bme_pose=[52,20,")
        before=(y20/"pose-manifest.json").read_bytes()
        report["mutants"]["returned_sensor_y20"]=[
            fail_closed(y20,"pose_manifest.py","inspect-source"),
            fail_closed(y20,"pose_manifest.py","check"),
            fail_closed(y20,"pose_manifest.py","build"),
        ]
        require((y20/"pose-manifest.json").read_bytes()==before,"rejected source build modified manifest")
        gap=clone(temp,"gap26")
        replace_once(gap/"parameters.scad","air_gap=24;","air_gap=26;")
        p=run(gap,"pose_manifest.py","inspect-source")
        require(p.returncode==0,"gap source inspection failed")
        changed=json.loads(p.stdout)
        require(changed["dimensions"]["air_gap"]==26 and changed["poses"]["room-air-tray"][1]
                ==baseline["poses"]["room-air-tray"][1]+2,"gap source poses didn't move")
        require(changed["dimensions"]["bridge"][1]==baseline["dimensions"]["bridge"][1]+2,
                "bridge length didn't follow source")
        report["mutants"]["changed_air_gap"]={
            "source_inspection":{"air_gap_mm":changed["dimensions"]["air_gap"],
                                 "room_air_pod_pose_mm":changed["poses"]["room-air-tray"],
                                 "bridge_dimensions_mm":changed["dimensions"]["bridge"]},
            "old_manifest_checks":[fail_closed(gap,"pose_manifest.py","check",reason="stale or tampered"),
                                  fail_closed(gap,"check_clearances.py",reason="stale or tampered"),
                                  fail_closed(gap,"preview.py",reason="stale or tampered")]}
        bad_report=clone(temp,"bad-report")
        rows_path=bad_report/"clearance.json";rows=json.loads(rows_path.read_text())
        rows[0]["source_manifest_sha256"]="0"*64;rows_path.write_text(json.dumps(rows))
        report["mutants"]["stale_report_digest"]=[fail_closed(bad_report,"check_reports.py",reason="stale")]
        contradictory=clone(temp,"contradictory-report")
        cases=[
            ("bare_nonempty_metrics","clearance.json",lambda a:a[0].update(triangles=12,signed_volume_mm3=1.5,openscad_rc=0),False),
            ("plug_nonempty_metrics","plug-clearance.json",lambda a:a["results"][0].update(triangles=100,signed_volume_mm3=93.7438,openscad_rc=0),False),
            ("mesh_topology_defects","validation.json",lambda a:a[0].update(boundary_edges=2,nonmanifold_edges=1),False),
            ("mesh_wrong_triangle_count","validation.json",lambda a:a[0].update(triangles=a[0]["triangles"]+1),False),
            ("mesh_nonpositive_volume","validation.json",lambda a:a[0].update(signed_volume_mm3=0),False),
            ("mesh_wrong_components","validation.json",lambda a:a[0].update(components=2),False),
            ("mesh_wrong_bounds","validation.json",lambda a:a[0]["bounds_mm"][0].__setitem__(1,a[0]["bounds_mm"][0][1]+0.1),False),
            ("bare_wrong_files","clearance.json",lambda a:a[0]["files"].__setitem__(0,"led-faceplate.stl"),False),
            ("bare_wrong_pose","clearance.json",lambda a:a[0]["poses_mm"][0].__setitem__(2,999),False),
            ("plug_wrong_reference","plug-clearance.json",lambda a:a["results"][0]["second"].__setitem__("file","led-faceplate.stl"),False),
            ("plug_wrong_local_sensor_summary","plug-clearance.json",lambda a:a["sensor_local_poses_mm"]["am2302-reference"].__setitem__(1,20),False),
            ("triangle_boolean_not_integer","clearance.json",lambda a:a[0].update(triangles=False),False),
            ("pass_integer_not_boolean","plug-clearance.json",lambda a:a["results"][0].update({"pass":1}),False),
            ("duplicate_json_pass_key","clearance.json",duplicate_pass,True),
            ("nonfinite_json_nan","clearance.json",lambda a:a[0].update(signed_volume_mm3=float("nan")),False),
            ("nonfinite_json_exponent_overflow","clearance.json",exponent_overflow,True),
        ]
        for key,file,edit,raw in cases:
            report["mutants"][key]=[mutate_report_case(contradictory,file,edit,raw)]
        require(run(contradictory,"check_reports.py").returncode==0,
                "restored baseline did not regain report eligibility")
    require(manifest_digest(verify_manifest())==digest,"baseline changed during negative tests")
    report["pass"]=True
    print(json.dumps(report,indent=2))
if __name__=="__main__":main()
