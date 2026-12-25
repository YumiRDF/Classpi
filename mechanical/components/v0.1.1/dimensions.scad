// ClassPi-04 | TAK-MECH-001 | component dimension ledger 0.1.1
// millimetres. See DIMENSIONS.md for each datum and provenance.
// AM2302 manufacturer drawing, nominal:
am_w=15.4;
am_l=25.3;
am_h=7.8;
am_main_l=20.1;
am_tab_h=1.4;
am_pin_pitch=2.54;
am_pin_l=7.5;
// AM2302 photo placeholders (must measure actual tab/hole):
am_hole_d=3.0;
am_hole_y=23.0;
am_pin_w=0.55;
// GYBMEP BME/BMP280 board | provisional photo-derived estimates:
bp_w=11.5;
bp_l=14.5;
bp_t=1.6;
bp_hole_d=3.0;
bp_hole=[-bp_w/2+3.1,bp_l-3.1];
bp_header_pitch=2.54;
bp_pin_l=6;
bp_hdr_z=2.6;
// GERUI signal light | overall catalog, other values photo placeholders:
led_board_l=56;
led_base_w=21;
led_total_h=11;
led_t=1.6;
led_base_l=8.5;
led_neck_w=5;
led_head_w=13;
led_head_start=20.5;
led_hole_d=3.2;
led_hole_spacing=15.6;
led_hole_y=5.0;
led_lens_d=8.0;
led_flange_d=8.8;
led_pitch=12;
led_y0=27;
led_header_pitch=2.54;
led_pin_l=7.5;
// Coupon trial allowances only, calibrate to printer and plugs:
fit_xy=0.40; // clearance per side
fit_hole=0.30; // extra diameter, not tap drill or fastener spec
coupon_floor=2.4;
bp_bottom_clear=3;
led_bottom_clear=2.5;
