"""CPU-first editable slides, motion explainers and multi-voice narration."""
import asyncio
import io
import os
import re
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR
from pptx.util import Inches, Pt

W, H = 1280, 720
INK = "#152B46"
MUTED = "#496581"
BG = "#F2F6FB"
WHITE = "#FFFFFF"
ACCENTS = ("#245AA7", "#087D79", "#6754A5", "#A04E24")
VOICE_MAP = {
    "Alex": ("am_michael", "en-US-AndrewNeural"),
    "Maya": ("af_heart", "en-US-AvaNeural"),
}
RATES = {"neutral":1.0,"curious":1.03,"warm":0.97,"thoughtful":0.93,"energetic":1.06}

def clean_spoken_text(text: str) -> str:
    """Strip metadata, not ordinary in-sentence names."""
    text = re.sub(r"\[(?:[^\]\n]{1,80})\]", "", str(text))
    text = re.sub(r"(?im)(^|\n)\s*(?:\*\*)?(?:Alex|Maya|Host|AI Analyst|Narrator|Speaker\s*[12])(?:\*\*)?\s*:\s*(?:\*\*)?", r"\1", text)
    text = re.sub(r"\((?:laughs?|chuckles?|sighs?|pauses?|excitedly|thoughtfully|whispers?|music|sfx)[^)]{0,40}\)", "", text, flags=re.I)
    text = re.sub(r"[*_]+", "", text)
    return " ".join(text.split()).strip()

def choose_layout(slide, index, total):
    selected = slide.get("layout", "auto")
    n = len(slide.get("bullets", []))
    if selected == "comparison" and n != 2:
        selected = "cards"
    if selected in {"cover","cards","process","comparison","takeaway"}:
        return selected
    if index == 0:
        return "cover"
    if index == total - 1:
        return "takeaway"
    # Never imply chronological ordering unless explicitly requested.
    return "cards"

def checked_slides(slides):
    if not slides or len(slides) > 12:
        raise ValueError("Expected 1–12 slides/scenes")
    for row in slides:
        if not isinstance(row.get("title"), str) or not row["title"].strip() or len(row["title"]) > 100:
            raise ValueError("Invalid slide title")
        bullets = row.get("bullets", [])
        if not 1 <= len(bullets) <= 4 or any(not isinstance(x,str) or not x.strip() or len(x)>110 for x in bullets):
            raise ValueError("Each slide needs 1–4 short visual points")
    return slides

