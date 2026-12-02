"""Deterministic raw optical exercise captures. No measured physical lab data."""

from datetime import datetime, timedelta, timezone
from io import BytesIO

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, map_coordinates

from .frame import from_upload
from .timing import CLOCK_CELLS, CLOCK_HIGH, CLOCK_LOW, SYNC, TAGS, clock_word

TRAINING_SOURCE="pulseflow-demonstration-v1"
TRAINING_LABEL="Flow channels · Synthetic teaching bench"
SHAPE=(152,216)
YY,XX=np.indices(SHAPE)
FLOW=(XX>=13)&(XX<=201)&(YY>=17)&(YY<=133)
CORNERS=((12,16),(202,16),(12,134),(202,134))


def texture():
    generator=np.random.default_rng(6854)
    haze=np.zeros(SHAPE,dtype=float)
    x=generator.integers(4,212,2200)
    y=generator.integers(6,146,2200)
    spots=generator.integers(18,145,len(y))
    np.add.at(haze,(y,x),spots)
    return np.rint(np.clip(21+4.15*gaussian_filter(haze,.74),0,255)).astype(np.uint8)


def selected_field(name):
    if name=="vortex":
        return -.047*(YY-77), .047*(XX-108)
    boundary=np.where(YY<77,4.,-3.)
    if name=="different":
        return np.where(YY<77,2.,-3.),np.zeros(SHAPE)
    if name=="shorter":
        return boundary*.75,np.zeros(SHAPE)
    return boundary,np.zeros(SHAPE)


def square(painter, centre, side, fill):
    x,y=centre
    painter.rectangle((x-side,y-side,x+side,y+side),fill=fill)


def clock_layout(painter, pair, ticks, second):
    left,right=10,205
    for x in (left,right):
        square(painter,(x,7),3,SYNC)
    for i,bit in enumerate(clock_word(pair,ticks,second),start=1):
        x=round(left+i*(right-left)/(CLOCK_CELLS+1))
        square(painter,(x,7),2,CLOCK_HIGH if bit else CLOCK_LOW)


def png(image):
    out=BytesIO()
    image.save(out,format="PNG")
    return out.getvalue()


def training_frame(label,pair,ticks,kind,second):
    primary=texture() if kind!="periodic" else (60+np.array([30,0,-30,0])[XX%4]+np.array([25,0,-25,0])[YY%4]).astype('uint8')
    dx,dy=selected_field(kind)
    if kind=="periodic":
        dx,dy=np.ones(SHAPE)*2,np.zeros(SHAPE)
    current=map_coordinates(primary,[YY-dy,XX-dx],order=1,mode='nearest') if second else primary
    framed=np.where(FLOW,current,15).astype(np.uint8)
    mask=np.ones(SHAPE,dtype=np.uint8)*255
    if kind=="hidden" and second:
        mask[(XX>=122)&(XX<=149)&(YY>=25)&(YY<=57)]=0
        framed[mask==0]=31
    rgb=np.repeat(framed[:,:,None],3,axis=2)
    photo=Image.fromarray(rgb)
    painter=ImageDraw.Draw(photo)
    for point,colour in zip(CORNERS,TAGS,strict=True):
        square(painter,point,3,colour)
    clock_layout(painter,pair,ticks,second)
    painter.text((15,140),f"SYNTHETIC FLOW WITNESS   {pair} / {'B' if second else 'A'}",fill=(217,235,232),font=ImageFont.load_default(size=9))
    name=label+(" · B" if second else " · A")
    stamp=datetime(2026,11,12,8,0,tzinfo=timezone.utc)+timedelta(minutes=pair,seconds=ticks*.00025 if second else 0)
    metadata={"name":name,"captured_at":stamp.isoformat(),"mm_per_pixel":.125,"orientation":"upright",
              "light_mode":"transmitted","instrument":"Synthetic teaching pulse camera","specimen_kind":"flow-channel",
              "specimen_part":"second" if second else "first","notes":"Program-generated teaching image of an optical tracer population."}
    stem=f"FLOW-{pair:02d}-{'B' if second else 'A'}"
    return from_upload(png(photo),metadata,png(Image.fromarray(mask)),source_name=stem+".png",support_name=stem+"-support.png",synthetic=True)


def survey_frames():
    sessions=(("Opposed channel shear",1,100,"main"),("Earlier close pulse",2,75,"shorter"),
              ("Clocked vortex",3,100,"vortex"),("Independent covered return",4,100,"hidden"),
              ("Independent changed return",5,100,"different"),("Periodic tracer pattern",6,100,"periodic"))
    chosen=[]
    for label,group,ticks,scenario in sessions:
        chosen.extend(training_frame(label,group,ticks,scenario,second) for second in (False,True))
    return chosen
