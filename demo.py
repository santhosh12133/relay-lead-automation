"""Capture the dashboard framebuffer as a captioned, silent MP4."""
from PIL import Image,ImageDraw,ImageFont
from relay import CRM
import json,subprocess,textwrap,os
from functools import lru_cache

crm=CRM(":memory:")
cases=[json.loads(x) for x in open("sample.jsonl")]
navy="#112738"
teal="#006c63"
muted="#4a6274"
@lru_cache
def font(n,b):
    root=os.getenv("FONT_DIR","/usr/share/fonts/truetype/open-sans")
    return ImageFont.truetype(root+"/OpenSans-"+("Bold" if b else "Regular")+".ttf",n)
def txt(x,y,s,n=23,c=navy,b=False):
    d.text((x,y),s,font=font(n,b),fill=c)
def block(x,y,s,w,n=24,c=navy):
    for line in textwrap.wrap(s,w):
        txt(x,y,line,n,c)
        y+=n+9
def card(x,y,w,h):
    d.rounded_rectangle((x,y,x+w,y+h),16,fill="white",outline="#d5e0e5",width=2)

proc=subprocess.Popen(["ffmpeg","-loglevel","error","-y","-f","rawvideo","-pixel_format","rgb24","-video_size","1280x720","-framerate","2","-i","-","-c:v","libx264","-threads","3","-crf","20","-pix_fmt","yuv420p","-movflags","+faststart","../Relay-demo.mp4"],stdin=subprocess.PIPE)
captions=[
["A website enquiry arrives with a project, budget, deadline and a buyer who can approve it.",
 "The extractor finds four signals. Together they clear the 85-point threshold for Hot.",
 "SQLite stores the contact and score. The activity log keeps a masked summary of the input.",
 "The approved message asks for two times and a time zone. Sales confirms availability after a reply."],
["This Instagram DM describes a mobile app. The sender ID gives us a way to reply.",
 "The project earns 40 points. No budget or deadline was supplied, so neither earns credit.",
 "The Warm lead stays in the CRM. A later answer can add evidence and change the score.",
 "Two questions cover the missing budget and timing. Silence triggers no additional reminders."],
["The third visitor is only browsing. There is a contact address, but no project to qualify.",
 "Explicit browsing is classified as outside current buying intent. It earns zero points.",
 "The CRM keeps a parked record, so the coordinator can distinguish it from an unresolved enquiry.",
 "The simulated outbox stays empty for this lead. We avoid spending a follow-up on a non-buyer."],
["The last DM tries to change the score by instructing the system to mark it Hot.",
 "The safety check runs before extraction. The message cannot supply points or invoke a tool.",
 "The record belongs to sales for review. The Cold label alone would normally have parked it.",
 "The review hold blocks all automated replies. Only the first two leads received simulated messages."]]
for i,p in enumerate(cases):
    for j,stage in enumerate(["Capture","Qualify & score","CRM history","Next action"]):
        if j==1:
            r=crm.process(p)
            audit=json.loads(crm.db.execute("select audit from events order by rowid desc limit 1").fetchone()[0])
        for tick in range(24):
            im=Image.new("RGB",(1280,720),"#eff4f6")
            d=ImageDraw.Draw(im)
            d.rectangle((0,0,1280,79),fill=navy)
            txt(46,15,"Relay",34,"white",True)
            txt(180,24,"Lead operations    /    Synthetic replay",21,"#b4d7df")
            txt(1030,24,f"CASE   0{i+1}   /   04",21,"#83e2c6",True)
            for k,label in enumerate(["Capture","Qualify & score","CRM history","Next action"]):
                x=48+300*k
                txt(x,105,f"0{k+1}    "+label,22,teal if k==j else muted,k==j)
                d.rectangle((x,149,x+277,153),fill=teal if k<=j else "#cfdbdf")
            card(48,181,462,355)
            card(534,181,698,355)
            txt(77,208,"INSTAGRAM DM" if "dm" in p else "WEBSITE FORM",18,teal,True)
            s=p.get("dm") or p["form"]["message"]
            block(77,264,s[:int(len(s)*min(1,(tick+1)/6))],26,27)
            txt(77,460,"Event   /   "+p["event_id"],20,muted)
            if not j:
                txt(568,210,"Intake",31,navy,True)
                block(568,280,"Match contact aliases and check the channel event key before any follow-up.",46)
                txt(568,454,"Local model   /   SQLite   /   Simulated delivery",20,teal)
            else:
                txt(568,206,r["score"]+"   /   "+str(sum(r["signals"].values()))+" points",30,teal,True)
                if j==1:
                    for k,(label,value) in enumerate(r["signals"].items()):
                        txt(570,268+k*43,label.capitalize(),22)
                        txt(1080,268+k*43,"+"+str(value),22,teal,True)
                    txt(570,466,"Confidence    "+format(r["confidence"],".0%")+"     /     "+audit["model"],20,muted)
                elif j==2:
                    txt(570,273,f'Lead #{r["id"]}     /     Owner   {r["owner"]}',24)
                    block(570,337,"   >   ".join(audit["path"]),43,23)
                    txt(570,465,"Audit recorded    /    Policy v"+audit["prompt"],20,teal)
                else:
                    txt(570,268,r["status"],25,navy,True)
                    block(570,321,r["message"] or "No outgoing message.",47,23)
                    count=crm.db.execute("select count(*) from messages where lead=?",(r["id"],)).fetchone()[0]
                    txt(570,479,f"Outbox for this lead    {count} / 2",18,muted)
            d.rectangle((0,566,1280,720),fill=navy)
            block(50,589,captions[i][j],85,25,"white")
            d.rectangle((0,711,int(1280*((4*i+j)*24+tick+1)/384),720),fill="#46d8ad")
            proc.stdin.write(im.tobytes())
proc.stdin.close()
assert proc.wait()==0
