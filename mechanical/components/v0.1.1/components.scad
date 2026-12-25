// ClassPi | 3 component reference proxies, not functional hardware.
// Origin x=board centreline, y=0 pin edge, z=back of PCB/body.
// Top face z+, leads project toward y negative. Export: -D 'part="..."'
include <dimensions.scad>
part="all";
show_plug_keepout=false; // visual only; OFF for reference STL export
$fn=48;
eps=0.05;

module rounded_block(w,l,h,r=0.8,y0=0,z0=0) {
  translate([0,y0,z0]) hull()
    for(x=[-w/2+r,w/2-r], y=[r,l-r])
      translate([x,y,0]) cylinder(h=h,r=r);
}

module four_leads(pitch,len,width,z,insert=1) {
  color([.74,.72,.69]) for(i=[0:3]) 
    translate([(i-1.5)*pitch-width/2,-len,z-width/2])
      cube([width,len+insert,width]);
}

// Detailed shell proxy: true nominal outline, vent pattern and tab hole still approximated.
module am2302() {
  union() {
    color([.93,.93,.89]) difference() {
      union() {
        rounded_block(am_w,am_main_l,am_h,1.1);
        // Sloped tab shoulder. Back surface shares main-body datum.
        linear_extrude(am_tab_h)
          polygon([[-am_w/2,am_main_l-.8],[am_w/2,am_main_l-.8],
                   [am_w/2-2.6,am_l],[-am_w/2+2.6,am_l]]);
      }
      translate([0,am_hole_y,-eps]) cylinder(h=am_tab_h+2*eps,d=am_hole_d);
      // Shallow representative grille recesses. No claim to actual internal geometry.
      for(x=[-3.9,-1.3,1.3,3.9], y=[5.7,8.2,10.7,13.2,15.7,18.1])
        translate([x-0.78,y-0.75,am_h-1.45]) cube([1.56,1.5,1.5+eps]);
      for(s=[-1,1],y=[5.3,8.0,10.7,13.4,16.1])
        translate([s==1?am_w/2-1.5:-am_w/2-eps,y-0.65,am_h-4.9])
          cube([1.5+eps,1.3,3.4]);
    }
    four_leads(am_pin_pitch,am_pin_l,am_pin_w,2.4,1.2);
  }
  if(show_plug_keepout)
    color([.2,.7,1,.28]) translate([-6.2,-19,0.2]) cube([12.4,16,5.4]);
}

module pcb_hole(x,y,d,t) {
  translate([x,y,-eps]) cylinder(h=t+0.5,d=d);
}

module chip(w,l,h,x,y,z,c=[.12,.12,.13]) {
  color(c) translate([x-w/2,y-l/2,z-eps]) cube([w,l,h+eps]);
}

module angle_header(pitch,len,pcb_t,zofs) {
  color([.09,.09,.11]) translate([-5.1,-.7,pcb_t-eps]) cube([10.2,2.3,zofs+eps]);
  four_leads(pitch,len,.64,pcb_t+zofs*.6,1.3);
}

// Breakout PCB and mechanical keepouts only; actual Bosch variant unverified.
module bme_bmp280_proxy() {
  union() {
    color([.33,.105,.36]) difference() {
      rounded_block(bp_w,bp_l,bp_t,.35);
      pcb_hole(bp_hole[0],bp_hole[1],bp_hole_d,bp_t);
    }
    color([.72,.56,.19]) difference() {
      translate([bp_hole[0],bp_hole[1],bp_t-eps]) cylinder(h=.13,d=4.2);
      translate([bp_hole[0],bp_hole[1],bp_t-2*eps]) cylinder(h=.25,d=bp_hole_d);
    }
    // pressure sensor package; exact fitted die and package not inferred.
    translate([2.4,bp_l-3.3,bp_t-eps]) color([.73,.74,.72]) difference() {
      rounded_block(2.6,2.6,1.15,.18,-1.3,0);
      translate([.6,.6,.85]) cylinder(d=.34,h=.4);
    }
    for(x=[-.4,1.6,3.6]) chip(1.05,1.9,.6,x,7.2,bp_t,[.66,.47,.23]);
    // rear occupied space represented by coarse package proxies.
    chip(3.0,2.0,.95,1.7,5.8,-.90);
    chip(2.8,2.5,.9,-1.1,10.0,-.85);
    for(x=[-4,-2,0,2]) chip(1.2,.8,.55,x,2.8,-.50,[.68,.67,.64]);
    angle_header(bp_header_pitch,bp_pin_l,bp_t,bp_hdr_z);
  }
  if(show_plug_keepout)
    color([.2,.7,1,.28]) translate([-6.2,-19,0.5]) cube([12.4,17,6.6]);
}

module led_board_solid() {
  difference() {
    union() {
      rounded_block(led_base_w,led_base_l,led_t,.85);
      rounded_block(led_neck_w,led_head_start-led_base_l+2,led_t,.8,led_base_l-1);
      rounded_block(led_head_w,led_board_l-led_head_start,led_t,.75,led_head_start);
    }
    for(x=[-led_hole_spacing/2,led_hole_spacing/2])
      pcb_hole(x,led_hole_y,led_hole_d,led_t);
  }
}

module lens(c,y) {
  // 8-mm nominal dome + guessed base flange; combined total height from listing.
  r=led_lens_d/2;
  h=led_total_h-led_t;
  color(c) translate([0,y,led_t-eps]) union() {
    cylinder(d=led_flange_d,h=.85);
    cylinder(d=led_lens_d,h=h-r+.1);
    translate([0,0,h-r]) intersection() {
      sphere(r=r);
      translate([-r-1,-r-1,-eps]) cube([2*r+2,2*r+2,r+eps]);
    }
  }
}

module traffic_light() {
  union() {
    color([.09,.1,.11]) led_board_solid();
    lens([.04,.45,.20],led_y0);
    lens([.92,.74,.03],led_y0+led_pitch);
    lens([.73,.05,.07],led_y0+2*led_pitch);
    for(i=[0:2]) {
      chip(2.8,1.25,.4,0,led_y0+i*led_pitch-5.0,led_t,[.45,.42,.36]);
      for(x=[-1.25,1.25]) chip(.65,.9,.45,x,led_y0+i*led_pitch-5.0,led_t,[.72,.73,.75]);
      for(x=[-1.25,1.25]) chip(.85,.85,.85,x,led_y0+i*led_pitch,-.8,[.72,.73,.75]);
    }
    angle_header(led_header_pitch,led_pin_l,led_t,2.6);
  }
  if(show_plug_keepout)
    color([.2,.7,1,.28]) translate([-6.3,-21,0.2]) cube([12.6,19,6.8]);
}

assert(led_y0+2*led_pitch+led_lens_d/2<led_board_l+0.1);
assert(am_hole_y+am_hole_d/2<am_l);
if(part=="am2302") am2302();
else if(part=="bme-bmp280") bme_bmp280_proxy();
else if(part=="traffic-light") traffic_light();
else if(part=="all") {
  translate([-25,0,0]) am2302();
  bme_bmp280_proxy();
  translate([24,0,0]) traffic_light();
}
else assert(false,"unknown part");
