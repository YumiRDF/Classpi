"""Generate annotated actual-mesh render; colour assignments illustrative."""
from pathlib import Path
import struct
import numpy as np
from PIL import Image,ImageDraw,ImageFont,PngImagePlugin
import sys
from pose_manifest import verify_manifest,manifest_digest,mesh_path,ManifestError

ROOT=Path(__file__).parent
FONT="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
def font(size,bold=False): return ImageFont.truetype(BOLD if bold else FONT,size)
def faces(p):
 data=p.read_bytes()
 return np.array([t[3:12] for t in struct.iter_unpack("<12fH",data[84:])],dtype=float).reshape(-1,3,3)

def material(name, xyz):
 if name in ('bridge-left','bridge-right'):name='airgap-bridge'
 x,y,z=xyz
 fixed={
  "electronics-tray":(47,64,78),"electronics-lid":(88,113,128),
  "room-air-tray":(67,143,145),"room-air-lid":(115,186,184),
  "airgap-bridge":(87,153,158),"led-caddy":(58,67,81),"led-faceplate":(94,103,116),
 }
 if name in fixed:return fixed[name]
 if name=="pi-reference":
  if z<0:return (168,175,179)
  if z<=1.65:return (41,112,67)
  if x>66 or y<6:return (184,187,190)
  if y>48:return (25,29,30)
  return (184,187,179)
 if name=="am2302-reference": return (198,198,181) if y<0 else (244,242,232)
 if name=="bme-bmp280-reference":
  if y<0:return (180,180,158)
  if z>1.65:return (179,184,179) if x>0 and y>9 else (46,45,49)
  return (124,70,139)
 if name=="traffic-light-reference":
  if y<0:return (194,195,186)
  if z>1.9 and abs(x)<4.5:
   for c,rgb in ((27,(18,155,83)),(39,(228,188,30)),(51,(208,43,52))):
    if abs(y-c)<4.5:return rgb
  return (36,40,44)
 return (210,210,210)

def render(manifest,size=(1040,700), closed=False, view=(.42,-.50,2.1)):
 w,h=size
 poses=manifest["poses"]
 names=["electronics-tray","pi-reference","room-air-tray","bridge-left","bridge-right",
        "led-caddy","am2302-reference","bme-bmp280-reference","traffic-light-reference"]
 if closed:names += ["electronics-lid","room-air-lid","led-faceplate"]
 items=[(name,poses[name]) for name in names]
 v=np.array(view,dtype=float);v/=np.linalg.norm(v)
 u=np.cross([0,1,0],v);u/=np.linalg.norm(u)
 k=np.cross(v,u);rotation=np.column_stack((u,k,v))
 meshes=[]
 for name,t in items:
  local=faces(mesh_path(name)); meshes.append((name,local,local+np.array(t)))
 bounds=np.concatenate([q.reshape(-1,3)@rotation for name,local,q in meshes])
 lower=bounds.min(axis=0);upper=bounds.max(axis=0);centre=(upper+lower)/2
 scale=min((w-60)/(upper[0]-lower[0]),(h-50)/(upper[1]-lower[1]))
 def project(q):
  c=np.array(q)@rotation
  c[...,0]=(c[...,0]-centre[0])*scale+w/2
  c[...,1]=(centre[1]-c[...,1])*scale+h/2
  return c
 canvas=np.full((h,w,3),(237,241,245),dtype=np.uint8)
 depth=np.full((h,w),-10000.)
 light=np.array([-.65,-.5,1.4]);light/=np.linalg.norm(light)
 for name,local,tri in meshes:
  coords=project(tri)
  for raw,xyz,p in zip(local,tri,coords):
   n=np.cross(xyz[1]-xyz[0],xyz[2]-xyz[0]); n/=np.linalg.norm(n)
   if np.dot(n,v)<=0:continue
   x0,y0=np.floor(p[:,:2].min(axis=0)).astype(int);x1,y1=np.ceil(p[:,:2].max(axis=0)).astype(int)
   x0=max(0,x0);x1=min(w-1,x1);y0=max(0,y0);y1=min(h-1,y1)
   if x0>x1 or y0>y1:continue
   X,Y=np.meshgrid(np.arange(x0,x1+1)+.5,np.arange(y0,y1+1)+.5)
   a,b,c=p;den=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
   if abs(den)<1e-8:continue
   wa=((b[1]-c[1])*(X-c[0])+(c[0]-b[0])*(Y-c[1]))/den
   wb=((c[1]-a[1])*(X-c[0])+(a[0]-c[0])*(Y-c[1]))/den
   wc=1-wa-wb; Z=wa*a[2]+wb*b[2]+wc*c[2]
   dz=depth[y0:y1+1,x0:x1+1]
   ok=(wa>=-1e-8)&(wb>=-1e-8)&(wc>=-1e-8)&(Z>dz); dz[ok]=Z[ok]
   col=np.array(material(name,raw.mean(axis=0)))*min(1.05,.46+.63*max(0,np.dot(n,light)))
   canvas[y0:y1+1,x0:x1+1][ok]=np.clip(col,0,255).astype(np.uint8)
 return Image.fromarray(canvas),project

