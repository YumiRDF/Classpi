// TAK-ENC-001 v0.1.3 | ClassPi-04 | mm, editable provisional concept.
pi_w=85;             // official Model B PCB
pi_d=56;
pi_t=1.6;            // provisional nominal board thickness; verify
pi_corner_radius=3;  // official drawing
pi_mounts=[[3.5,3.5],[61.5,3.5],[3.5,52.5],[61.5,52.5]];
pi_mount_d=2.7;      // official hole diameter
wall=2.4; floor_t=3;
pi_xy_clear=4;       // board-only margin; connector bodies/accessories extend
pi_standoff=5;       // accessory clearance below PCB, provisional
pi_post_od=6.5;
pi_post_through_d=2.9; // proposed M2.5 hardware clearance; actual screw TBD
cooler_wire_envelope=30; // above PCB top, provisional
lid_t=2.8;
case_edge_hole_d=3.3; // proposed clearance, fasteners TBD
case_pilot_d=2.6;     // placeholder shallow pilot, do not tap/fasten until checked
case_pilot_depth=8;
case_boss_od=7;
bay_w=pi_w+2*(pi_xy_clear+wall);
bay_d=pi_d+2*(pi_xy_clear+wall);
pcb_x=wall+pi_xy_clear; pcb_y=pcb_x; pcb_z=floor_t+pi_standoff;
bay_h=pcb_z+pi_t+cooler_wire_envelope;
edge_post=3.9;
// Side openings are generously sized U-shaped access zones, not precise port cutouts.
south_open= [8,bay_w-10,5.6];     // USB-C, micro-HDMI ×2, A/V and recovery
east_open=[8.5,bay_d-8.5,5.6];        // two stacked USBs + LAN
west_sd_open=[20,46,3.8];         // SD side: currently broad service aperture
north_wire_open=[bay_w/2-9,bay_w/2+9,bay_h-12]; // cable only; north wall otherwise solid
air_gap=24;           // no shared air chamber; trial separation
pod_w=76; pod_d=53; pod_h=22;
pod_floor=2.6; pod_lid_t=2.6; pod_mount_shelf=3; // proposed module support datum
pod_x=(bay_w-pod_w)/2;
pod_y=bay_d+air_gap;
lug_w=12; lug_reach=7; lug_center=4;
bridge_w=10;bridge_t=3; bridge_end_clear=0.4;
bridge_x=[bay_w/2-23,bay_w/2+23]; // stage below room-air path
led_w=32;led_d=79;led_h=14;led_floor=2.6;led_face_t=2.8;
led_service_gap=26;    // leaves west SD region serviceable; detachable module
led_x=-(led_w+led_service_gap);
led_y=0;
led_board_origin_y=14;
led_board_z=5;        // preview placement only; no final PCB support
led_window_w=11.2; led_window_y0=35.0; led_window_len=37.0;
// Frozen TAK-MECH-001 v0.1.1 proxies placed illustratively; final mounts not included
am_pose=[17,23,pod_floor+pod_mount_shelf];
bme_pose=[52,23,pod_floor+pod_mount_shelf+1.0];
// All brackets, wall/vent geometry, holes require owner measurement/fit and Ritsu review.
// Approximate attached-plug envelopes carried forward from TAK-MECH-001 v0.1.1.
// They are provisional boxes, not verified cable bend or plug dimensions.
am_plug_origin=[-6.2,-19,0.2]; am_plug_size=[12.4,16,5.4];
bme_plug_origin=[-6.2,-19,0.5]; bme_plug_size=[12.4,17,6.6];
led_plug_origin=[-6.3,-21,0.2]; led_plug_size=[12.6,19,6.8];

// Source-derived assembly placement contract used by preview and QA manifest.
// Units are millimetres. Nominal assembly seating and small positive test gaps
// are distinct so CAD intersection checks don't treat coplanar contact as clash.
manifest_schema=1;
candidate_id="TAK-ENC-001 v0.1.3";
coordinate_units="mm";
fit_seating_gap=0.02;
bridge_preview_lift=0.04;
exploded_lid_lift=27;
pose_bay=[0,0,0];
pose_bay_lid=[0,0,bay_h];
pose_pi=[pcb_x,pcb_y,pcb_z];
pose_pod=[pod_x,pod_y,0];
pose_pod_lid=[pod_x,pod_y,pod_h];
pose_am=pose_pod+am_pose;
pose_bme=pose_pod+bme_pose;
pose_led_caddy=[led_x,led_y,0];
pose_led_face=[led_x,led_y,led_h];
pose_led=pose_led_caddy+[led_w/2,led_board_origin_y,led_board_z];
pose_bridge_l=[bridge_x[0],bay_d,max(floor_t,pod_floor)+bridge_preview_lift];
pose_bridge_r=[bridge_x[1],bay_d,max(floor_t,pod_floor)+bridge_preview_lift];
test_pose_pi=pose_pi+[0,0,fit_seating_gap];
test_pose_bay_lid=pose_bay_lid+[0,0,fit_seating_gap];
test_pose_pod_lid=pose_pod_lid+[0,0,fit_seating_gap];
test_pose_led_face=pose_led_face+[0,0,fit_seating_gap];
test_pose_bridge_l=[bridge_x[0],bay_d,max(floor_t,pod_floor)+fit_seating_gap];
test_pose_bridge_r=[bridge_x[1],bay_d,max(floor_t,pod_floor)+fit_seating_gap];
plug_am_world=pose_am+am_plug_origin;
plug_bme_world=pose_bme+bme_plug_origin;
plug_led_world=pose_led+led_plug_origin;
