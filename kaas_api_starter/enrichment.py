"""Opt-in public enrichment. No automatic forwarding of tenant source text."""
import io
import json
import os
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit
from typing import Literal
import requests
from pydantic import BaseModel, Field, field_validator

Provider = Literal["iconify","pexels","wikidata","crossref","world_bank"]
PROVIDERS = {
    "iconify": {"category":"visual","docs":"https://iconify.design/docs/api/","key_required":False},
    "pexels": {"category":"visual","docs":"https://www.pexels.com/api/documentation/","key_required":True},
    "wikidata": {"category":"knowledge","docs":"https://www.wikidata.org/wiki/Wikidata:Data_access","key_required":False},
    "crossref": {"category":"research","docs":"https://www.crossref.org/documentation/retrieve-metadata/rest-api/","key_required":False},
    "world_bank": {"category":"statistics","docs":"https://datahelpdesk.worldbank.org/knowledgebase/articles/898581-api-basic-call-structures","key_required":False},
}
HOSTS = {"api.iconify.design","api.pexels.com","images.pexels.com","www.wikidata.org","api.crossref.org","api.worldbank.org"}
INDICATORS = {"SP.POP.TOTL","NY.GDP.MKTP.CD","SE.ADT.LITR.ZS","EG.ELC.ACCS.ZS","SP.DYN.LE00.IN"}

class Policy(BaseModel):
    enabled_providers: list[Provider] = Field(default_factory=list,max_length=5)

class PublicSearch(BaseModel):
    provider: Provider
    query: str = Field(min_length=2,max_length=120)
    public_query_confirmed: Literal[True]
    limit: int = Field(default=3,ge=1,le=5)

    @field_validator("query")
    @classmethod
    def nonblank(cls,v):
        v=v.strip()
        if len(v)<2 or any(ord(c)<32 for c in v):
            raise ValueError("Use a short public search phrase")
        return v

class ChartData(BaseModel):
    title: str = Field(min_length=1,max_length=90)
    labels: list[str] = Field(min_length=1,max_length=10)
    values: list[float] = Field(min_length=1,max_length=10)
    unit: str = Field(default="",max_length=30)

def enabled_on_server():
    configured={p.strip() for p in os.getenv("KAAS_ENRICH_PROVIDERS","").split(",")}
    allowed=configured & PROVIDERS.keys()
    # Stock media use must be reviewed and separately enabled.
    if not os.getenv("PEXELS_API_KEY") or os.getenv("KAAS_PEXELS_TERMS_REVIEWED")!="1":
        allowed.discard("pexels")
    return set(allowed)

def read_policy(con,tenant):
    con.execute("CREATE TABLE IF NOT EXISTS enrichment_policy(tenant TEXT PRIMARY KEY,providers TEXT NOT NULL)")
    row=con.execute("SELECT providers FROM enrichment_policy WHERE tenant=?",(tenant,)).fetchone()
    return set(json.loads(row["providers"])) if row else set()

def write_policy(con,tenant,providers):
    read_policy(con,tenant)
    con.execute("INSERT INTO enrichment_policy VALUES(?,?) ON CONFLICT(tenant) DO UPDATE SET providers=excluded.providers",(tenant,json.dumps(sorted(set(providers)))))

def http_get(url,params=None,headers=None,max_bytes=2_000_000,types=("application/json",)):
    target=urlsplit(url)
    if target.scheme!="https" or target.hostname not in HOSTS or target.username or target.password or target.port not in (None,443):
        raise ValueError("Unapproved provider URL")
    h={"User-Agent":os.getenv("KAAS_ENRICH_USER_AGENT","ScholarPlanetKaaS/0.2 (public knowledge pilot)")}
    h.update(headers or {})
    # Do not forward credentials or use redirects. Bound response size.
    with requests.get(url,params=params,headers=h,timeout=(4,12),stream=True,allow_redirects=False) as response:
        if response.status_code!=200:
            raise RuntimeError("Provider request rejected")
        ctype=response.headers.get("Content-Type","").split(";")[0].strip().lower()
        if ctype not in types:
            raise ValueError("Unexpected provider content type")
        out=bytearray()
        for chunk in response.iter_content(65536):
            out.extend(chunk)
            if len(out)>max_bytes:
                raise ValueError("Provider response too large")
        return bytes(out)

