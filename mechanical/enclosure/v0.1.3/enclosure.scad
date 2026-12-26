// TAK-ENC-001 | draft mechanical concept | 7 separate shell pieces
include <parameters.scad>
part="exploded";
show_plug_keepouts=false; // visual overlay only in assembly views
$fn=40;
eps=.04;
module rrect2(w,d,r) {
  translate([r,r]) offset(r=r) square([w-2*r,d-2*r]);
}
module plate(w,d,t,r=2) {
  linear_extrude(t) rrect2(w,d,r);
}
module tray(w,d,h,t,base) {
  difference() {
    plate(w,d,h,2);
    translate([t,t,base]) plate(w-2*t,d-2*t,h-base+eps,0.8);
  }
}
module through_at(x,y,d,z0,h) {
  translate([x,y,z0]) cylinder(d=d,h=h);
}
module posts(w,d,h,base,spacing=edge_post) {
  for(x=[spacing,w-spacing],y=[spacing,d-spacing])
    through_at(x,y,case_boss_od,base-eps,h-base+eps);
}
module pilot_holes(w,d,h,spacing=edge_post) {
  for(x=[spacing,w-spacing], y=[spacing,d-spacing])
    through_at(x,y,case_pilot_d,h-case_pilot_depth,case_pilot_depth+eps);
}
module lid_holes(w,d,t,spacing=edge_post) {
  for(x=[spacing,w-spacing], y=[spacing,d-spacing])
    through_at(x,y,case_edge_hole_d,-eps,t+2*eps);
}
module slot_x(len,r,t) {
  hull() for(x=[r,len-r]) translate([x,r,0]) cylinder(r=r,h=t);
}
module north_lug(x){translate([x-lug_w/2,bay_d-2,0])cube([lug_w,lug_reach+2,floor_t]);}
module electronics_tray() {
  difference() {
    union() {
      tray(bay_w,bay_d,bay_h,wall,floor_t);
      posts(bay_w,bay_d,bay_h,floor_t);
      for(p=pi_mounts)
        through_at(pcb_x+p[0],pcb_y+p[1],pi_post_od,floor_t-eps,pi_standoff+eps);
      for(x=bridge_x) north_lug(x);
    }
    // Broad, open-top service regions; no printing over giant bridges.
    translate([south_open[0],-eps,south_open[2]]) cube([south_open[1]-south_open[0],wall+1,bay_h]);
    translate([bay_w-wall-1,east_open[0],east_open[2]]) cube([wall+1+eps,east_open[1]-east_open[0],bay_h]);
    translate([-eps,west_sd_open[0],west_sd_open[2]]) cube([wall+1,west_sd_open[1]-west_sd_open[0],bay_h]);
    translate([north_wire_open[0],bay_d-wall-1,north_wire_open[2]]) cube([north_wire_open[1]-north_wire_open[0],wall+1+eps,bay_h]);
    // West low intake slots outside SD region, small span only.
    for(y=[9:4:17]) translate([-eps,y,10]) cube([wall+eps*2,2.4,11]);
    for(y=[49:4:57]) translate([-eps,y,10]) cube([wall+eps*2,2.4,11]);
    pilot_holes(bay_w,bay_d,bay_h);
    for(p=pi_mounts) through_at(pcb_x+p[0],pcb_y+p[1],pi_post_through_d,-eps,pcb_z+eps*2);
    for(x=bridge_x) through_at(x,bay_d+lug_center,case_edge_hole_d,-eps,floor_t+2*eps);
  }
}
module electronics_lid() {
  difference() {
    plate(bay_w,bay_d,lid_t,2);
    lid_holes(bay_w,bay_d,lid_t);
    // Offset vents away from pod-facing edge. Board GPIO/installed cooling layout unknown.
    for(x=[10:14:bay_w-17], y=[10:6:bay_d-19])
        translate([x,y,-eps]) slot_x(10,1.5,lid_t+2*eps);
  }
}
module south_lug(x) {
  translate([x-lug_w/2,-lug_reach,0]) cube([lug_w,lug_reach+2,floor_t]);
}
module room_air_tray() {
  difference() {
    union() {
      tray(pod_w,pod_d,pod_h,wall,pod_floor);
      posts(pod_w,pod_d,pod_h-0.15,pod_floor); // slight pilot-boss relief below lid rim
      for(x=bridge_x) south_lug(x-pod_x);
      // Removable non-final carrier rails; do not constrain actual sensor PCB.
      // Long narrow parts run along Y near enclosure sides, away from illustrated modules.
      for(x=[wall+0.3,pod_w-wall-2.7])
        translate([x,8,pod_floor-eps]) cube([2.4,pod_d-16,pod_mount_shelf+eps]);
    }
    // Side vents provide passive exchange even on a flat desk. Don't blow Pi exhaust here.
    for(y=[10:5:pod_d-10]) {
      translate([-eps,y,6]) cube([wall+2*eps,2.8,11]);
      translate([pod_w-wall-eps,y,6]) cube([wall+2*eps,2.8,11]);
    }
    // Room-facing (north) slots; south-facing wall deliberately closes most direct path to Pi.
    for(x=[10:5:pod_w-10])
      translate([x,pod_d-wall-eps,6]) cube([2.8,wall+2*eps,11]);
    // Broad upper wiring notch, not a sensor inlet/exhaust duct.
    translate([pod_w/2-9,-eps,pod_h-9])cube([18,wall+1,pod_h]);
    pilot_holes(pod_w,pod_d,pod_h);
    for(x=bridge_x)through_at(x-pod_x,-lug_center,case_edge_hole_d,-eps,floor_t+2*eps);
  }
}
module room_air_lid() {
  difference() {
    plate(pod_w,pod_d,pod_lid_t,2);
    lid_holes(pod_w,pod_d,pod_lid_t);
    // Generous grille over both modules; no single covered sensing pocket.
    for(x=[8:12:pod_w-18],y=[8:5:pod_d-9])
        translate([x,y,-eps])slot_x(8.5,1.55,pod_lid_t+2*eps);
  }
}
module airgap_bridge() {
  difference() {
    translate([-bridge_w/2,bridge_end_clear,0])plate(bridge_w,air_gap-2*bridge_end_clear,bridge_t,1.5);
    for(y=[lug_center,air_gap-lug_center])through_at(0,y,case_edge_hole_d,-eps,bridge_t+2*eps);
  }
}
module led_caddy() {
  difference() {
    union() {
      tray(led_w,led_d,led_h,wall,led_floor);
      posts(led_w,led_d,led_h,led_floor);
      // Mounting side rails are provisional support for future drop-in module carrier.
      for(x=[wall+0.3,led_w-wall-2.7])
        translate([x,9,led_floor-eps])cube([2.4,led_d-18,2.4]);
    }
    // Open-top plug/cable route; cable can leave towards Pi, with later strain relief.
    translate([6,-eps,led_floor+.2])cube([led_w-12,wall+1,led_h]);
    pilot_holes(led_w,led_d,led_h);
  }
}
module led_faceplate() {
  difference() {
    plate(led_w,led_d,led_face_t,2);
    lid_holes(led_w,led_d,led_face_t);
    // One long lens window instead of guessed three hole centres: replaceable front.
    translate([(led_w-led_window_w)/2,led_window_y0,-eps])
      plate(led_window_w,led_window_len,led_face_t+2*eps,2);
  }
}
// Board outline, holes from official Pi 4 drawing; ports/accessories coarse illustration only.
module pi_reference() {
  union() {
    color([.16,.41,.26]) difference() {
      plate(pi_w,pi_d,pi_t,pi_corner_radius);
      for(p=pi_mounts)through_at(p[0],p[1],pi_mount_d,-eps,pi_t+2*eps);
    }
    // nominal top connector positions from drawing shape; NOT calibrated keepouts
    color([.47,.5,.5]) for(y=[2,20]) translate([70,y,pi_t-eps]) cube([18,14,16]);
    color([.57,.58,.57])translate([66,37,pi_t-eps])cube([22,16,13.5]);
    color([.62,.64,.65]) translate([7,-2,pi_t-eps]) cube([8,8,3.2]);
    color([.62,.64,.65]) for(x=[21,35])translate([x,-1.5,pi_t-eps])cube([8,7.5,3]);
    color([.12,.13,.14])translate([50,-1.5,pi_t-eps])cube([12,12,6]);
    // MicroSD slot below PCB envelope; deliberately conservative rough proxy.
    color([.57,.59,.56])translate([-2,22,-2])cube([14,12,2+eps]);
    color([.13,.14,.16])translate([7,48,pi_t-eps])cube([51,5,8.5]);
    color([.72,.72,.69])translate([23,23,pi_t-eps])cube([18,17,2.4]);
  }
}
module reference_imports(){
  color([.94,.94,.87]) translate(pose_am) import("component-references/am2302-reference.stl");
  color([.40,.17,.48]) translate(pose_bme) import("component-references/bme-bmp280-reference.stl");
  color([.25,.25,.25]) translate(pose_led) import("component-references/traffic-light-reference.stl");
}
module plug_keepouts() {
  color([.20,.75,.93,.35]) {
    translate(plug_am_world) cube(am_plug_size);
    translate(plug_bme_world) cube(bme_plug_size);
    translate(plug_led_world) cube(led_plug_size);
  }
}
module assembly(explode=0,refs=true,lids=true) {
  color([.15,.22,.29]) translate(pose_bay) electronics_tray();
  if(lids) color([.29,.37,.45]) translate(pose_bay_lid+[0,0,explode]) electronics_lid();
  color([.16,.45,.48]) translate(pose_pod) room_air_tray();
  if(lids) color([.35,.67,.67]) translate(pose_pod_lid+[0,0,explode]) room_air_lid();
  for(bridge=[pose_bridge_l,pose_bridge_r]) color([.32,.56,.58]) translate(bridge) airgap_bridge();
  color([.22,.25,.30]) translate(pose_led_caddy) led_caddy();
  if(lids) color([.38,.40,.45]) translate(pose_led_face+[0,0,explode]) led_faceplate();
  if(refs){
    translate(pose_pi) pi_reference();
    reference_imports();
    if(show_plug_keepouts)plug_keepouts();
  }
}
// Machine-readable named source contract. The strict generator checks exact
// names, units, finite numeric values and source/mesh hashes; no parsed pixels.
module emit_manifest() {
  echo(["schema_version",manifest_schema]);
  echo(["candidate",candidate_id]);
  echo(["units",coordinate_units]);
  echo(["dimensions",[
    ["electronics_bay", [bay_w,bay_d,bay_h]], ["electronics_lid_t",lid_t],
    ["room_air_pod", [pod_w,pod_d,pod_h]], ["room_air_lid_t",pod_lid_t],
    ["indicator_cassette",[led_w,led_d,led_h]], ["indicator_face_t",led_face_t],
    ["air_gap",air_gap], ["bridge",[bridge_w,air_gap-2*bridge_end_clear,bridge_t]],
    ["led_service_gap",led_service_gap], ["wall",wall],
    ["pi_pcb",[pi_w,pi_d,pi_t]], ["pi_mounts",pi_mounts],
    ["pi_mount_d",pi_mount_d], ["pi_standoff",pi_standoff],
    ["cooler_wire_envelope",cooler_wire_envelope]
  ]]);
  echo(["seating",[
    ["fit_seating_gap",fit_seating_gap], ["bridge_preview_lift",bridge_preview_lift],
    ["exploded_lid_lift",exploded_lid_lift]
  ]]);
  echo(["poses",[
    ["electronics-tray",pose_bay],["electronics-lid",pose_bay_lid],
    ["pi-reference",pose_pi],["room-air-tray",pose_pod],
    ["room-air-lid",pose_pod_lid],["am2302-reference",pose_am],
    ["bme-bmp280-reference",pose_bme],["led-caddy",pose_led_caddy],
    ["led-faceplate",pose_led_face],["traffic-light-reference",pose_led],
    ["bridge-left",pose_bridge_l],["bridge-right",pose_bridge_r]
  ]]);
  echo(["test_poses",[
    ["electronics-tray",pose_bay],["electronics-lid",test_pose_bay_lid],
    ["pi-reference",test_pose_pi],["room-air-tray",pose_pod],
    ["room-air-lid",test_pose_pod_lid],["am2302-reference",pose_am],
    ["bme-bmp280-reference",pose_bme],["led-caddy",pose_led_caddy],
    ["led-faceplate",test_pose_led_face],["traffic-light-reference",pose_led],
    ["bridge-left",test_pose_bridge_l],["bridge-right",test_pose_bridge_r]
  ]]);
  echo(["plug_boxes",[
    ["am2302-reference",am_plug_origin,am_plug_size,plug_am_world],
    ["bme-bmp280-reference",bme_plug_origin,bme_plug_size,plug_bme_world],
    ["traffic-light-reference",led_plug_origin,led_plug_size,plug_led_world]
  ]]);
  echo(["preview_markers",[
    ["1",pose_bay+[bay_w-9.8,10,bay_h]],
    ["2",pose_pod+[pod_w-.9,pod_d-6.8,pod_h]],
    ["3",pose_led_caddy+[4,5,led_h]],
    ["4",pose_bay+[bay_w/2,bay_d+air_gap/2,2]]
  ]]);
}

assert(pi_xy_clear>=3 && cooler_wire_envelope>=18);
assert(air_gap>=18 && bridge_w<=lug_w);
assert(pod_d-wall-am_pose[1]>=25.3);
assert(am_pose[1]+am_plug_origin[1]>wall && bme_pose[1]+bme_plug_origin[1]>wall);
if(part=="electronics-tray")electronics_tray();
else if(part=="electronics-lid")electronics_lid();
else if(part=="room-air-tray")room_air_tray();
else if(part=="room-air-lid")room_air_lid();
else if(part=="airgap-bridge")airgap_bridge();
else if(part=="led-caddy")led_caddy();
else if(part=="led-faceplate")led_faceplate();
else if(part=="pi-reference")pi_reference();
else if(part=="assembled")assembly(0);
else if(part=="exploded")assembly(exploded_lid_lift);
else if(part=="open")assembly(0,true,false);
else if(part=="manifest")emit_manifest();
else assert(false,"unknown part");