def geometry(layout, n):
    """Return normalized card geometry in pixel coordinates, shared by PPT and video."""
    if layout == "process":
        width = (1152 - 18*(n-1)) // n
        return [(64+i*(width+18), 240, width, 322) for i in range(n)]
    if layout == "comparison":
        return [(64, 220, 558, 374),(658,220,558,374)]
    if layout in {"cover","takeaway"}:
        return [(64, 218+i*(370//n),1152, max(62,370//n-12)) for i in range(n)]
    cols = min(2,n)
    rows = (n+cols-1)//cols
    width = (1152-24*(cols-1))//cols
    height = (370-20*(rows-1))//rows
    return [(64+(i%cols)*(width+24),220+(i//cols)*(height+20),width,height) for i in range(n)]

def rgb(hex_value):
    return RGBColor.from_string(hex_value.lstrip("#"))

def ppt_rect(slide, x,y,w,h,color,rounded=False):
    shape=slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE,
                                Inches(x/96), Inches(y/96), Inches(w/96), Inches(h/96))
    shape.fill.solid()
    shape.fill.fore_color.rgb=rgb(color)
    shape.line.fill.background()
    return shape

def ppt_text(slide, x,y,w,h,text,size,color=INK,bold=False):
    shape=slide.shapes.add_textbox(Inches(x/96), Inches(y/96), Inches(w/96), Inches(h/96))
    tf=shape.text_frame
    tf.word_wrap=True
    tf.margin_left=tf.margin_right=Inches(0)
    tf.margin_top=tf.margin_bottom=Inches(0)
    tf.vertical_anchor=MSO_ANCHOR.MIDDLE
    p=tf.paragraphs[0]
    p.text=str(text)
    p.font.name="DejaVu Sans"
    p.font.size=Pt(size)
    p.font.color.rgb=rgb(color)
    p.font.bold=bold
    return shape

def body_size(text,w,h):
    # Bound width as well as height; exact font metrics are used in the video renderer.
    return min(22, max(11, int(min(w/12, h/4, (w*h/max(len(text),1))**0.5*.46))))

def build_pptx_bytes(deck_title: str, slides: List[Dict[str, Any]]) -> bytes:
    checked_slides(slides)
    prs=Presentation()
    prs.slide_width=Inches(W/96)
    prs.slide_height=Inches(H/96)
    for i,row in enumerate(slides):
        slide=prs.slides.add_slide(prs.slide_layouts[6])
        layout=choose_layout(row,i,len(slides))
        dark=layout=="cover"
        back=INK if dark else BG
        fore=WHITE if dark else INK
        fill=slide.background.fill
        fill.solid()
        fill.fore_color.rgb=rgb(back)
        ppt_rect(slide,0,0,W,10,ACCENTS[i%4])
        ppt_text(slide,64,38,1152,30,layout.upper()+"  /  SCHOLAR PLANET",12, "#A8CBE9" if dark else MUTED,True)
        ppt_text(slide,64,76,1152,88,row["title"],30 if len(row["title"])<65 else 24,fore,True)
        ppt_text(slide,64,165,1152,45,row.get("subtitle",""),16,"#C4D9EE" if dark else MUTED)
        for j,(item,(x,y,w,h)) in enumerate(zip(row["bullets"],geometry(layout,len(row["bullets"])))):
            ppt_rect(slide,x,y,w,h,WHITE,True)
            ppt_rect(slide,x,y,7,h,ACCENTS[j%4])
            if layout=="process":
                ppt_text(slide,x+18,y+16,w-36,36,str(j+1).zfill(2),20,ACCENTS[j%4],True)
                ty=y+60
            else:
                ty=y+8
            th=y+h-10-ty
            ppt_text(slide,x+20,ty,w-40,th,item,body_size(item,w-40,th),INK,True)
        ppt_text(slide,64,640,1050,30,"SCHOLAR PLANET  /  "+str(deck_title)[:100],10,"#C4D9EE" if dark else MUTED)
        ppt_text(slide,1120,640,100,30,f"{i+1:02d} / {len(slides):02d}",10,fore)
        refs=", ".join(row.get("evidence_ids",[]))
        slide.notes_slide.notes_text_frame.text=row.get("speakerNotes","") + ("\nEvidence IDs: "+refs if refs else "")
    out=io.BytesIO()
    prs.save(out)
    return out.getvalue()

@lru_cache(maxsize=100)
def font(size,bold=False):
    name="DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    directory=Path(os.getenv("KAAS_FONT_DIR","/usr/share/fonts/truetype/dejavu"))
    try:
        return ImageFont.truetype(str(directory/name),size)
    except OSError:
        try:
            return ImageFont.truetype(name,size)
        except OSError as exc:
            raise RuntimeError("Install DejaVu fonts or set KAAS_FONT_DIR") from exc

def wrapped(text, f, width, draw):
    lines=[]
    for paragraph in str(text).splitlines() or [""]:
        line=""
        for word in paragraph.split():
            if draw.textlength(word,font=f)>width:
                if line:
                    lines.append(line)
                    line=""
                piece=""
                for char in word:
                    if piece and draw.textlength(piece+char,font=f)>width:
                        lines.append(piece)
                        piece=""
                    piece+=char
                line=piece
                continue
            candidate=(line+" "+word).strip()
            if line and draw.textlength(candidate,font=f)>width:
                lines.append(line)
                line=word
            else:
                line=candidate
        lines.append(line)
    return "\n".join(lines)

def fit_text(draw,xywh,text,max_size,color,bold=False):
    x,y,w,h=xywh
    for size in range(max_size,11,-1):
        f=font(size,bold)
        content=wrapped(text,f,w,draw)
        bbox=draw.multiline_textbbox((0,0),content,font=f,spacing=5)
        if bbox[2]-bbox[0]<=w and bbox[3]-bbox[1]<=h:
            draw.multiline_text((x,y-bbox[1]+(h-(bbox[3]-bbox[1]))/2),content,font=f,fill=color,spacing=5)
            return
    raise ValueError("Visual content does not fit; shorten the text")

def scene_frame(row,index,total,revealed):
    layout=choose_layout(row,index,total)
    dark=layout=="cover"
    img=Image.new("RGB",(W,H),INK if dark else BG)
    draw=ImageDraw.Draw(img)
    draw.rectangle((0,0,W,10),fill=ACCENTS[index%4])
    fit_text(draw,(64,35,1152,32),layout.upper()+" / SCHOLAR PLANET",18,"#C4D9EE" if dark else MUTED,True)
    fit_text(draw,(64,76,1152,88),row["title"],47,WHITE if dark else INK,True)
    fit_text(draw,(64,165,1152,43),row.get("subtitle",""),26,"#C4D9EE" if dark else MUTED)
    for j,(item,(x,y,w,h)) in enumerate(zip(row["bullets"],geometry(layout,len(row["bullets"])))):
        if j>=revealed:
            continue
        draw.rounded_rectangle((x,y,x+w,y+h),radius=16,fill=WHITE)
        draw.rectangle((x,y,x+7,y+h),fill=ACCENTS[j%4])
        top=y+12
        if layout=="process":
            fit_text(draw,(x+18,y+14,w-36,36),str(j+1).zfill(2),30,ACCENTS[j%4],True)
            top=y+60
        fit_text(draw,(x+20,top,w-40,y+h-12-top),item,32,INK,True)
    fit_text(draw,(64,630,1050,36),"SCHOLAR PLANET  /  KNOWLEDGE EXPLAINER",17,"#C4D9EE" if dark else MUTED)
    fit_text(draw,(1120,630,100,36),f"{index+1:02d}/{total:02d}",17,WHITE if dark else INK)
    return np.asarray(img).copy()

@lru_cache(maxsize=1)
def kokoro_pipeline():
    from kokoro import KPipeline
    return KPipeline(lang_code="a",device="cpu")

async def edge_turn(text,voice,path,speed):
    import edge_tts
    rate=f"{round((speed-1)*100):+d}%"
    await edge_tts.Communicate(text,voice,rate=rate).save(str(path))

def synthesize(text,speaker,emotion,directory,stem):
    text=clean_spoken_text(text)
    if not text or speaker not in VOICE_MAP:
        raise ValueError("Empty dialogue or unknown speaker")
    speed=RATES.get(emotion,1.0)
    local,remote=VOICE_MAP[speaker]
    provider=os.getenv("KAAS_TTS_PROVIDER","kokoro").lower()
    if provider=="kokoro":
        try:
            import soundfile as sf
            path=directory/(stem+".wav")
            chunks=[np.asarray(audio,dtype=np.float32) for _,_,audio in kokoro_pipeline()(text,voice=local,speed=speed) if audio is not None]
            if not chunks:
                raise RuntimeError("Kokoro returned no speech")
            sf.write(str(path),np.concatenate(chunks),24000)
        except ImportError:
            provider="edge"
    if provider=="edge":
        path=directory/(stem+".mp3")
        try:
            asyncio.run(edge_turn(text,remote,path,speed))
        except Exception:
            provider="gtts"
    if provider=="gtts":
        try:
            from gtts import gTTS
            path=directory/(stem+".mp3")
            tld="co.uk" if speaker=="Alex" else "com"
            gTTS(text=text,lang="en",tld=tld).save(str(path))
        except Exception:
            import subprocess
            path=directory/(stem+".wav")
            ps_script=(
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                f"$s.SetOutputToWaveFile('{str(path).replace(chr(39), chr(39)*2)}'); "
                f"$s.Speak('{text.replace(chr(39), chr(39)*2)}'); "
                "$s.Dispose()"
            )
            subprocess.run(["powershell","-NoProfile","-Command",ps_script],check=True,timeout=30)
    elif provider not in {"kokoro","edge"}:
        raise ValueError("KAAS_TTS_PROVIDER must be kokoro, edge, or gtts")
    if not path.is_file() or path.stat().st_size==0:
        raise RuntimeError("Speech synthesis returned no audio")
    return path

def build_podcast_mp3(turns: List[Dict[str, Any]]) -> bytes:
    from moviepy.editor import AudioFileClip, AudioClip, concatenate_audioclips
    if not 2<=len(turns)<=16 or {t.get("speaker") for t in turns}!={"Alex","Maya"}:
        raise ValueError("Expected 2–16 turns with both speakers")
    with tempfile.TemporaryDirectory() as folder:
        directory=Path(folder)
        clips=[]
        combined=None
        try:
            for i,t in enumerate(turns):
                path=synthesize(t.get("text",""),t["speaker"],t.get("emotion","neutral"),directory,f"turn_{i}")
                voice=AudioFileClip(str(path),fps=24000)
                clips.append(voice)
                if i<len(turns)-1:
                    pause=max(100,min(1200,int(t.get("pause_after_ms",300))))/1000
                    clips.append(AudioClip(lambda times: np.zeros((len(times),2)) if np.ndim(times) else np.zeros(2),duration=pause,fps=24000))
            combined=concatenate_audioclips(clips)
            output=directory/"podcast.mp3"
            combined.write_audiofile(str(output),fps=24000,codec="libmp3lame",bitrate="96k",logger=None)
            return output.read_bytes()
        finally:
            if combined is not None:
                combined.close()
            for clip in clips:
                clip.close()

def build_video_mp4(scenes: List[Dict[str, Any]]) -> bytes:
    from moviepy.editor import AudioFileClip, VideoClip, concatenate_videoclips
    checked_slides(scenes)
    if len(scenes)>8:
        raise ValueError("Maximum eight scenes per CPU job")
    with tempfile.TemporaryDirectory() as folder:
        directory=Path(folder)
        clips=[]
        audio=[]
        final=None
        try:
            for i,row in enumerate(scenes):
                path=synthesize(row.get("narration",""),"Maya","warm",directory,f"scene_{i}")
                speech=AudioFileClip(str(path))
                audio.append(speech)
                duration=max(3,min(30,float(row.get("durationSec",7))),speech.duration+0.4)
                if duration>90:
                    raise ValueError("Scene narration exceeds 90 seconds")
                n=len(row["bullets"])
                frames=[scene_frame(row,i,len(scenes),j) for j in range(n+1)]
                def make_frame(t,frames=frames,n=n,duration=duration):
                    # Progressive card entrance, with a short crossfade at each reveal.
                    interval=max(.5,(duration-.5)/n)
                    phase=max(0,t-.2)/interval
                    stage=min(n,int(phase)+1)
                    alpha=min(1,max(0,(phase-int(phase))*interval/.28))
                    if t<.2:
                        stage=0
                    if stage==0:
                        result=frames[0].copy()
                    elif phase>=n:
                        result=frames[-1].copy()
                    else:
                        result=np.asarray(Image.blend(Image.fromarray(frames[stage-1]),Image.fromarray(frames[stage]),alpha)).copy()
                    result[H-7:H,:int(W*min(1,t/duration)),:]=[36,90,167]
                    return result
                clip=VideoClip(make_frame,duration=duration).set_audio(speech)
                clips.append(clip)
            final=concatenate_videoclips(clips,method="compose")
            output=directory/"explainer.mp4"
            final.write_videofile(str(output),fps=24,codec="libx264",audio_codec="aac",preset="veryfast",threads=int(os.getenv("KAAS_RENDER_THREADS","2")),logger=None)
            return output.read_bytes()
        finally:
            if final is not None:
                final.close()
            for clip in clips+audio:
                clip.close()
