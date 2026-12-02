"""Original-linked arrow and cross-section plates for frozen flow findings."""

from dataclasses import dataclass
from io import BytesIO
from math import hypot

from PIL import Image, ImageDraw, ImageFont

from .values import InputError


PAPER=(245,248,246)
INK=(20,50,58)
MUTED=(69,96,102)
GRID=(196,211,208)
FORWARD=(14,112,104)
REVERSE=(179,71,37)
FAINT=(122,144,145)


@dataclass(frozen=True)
class Plate:
    image: Image.Image
    painter: ImageDraw.ImageDraw
    title_font: ImageFont.ImageFont
    label_font: ImageFont.ImageFont

    @classmethod
    def make(cls,title,width,height,summary):
        image=Image.new("RGB",(width,height),PAPER)
        drawer=ImageDraw.Draw(image)
        large=ImageFont.load_default(size=23)
        small=ImageFont.load_default(size=12)
        drawer.text((20,15),title,fill=INK,font=large)
        drawer.text((20,47),summary,fill=MUTED,font=small)
        return cls(image,drawer,large,small)

    def label(self,point,text,tint=MUTED):
        self.painter.text(point,text,fill=tint,font=self.label_font)

    def png(self):
        port=BytesIO()
        self.image.save(port,format="PNG")
        return port.getvalue()


def report_summary(info):
    gauge=info.get("mm_per_native_pixel")
    elapsed=info.get("measured_interval_s")
    identity=info.get("photographed_pair")
    if all(isinstance(value,(int,float)) for value in (gauge,elapsed,identity)):
        return f"Photographed pair {identity:d}  |  {gauge:.5f} mm/native px  |  {elapsed*1000:.3f} ms between pulses"
    return "Saved flow finding. Native detector axes are x right, y down."


def paint_arrow(draw,x,y,u,v,scale,ink):
    dx,dy=u*scale,v*scale
    span=hypot(dx,dy)
    if span<1.7:
        draw.ellipse((x-2,y-2,x+2,y+2),fill=ink)
        return
    ex,ey=x+dx,y+dy
    direct_x,direct_y=dx/span,dy/span
    head=min(8,max(4,span*.24))
    base_x,base_y=ex-head*direct_x,ey-head*direct_y
    shoulder_x,shoulder_y=-head*.44*direct_y,head*.44*direct_x
    draw.line((x,y,ex,ey),fill=(25,42,42),width=5)
    draw.line((x,y,ex,ey),fill=ink,width=3)
    draw.polygon(((ex,ey),(base_x+shoulder_x,base_y+shoulder_y),(base_x-shoulder_x,base_y-shoulder_y)),fill=ink)


def cross(draw,x,y,s=4):
    draw.line((x-s,y-s,x+s,y+s),fill=(233,236,228),width=2)
    draw.line((x+s,y-s,x-s,y+s),fill=(233,236,228),width=2)


def plot_arrow_field(frame,report):
    rows=report["vectors"]
    retained=[row for row in rows if row["qualified"]]
    maximum=max((row["speed_mm_per_s"] for row in retained),default=0.)
    native_width,native_height=frame.shape[1],frame.shape[0]
    factor=min(3.,830/native_width,560/native_height)
    bwidth,bheight=max(1,round(native_width*factor)),max(1,round(native_height*factor))
    paper=Plate.make("Measured tracer vectors",bwidth+40,bheight+150,report_summary(report["statistics"]))
    raw=Image.fromarray(frame.rgb).convert("L").convert("RGB").resize((bwidth,bheight),Image.Resampling.NEAREST)
    backing=Image.blend(raw,Image.new("RGB",raw.size,(25,52,57)),.40)
    paper.image.paste(backing,(20,73))
    row_distances=sorted({row["native_x"] for row in rows})
    step=min((b-a for a,b in zip(row_distances,row_distances[1:])),default=17)
    arrow_limit=max(9,min(35,step*factor*.75))
    scale=arrow_limit/maximum if maximum>0 else 0.
    positive=(66,229,177)
    negative=(255,174,109)
    for row in rows:
        x=20+row["native_x"]*bwidth/native_width
        y=73+row["native_y"]*bheight/native_height
        if row["qualified"]:
            u,v=row["u_mm_per_s"],row["v_mm_per_s"]
            paint_arrow(paper.painter,x,y,u,v,scale,positive if u>=0 else negative)
        else:
            cross(paper.painter,x,y)
    legend=bheight+90
    paper.painter.ellipse((21,legend-2,31,legend+8),fill=FORWARD)
    paper.label((35,legend-5),"Nonnegative horizontal component")
    paper.painter.ellipse((244,legend-2,254,legend+8),fill=REVERSE)
    paper.label((258,legend-5),"Reverse component or negative u")
    paper.label((20,legend+18),f"Measured sites {len(retained)} / {len(rows)}. Crosses need original support or a unique peak.")
    if maximum>0:
        paper.label((20,legend+36),f"Longest arrow equivalent to {maximum:.3f} mm/s in this plate; arrows share one scale.")
    return paper.png()


def plot_section(report):
    rows=report.get("section_profile",report.get("section_contributions"))
    reported=report["statistics"]
    graph=Plate.make("Signed velocities across native section",760,425,report_summary(reported))
    x0,x1,y0,y1=154,716,88,346
    maximum=max((abs(row["u_mm_per_s"]) for row in rows if row["qualified"]),default=1.)
    if maximum<=0:
        maximum=1.
    maximum*=1.12
    ybase=(y0+y1)/2
    graph.painter.rectangle((x0,y0,x1,y1),fill=(255,255,250),outline=GRID)
    graph.painter.line((x0,ybase,x1,ybase),fill=INK,width=2)
    graph.label((20,y0-2),f"+{maximum:.2f} mm/s")
    graph.label((20,ybase-8),"0 mm/s")
    graph.label((20,y1-12),f"-{maximum:.2f} mm/s")
    total=sum(row["strip_width_mm"] for row in rows)
    elapsed=0.
    previous=None
    for row in rows:
        width=row["strip_width_mm"]
        left=x0+elapsed*(x1-x0)/total
        right=x0+(elapsed+width)*(x1-x0)/total
        x=(left+right)/2
        if row["qualified"]:
            speed=row["u_mm_per_s"]
            y=ybase-speed*(y1-y0)/(2*maximum)
            ink=FORWARD if speed>=0 else REVERSE
            if previous is not None:
                graph.painter.line((*previous,x,y),fill=FAINT,width=2)
            graph.painter.ellipse((x-5,y-5,x+5,y+5),fill=ink)
            previous=x,y
        else:
            graph.painter.rectangle((left,y0,right,y1),fill=(232,235,233),outline=GRID)
            graph.label((left+3,ybase+3),"Unavailable")
            previous=None
        elapsed+=width
    graph.label((x0,363),"0 mm from section start")
    graph.label((x1-90,363),f"{total:.3f} mm")
    net=reported.get("section_net_mm2_per_s")
    if net is not None:
        graph.label((20,395),f"Signed net plane flux {net:.4f} mm²/s")
    elif "section_net_mm2_per_s" in reported:
        graph.label((20,395),"Full section integral is unresolved because the measured strips have a gap.")
    else:
        graph.label((20,395),"Points are native supported station readings; the display line breaks at unavailable strips.")
    return graph.png()


def velocity_plate(frame,report):
    if report.get("section_profile") or report.get("section_contributions"):
        return plot_section(report)
    if report.get("vectors"):
        return plot_arrow_field(frame,report)
    raise InputError("Choose a saved result with measured vector stations or a measured section.")
