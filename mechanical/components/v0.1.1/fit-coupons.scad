// ClassPi | TEMPORARY unpowered fit gauges, not actual mount/release.
include <dimensions.scad>
part="all";
$fn=48;
eps=.05;
f=coupon_floor;
module through_hole(x,y,d,h) {
  translate([x,y,-eps]) cylinder(d=d+fit_hole,h=h+2*eps);
}
module edge_guides(w,y0,length,base=f,guide_h=1.2) {
  for(s=[-1,1])
    translate([s<0?-w/2-fit_xy-2:w/2+fit_xy,y0,base-eps])
      cube([2,length,guide_h+eps]);
}
// AM2302: short guides at solid lower body edges; header overhangs.
module am2302_coupon() {
  difference() {
    union() {
      translate([-am_w/2-4,0,0]) cube([am_w+8,am_l+3,f]);
      edge_guides(am_w,1,2.8);
    }
    through_hole(0,am_hole_y,am_hole_d,f);
  }
}
// Purple breakout: dry fit only. Elevated rim leaves underside parts clear.
module bme_bmp280_coupon() {
  w=bp_w+8;
  difference() {
    union() {
      translate([-w/2,2,0]) cube([w,bp_l-1,f]);
      for(s=[-1,1])
        translate([s<0?-bp_w/2-fit_xy-2.2:bp_w/2+fit_xy,3,f-eps])
          cube([2.2,bp_l-2,bp_bottom_clear+1.2+eps]);
      // Very narrow edge support, do not bear on solder.
      for(s=[-1,1])
        translate([s<0?-bp_w/2-fit_xy-1.6:bp_w/2-.6,4,f-eps])
          cube([2.6,bp_l-4,bp_bottom_clear+eps]);
      // No raised screw boss here: the v0.1.0 boss intersected the rear
      // package proxy. Keep the centre open for unknown rear components.
      // Hole in the *lower plate* is a non-loading visual locator only.
    }
    through_hole(bp_hole[0],bp_hole[1],bp_hole_d,f);
    // open front at the pin/plug end.
  }
}
// Traffic-light T-base coupon: protects connector opening, tests fixed hole spacing.
module traffic_light_coupon() {
  w=led_base_w+8;
  difference() {
    union() {
      translate([-w/2,0,0]) cube([w,led_base_l+3,f]);
      edge_guides(led_base_w,1.3,led_base_l-1,f+led_bottom_clear,1.2);
      for(x=[-led_hole_spacing/2,led_hole_spacing/2]) 
        translate([x,led_hole_y,f-eps])
          cylinder(d=5.3,h=led_bottom_clear+eps);
      // narrow pads meet guides and coupon base
      for(s=[-1,1])
        translate([s<0?-led_base_w/2-fit_xy-2:led_base_w/2+fit_xy,1.3,f-eps])
          cube([2,led_base_l-1,led_bottom_clear+eps]);
    }
    for(x=[-led_hole_spacing/2,led_hole_spacing/2])
      through_hole(x,led_hole_y,led_hole_d,f+led_bottom_clear);
    translate([-6.6,-eps,-eps]) cube([13.2,2.0,f+2*eps]);
  }
}
if(part=="am2302") am2302_coupon();
else if(part=="bme-bmp280") bme_bmp280_coupon();
else if(part=="traffic-light") traffic_light_coupon();
else if(part=="all") {
  translate([-28,0,0]) am2302_coupon();
  bme_bmp280_coupon();
  translate([30,0,0]) traffic_light_coupon();
}
else assert(false,"unknown part");
