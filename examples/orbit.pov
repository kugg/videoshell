#version 3.7;
global_settings { assumed_gamma 1.0 }
camera { location <0,2.4,-5> look_at 0 right x*image_width/image_height angle 44 }
background { color rgb <0.005,0.009,0.035> }
light_source { <-3,6,-3> rgb 1.3 }
light_source { <4,-1,-1> rgb <0.25,0.44,0.8> }
#for (I,0,11)
  #local T = 2*pi*(clock + I/12);
  sphere { <1.1*cos(T),0.38*sin(T*3+clock*2*pi),1.1*sin(T)>,0.08+I*0.012
    pigment { color rgb <1-I/13,0.28+I/18,0.2+I/16> } finish { specular 0.8 } }
#end