def get_json(url,params=None,headers=None):
    return json.loads(http_get(url,params,headers))

def result(provider,title,url,**kwargs):
    return {"provider":provider,"title":str(title)[:300],"source_url":url,
            "retrieved_at":datetime.now(timezone.utc).isoformat(),
            "review_required":True,**kwargs}

def search(req):
    p,q,n=req.provider,req.query,req.limit
    if p=="iconify":
        data=get_json("https://api.iconify.design/search",{"query":q,"limit":64,"prefix":"lucide"})
        ids=[x for x in data.get("icons",[]) if isinstance(x,str) and re.fullmatch(r"lucide:[a-z0-9-]{1,80}",x)]
        return [result(p,i,"https://icon-sets.iconify.design/lucide/"+i.split(":")[1]+"/",
                       icon_id=i,license_reference="https://github.com/lucide-icons/lucide/blob/main/LICENSE") for i in ids[:n]]
    if p=="pexels":
        data=get_json("https://api.pexels.com/v1/search",{"query":q,"per_page":n,"orientation":"landscape"},{"Authorization":os.environ["PEXELS_API_KEY"]})
        return [result(p,x.get("alt") or "Pexels photo",x["url"],photo_id=x["id"],
                       creator=x.get("photographer",""),creator_url=x.get("photographer_url",""),
                       image_url=x.get("src",{}).get("large",""),license_reference="https://www.pexels.com/license/",
                       terms_reference="https://www.pexels.com/terms-of-service/") for x in data.get("photos",[])[:n]]
    if p=="wikidata":
        data=get_json("https://www.wikidata.org/w/api.php",{"action":"wbsearchentities","search":q,"language":"en","format":"json","limit":n,"type":"item"})
        return [result(p,x.get("label",""),"https://www.wikidata.org/wiki/"+x["id"],entity_id=x["id"],description=x.get("description",""),
                       license_reference="https://www.wikidata.org/wiki/Wikidata:Licensing") for x in data.get("search",[])[:n] if re.fullmatch(r"Q[0-9]+",x.get("id",""))]
    if p=="crossref":
        data=get_json("https://api.crossref.org/works",{"query.bibliographic":q,"rows":n,"select":"DOI,title,publisher,issued,URL"})
        return [result(p,(x.get("title") or ["Untitled"])[0],"https://doi.org/"+x["DOI"],
                       doi=x["DOI"],publisher=x.get("publisher",""),issued=x.get("issued",{}),
                       rights_note="Bibliographic metadata only; linked full text has separate rights.") for x in data.get("message",{}).get("items",[])[:n] if x.get("DOI")]
    # World Bank accepts only an explicit country code and approved indicator code.
    parts=q.upper().split()
    if len(parts)!=2 or not re.fullmatch(r"[A-Z]{2,3}",parts[0]) or parts[1] not in INDICATORS:
        raise ValueError("Use COUNTRY INDICATOR, e.g. IND SP.POP.TOTL")
    country,indicator=parts
    url=f"https://api.worldbank.org/v2/country/{country}/indicator/{indicator}"
    data=get_json(url,{"format":"json","per_page":20,"date":"2000:2026"})
    if not isinstance(data,list) or len(data)<2 or not isinstance(data[1],list):
        return []
    return [result(p,x["indicator"]["value"],url+"?format=json",country=x["country"]["value"],year=x["date"],value=x["value"],
                   indicator=indicator,rights_note="Check indicator-specific terms and cite World Bank and original data provider.")
            for x in data[1] if x.get("value") is not None][:n]

def chart_png(req):
    """Render explicit customer values locally; never send them to chart APIs."""
    import math
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    if len(req.labels)!=len(req.values) or any(not math.isfinite(x) for x in req.values):
        raise ValueError("Chart requires matching labels and finite values")
    if any(not x.strip() or len(x)>35 for x in req.labels):
        raise ValueError("Chart labels must be 1–35 characters")
    fig=Figure(figsize=(10,5.6),dpi=120,facecolor="#F2F6FB")
    ax=fig.subplots()
    ax.barh(range(len(req.labels)),req.values,color="#245AA7")
    ax.set_yticks(range(len(req.labels)),req.labels)
    ax.invert_yaxis()
    ax.set_title(req.title)
    ax.set_xlabel(req.unit)
    ax.axvline(0,color="#496581",linewidth=.8)
    ax.grid(axis="x",alpha=.15)
    fig.tight_layout()
    out=io.BytesIO()
    FigureCanvasAgg(fig).print_png(out)
    return out.getvalue()

