"""Generate a colour-coded preview of actual binary STL geometry (not photographs)."""
import math
import struct
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

BASE=Path(__file__).parent
FILES=["am2302","bme-bmp280","traffic-light"]
FONT="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

def font(size,bold=False): return ImageFont.truetype(BOLD if bold else FONT,size)
def faces(path):
    data=path.read_bytes()
    return np.array([r[3:12] for r in struct.iter_unpack("<12fH",data[84:])],dtype=float).reshape(-1,3,3)

def material(name, xyz, coupon):
    x,y,z=xyz
    if coupon: return (82,151,154)
    if name=="am2302": return (195,199,196) if y<-.03 else (247,245,233)
    if name=="bme-bmp280":
        if y<-.05:return (183,178,160)
        if z>1.65:
            if y>8.5 and x>0.6:return (190,195,192)
            if y>5 and y<8.5:return (175,132,88)
            if y>8.5 and x<0:return (170,137,69)
            return (28,29,33)
        if z<-.05:return (63,65,66)
        return (111,74,128)
    if name=="traffic-light":
        if y<-.1:return (182,186,183)
        if z>1.65 and abs(x)<4.5:
            for center,clr in ((27,(18,155,83)),(39,(228,188,31)),(51,(205,45,57))):
                if abs(y-center)<4.48 and z>1.9:return clr
            return (153,155,146)
        if z<-.05:return (166,169,170)
        return (40,43,47)
    return (225,225,225)

def render(name,coupon,size=(430,350)):
    f=BASE/"exports"/f"{name}-{'fit-coupon' if coupon else 'reference'}.stl"
    tri=faces(f); w,h=size
    v=np.array([.56,-.58,2.0]);v/=np.linalg.norm(v)
    right=np.cross([0,1,0],v);right/=np.linalg.norm(right)
    up=np.cross(v,right)
    coords=tri @ np.column_stack((right,up,v))
    ext=coords.reshape(-1,3)
    lower=ext.min(axis=0);upper=ext.max(axis=0);centre=(upper+lower)/2
    scale=min((w-54)/(upper[0]-lower[0]),(h-50)/(upper[1]-lower[1]))
    coords[:,:,0]=(coords[:,:,0]-centre[0])*scale+w/2
    coords[:,:,1]=(centre[1]-coords[:,:,1])*scale+h/2
    canvas=np.full((h,w,3),(237,241,245),dtype=np.uint8)
    depth=np.full((h,w),-10000.)
    light=np.array([-.65,-.4,1.3]);light/=np.linalg.norm(light)
    for xyz,p in zip(tri,coords):
        normal=np.cross(xyz[1]-xyz[0],xyz[2]-xyz[0])
        normal/=np.linalg.norm(normal)
        if np.dot(normal,v)<=0: continue
        x1,y1=np.floor(p[:,:2].min(axis=0)).astype(int)
        x2,y2=np.ceil(p[:,:2].max(axis=0)).astype(int)
        x1=max(0,x1);y1=max(0,y1);x2=min(w-1,x2);y2=min(h-1,y2)
        if x1>x2 or y1>y2:continue
        X,Y=np.meshgrid(np.arange(x1,x2+1)+.5,np.arange(y1,y2+1)+.5)
        a,b,c=p; denom=(b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
        if abs(denom)<1e-8:continue
        wa=((b[1]-c[1])*(X-c[0])+(c[0]-b[0])*(Y-c[1]))/denom
        wb=((c[1]-a[1])*(X-c[0])+(a[0]-c[0])*(Y-c[1]))/denom
        wc=1-wa-wb; Z=wa*a[2]+wb*b[2]+wc*c[2]
        dz=depth[y1:y2+1,x1:x2+1]
        ok=(wa>=-1e-8)&(wb>=-1e-8)&(wc>=-1e-8)&(Z>dz)
        dz[ok]=Z[ok]
        color=np.array(material(name,xyz.mean(axis=0),coupon))*min(1.05,.48+.58*max(0,np.dot(normal,light)))
        canvas[y1:y2+1,x1:x2+1][ok]=np.clip(color,0,255).astype(np.uint8)
    return Image.fromarray(canvas)

def main():
    W,H=1512,1100
    im=Image.new("RGB",(W,H),(16,28,40));d=ImageDraw.Draw(im)
    d.text((48,35),"CLASSPI / 04",font=font(20,True),fill=(83,204,205))
    d.text((48,66),"Mechanical reference models",font=font(42,True),fill=(236,242,244))
    d.text((49,122),"TAK-MECH-001  •  v0.1.1  •  PROVISIONAL  /  NOT PHYSICAL FIT EVIDENCE",font=font(18),fill=(178,197,208))
    title=["ASAIR AM2302","GYBMEP BME/BMP280","GERUI Traffic Light"]
    dims=["15.4 × 32.8 × 7.8 mm","11.5 × 20.5 × 5.15 mm","21.0 × 63.5 × 11.79 mm"]
    coupons=["Tab & body gauge","PCB / open locator gauge","Two-hole base gauge"]
    coupon_dims=["23.4 × 28.3 × 3.6 mm","19.5 × 13.5 × 6.6 mm","29.0 × 11.5 × 6.1 mm"]
    for i,name in enumerate(FILES):
        x=48+i*480
        for row in (0,1):
            y=171+row*431
            d.rounded_rectangle((x,y,x+456,y+416),radius=13,fill=(237,241,245))
            im.paste(render(name,bool(row),size=(432,307)),(x+12,y+13))
            d.text((x+18,y+325),coupons[i] if row else title[i],font=font(22,True),fill=(28,44,58))
            d.text((x+18,y+358),coupon_dims[i] if row else dims[i],font=font(18),fill=(57,75,90))
            d.text((x+18,y+384),"TRIAL FIT • UNPOWERED" if row else "CAD PROXY • BARE PINS INCLUDED",font=font(13,True),fill=(82,107,117))
    d.text((48,1048),"Six topology + three proxy clash gates passed • individually scaled • colours illustrative",font=font(19),fill=(185,205,216))
    im.save(BASE/"preview.png")
if __name__=="__main__":main()