def main():
 try:manifest=verify_manifest()
 except ManifestError as exc:sys.exit(f'POSE MANIFEST FAILED: {exc}')
 digest=manifest_digest(manifest)
 dims=manifest['dimensions']
 W,H=1800,1090
 im=Image.new("RGB",(W,H),(15,27,40));d=ImageDraw.Draw(im)
 d.text((48,33),f"CLASSPI / 04   •   {manifest['candidate']}",font=font(20,True),fill=(83,204,205))
 d.text((48,67),"Modular enclosure concept",font=font(48,True),fill=(237,243,245))
 d.text((49,136),"CAD review draft   /   room-air isolation + nominal plug clearance   /   not a physical fit or print release",font=font(23),fill=(174,195,208))
 # Open assembly, actual mesh geometry
 left=(48,190); box=(1110,790)
 d.rounded_rectangle((left[0],left[1],left[0]+box[0],left[1]+box[1]),radius=16,fill=(237,241,245))
 figure,proj=render(manifest,(1084,707),False)
 im.paste(figure,(left[0]+13,left[1]+15))
 d.text((left[0]+23,left[1]+730),"OPEN SERVICE VIEW",font=font(25,True),fill=(28,47,63))
 d.text((left[0]+23,left[1]+761),"Sensor and indicator placements are illustrative; final keepout-checked mounts not modeled.",font=font(16),fill=(53,79,91))
 for n,xyz in manifest['preview_markers'].items():
  p=proj(np.array(xyz));x=left[0]+13+p[0];y=left[1]+15+p[1]
  d.ellipse((x-19,y-19,x+19,y+19),fill=(15,35,48),outline=(241,245,246),width=2)
  d.text((x,y),str(n),anchor="mm",font=font(20,True),fill=(255,255,255))
 right=(1184,190);rw=568;rh=422
 d.rounded_rectangle((right[0],right[1],right[0]+rw,right[1]+rh),radius=16,fill=(237,241,245))
 closed,_=render(manifest,(542,343),True,view=(.60,-.81,2))
 im.paste(closed,(right[0]+13,right[1]+13))
 d.text((right[0]+23,right[1]+365),"LIDS SEATED",font=font(22,True),fill=(28,47,63))
 d.text((right[0]+23,right[1]+394),"Vented lids • interchangeable lens panel",font=font(16),fill=(53,79,91))
 bay=dims["electronics_bay"];pod=dims["room_air_pod"];led=dims["indicator_cassette"]
 labels=[("1","Electronics bay",f"{bay[0]:g} × {bay[1]:g} • removable roof • broad port access"),
         ("2","Ambient-air pod",f"{pod[0]:g} × {pod[1]:g} • side/top vents • independent of Pi"),
         ("3","Indicator cassette",f"{led[0]:g} × {led[1]:g} • replaceable face • detachable module"),
         ("4","Thermal gap",f"{dims['air_gap']:g} mm wall spacing • twin removable low bridges")]
 y=637
 for n,title,desc in labels:
  d.ellipse((1190,y,1222,y+32),fill=(72,187,187));d.text((1206,y+16),n,anchor="mm",font=font(19,True),fill=(14,38,47))
  d.text((1236,y-2),title,font=font(23,True),fill=(233,243,243))
  d.text((1236,y+29),desc,font=font(16),fill=(175,197,208))
  y+=81
 pi=dims["pi_pcb"]
 d.text((48,1018),f"Pi4 mounting datum {pi[0]:g} × {pi[1]:g} mm; other envelopes adjustable. Airflow, physical fit and electrical safety unverified.",font=font(19),fill=(181,202,214))
 d.text((48,1048),f"Source-derived pose manifest {digest[:14]}…",font=font(16),fill=(129,168,181))
 if manifest_digest(verify_manifest())!=digest:sys.exit("POSE MANIFEST changed during preview")
 info=PngImagePlugin.PngInfo();info.add_text("PoseManifestSHA256",digest);info.add_text("Candidate",manifest["candidate"])
 im.save(ROOT/"preview.png",pnginfo=info)
if __name__=="__main__":main()