def visual_png(candidate):
    """Download only provider-approved media; rasterize restricted icon SVG."""
    if candidate["provider"]=="iconify":
        import cairosvg
        from defusedxml import ElementTree
        name=candidate["icon_id"]
        if not re.fullmatch(r"lucide:[a-z0-9-]{1,80}",name):
            raise ValueError("Invalid icon")
        raw=http_get("https://api.iconify.design/lucide/"+name.split(":")[1]+".svg",
                     {"color":"#245AA7"},max_bytes=100_000,types=("image/svg+xml",))
        root=ElementTree.fromstring(raw)
        tags={"svg","g","path","circle","rect","line","polyline","polygon","ellipse"}
        attributes={"viewBox","width","height","fill","stroke","stroke-width","stroke-linecap","stroke-linejoin","d","cx","cy","r","rx","ry","x","y","x1","y1","x2","y2","points","transform","color","opacity","fill-rule","clip-rule"}
        for el in root.iter():
            if el.tag.split("}")[-1] not in tags:
                raise ValueError("Unsafe SVG element")
            for key,value in el.attrib.items():
                if key not in attributes or re.search(r"url\s*\(|https?:|data:|javascript:",value,re.I):
                    raise ValueError("Unsafe SVG attribute")
        return cairosvg.svg2png(bytestring=raw,output_width=600,output_height=600)
    if candidate["provider"]=="pexels":
        from PIL import Image,ImageOps
        url=candidate["image_url"]
        if urlsplit(url).hostname!="images.pexels.com":
            raise ValueError("Unexpected photo host")
        raw=http_get(url,max_bytes=8_000_000,types=("image/jpeg","image/png","image/webp"))
        with Image.open(io.BytesIO(raw)) as img:
            if img.width*img.height>20_000_000:
                raise ValueError("Image dimensions too large")
            img=ImageOps.exif_transpose(img).convert("RGB")
            img.thumbnail((1300,800))
            out=io.BytesIO()
            img.save(out,format="PNG")
            return out.getvalue()
    raise ValueError("Not a visual provider")

def append_visual_slide(deck,candidate,png):
    """A distinct review-only visual supplement; no invented factual claims."""
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Inches,Pt
    from PIL import Image
    prs=Presentation(io.BytesIO(deck))
    sl=prs.slides.add_slide(prs.slide_layouts[6])
    fill=sl.background.fill
    fill.solid()
    fill.fore_color.rgb=RGBColor.from_string("F2F6FB")
    w,h=prs.slide_width/914400,prs.slide_height/914400
    def text(x,y,bw,bh,value,size):
        shape=sl.shapes.add_textbox(Inches(x),Inches(y),Inches(bw),Inches(bh))
        shape.text_frame.word_wrap=True
        p=shape.text_frame.paragraphs[0]
        p.text=value
        p.font.size=Pt(size)
        p.font.color.rgb=RGBColor.from_string("152B46")
    text(.6,.3,w-1.2,.6,"Visual reference | review required",26)
    with Image.open(io.BytesIO(png)) as im:
        scale=min((w-1.4)/im.width,(h-2.4)/im.height)
        iw,ih=im.width*scale,im.height*scale
    sl.shapes.add_picture(io.BytesIO(png),Inches((w-iw)/2),Inches(1+(h-2.4-ih)/2),width=Inches(iw),height=Inches(ih))
    attribution=(("Photo by "+candidate.get("creator","")+" on Pexels") if candidate["provider"]=="pexels" else "Lucide icon via Iconify")
    text(.6,h-1.1,w-1.2,.4,attribution,15)
    text(.6,h-.65,w-1.2,.4,candidate["source_url"],10)
    sl.notes_slide.notes_text_frame.text=json.dumps({k:v for k,v in candidate.items() if k!="image_url"},ensure_ascii=False)
    out=io.BytesIO()
    prs.save(out)
    return out.getvalue()
