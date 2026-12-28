"""Make a four-page reading copy from the published summaries."""
import csv, sys
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics as pm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import simpleSplit
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from visual import read_steps,summary
W,H=A4
for key,name in [('Regular','Arial'),('Bold','Arial Bold'),('Title','Georgia'),('Italic','Georgia Italic')]:
    pm.registerFont(TTFont(key,'/System/Library/Fonts/Supplemental/'+name+'.ttf'))
path=ROOT/'build/Dream-Metal-brief.pdf'
path.parent.mkdir(parents=True,exist_ok=True)
c=Canvas(str(path),pagesize=A4,invariant=True,pageCompression=True)
c.setTitle('Smooth scrolling in Dream')
c.setAuthor('Dream Metal research lab')
c.setSubject('An Apple M5 Max experiment in input latency, presentation and memory')
ink='#112A36'; body='#1D3946'; sub='#495E68'; rule='#C8D7D8'; teal='#00695F'; orange='#B34A25'; tint='#EBF5F2'
P=43
R=W-P
width=R-P
def txt(x,y,s,size=10.5,f='Regular',color=body,anchor='left',bound=None):
    w=pm.stringWidth(s,f,size)
    if bound and w>bound+0.1:print('over by',w-bound,s)
    if anchor=='center':x-=w/2
    if anchor=='right':x-=w
    assert x>=P-2 and x+w<=R+2,(x,x+w,R,s)
    c.setFillColor(HexColor(color)); c.setFont(f,size); c.drawString(x,H-y,s)
def line(x,y,x2,y2,color=rule,weight=.6):
    c.setLineWidth(weight);c.setStrokeColor(HexColor(color));c.line(x,H-y,x2,H-y2)
def box(x,y,w,h,color):
    c.setFillColor(HexColor(color));c.rect(x,H-y-h,w,h,stroke=0,fill=1)
def para(x,y,s,w=width,size=10.7,leading=15.3,f='Regular',color=body,end=None):
    start=y
    for row in simpleSplit(s,f,size,w):
        txt(x,y,row,size,f,color);y+=leading
    if end and y-leading>end:print('too tall',start,y-leading,end)
    return y
def marker(x,y,label,color):
    box(x,y-6,7,7,color);txt(x+12,y,label,9,'Bold',color)
def top(n,section,title,desc):
    box(P,35,15,4,teal)
    txt(P+23,41,'DREAM     /     METAL     /     FIELD NOTES',9,'Bold',teal)
    txt(R,41,section,9,'Bold',sub,'right')
    line(P,53,R,53)
    txt(P,96,title,32,'Title',ink)
    para(P,125,desc,width,12.4,17.5,color=body,end=165)
    line(P,786,R,786)
    txt(P,805,'Apple M5 Max     /     macOS 26.4     /     Dream 66457e52',9,'Regular',sub)
    txt(R,805,'DEC 2026      /      %02d     OF     04'%n,8.7,'Bold',teal,'right')
def section(y,s):txt(P,y,s,16,'Bold',ink)
def table(y,header,rows,ends,ht=23,strong=()):
    allrows=[header]+rows
    for j,row in enumerate(allrows):
        top=y+j*ht
        if j==0:box(P,top,width,ht,ink)
        if j in strong:box(P,top,width,ht,tint)
        for i,s in enumerate(row):
            color='#FFFFFF' if j==0 else (teal if j in strong else body)
            x=P+8 if i==0 else ends[i-1]
            prev=P if i==0 else ends[i-2] if i>=2 else ends[0]-78
            allowed=ends[0]-P-88 if i==0 else x-prev-6
            txt(x,top+ht*.5+3.3,s,9.1 if j==0 else 10.1,'Bold' if j==0 or j in strong else 'Regular',color,'left' if i==0 else 'right',bound=allowed)
        line(P,top+ht,R,top+ht)
    return y+ht*len(allrows)
def note(y,s,end):para(P,y,s,width,9.2,12.4,color=sub,end=end)
def link(x,y,s,url):
    txt(x,y,s,8.9,'Bold',teal)
    w=pm.stringWidth(s,'Bold',8.9)
    line(x,y+2,x+w,y+2,teal,.35)
    c.linkURL(url,(x,H-y-3,x+w,H-y+10),relative=0,thickness=0)
    return x+w+19

st=summary('stalls')
top(1,'SCHEDULING','Smooth scrolling in Dream',
    'Keep AppKit free to deliver input. Build the document on a worker, then move the last valid scene on a dedicated display loop. This protects scrolling even when a new document takes several refreshes to arrive.')
section(196,'What happens when the document stalls?')
txt(P,217,'Estimated missing display callbacks at 120 Hz',10.3,'Regular',sub)
marker(360,217,'Main loop',orange);marker(453,217,'Split loops',teal)
left,right=97,501
for i in range(5):
    x=left+(right-left)*i/4
    line(x,238,x,384)
    txt(x,398,str(i*10)+'%',8.5,'Regular',sub,'center')
for i,t in enumerate((0,5,10,20,50)):
    y=248+i*30
    txt(82,y+4,f'{t} ms',9.5,'Bold',sub,'right')
    for slot,key,color in [(0,'main',orange),(1,'split',teal)]:
        row=st[key+str(t)]; v=float(row['target_gap_pct'])
        length=(right-left)*v/40
        cy=y-6+slot*12
        if length:box(left,cy-4.8,length,9.6,color)
        if length>280:txt(left+length-5,cy+2.8,f'{v:.2f}%',8.2,'Bold','#FFFFFF','right')
        else:txt(left+length+5,cy+2.8,f'{v:.2f}%',8.2,'Bold',color)
note(422,'Clock-driven motion. Three 7-second trials per setting. The producer stalled at a requested 8 Hz. The split configuration moved both production and presentation off the main loop.',437)
section(472,'A smooth callback stream can still show stale input')
para(P,494,'With a separate presenter, both variants below reported about 116 presentations per second. Moving the 50 ms document stall off the input thread cut repeated positions from 1,058 of 2,691 adjacent steps to one of 2,673.',end=527)
table(545,['Document thread','Shown / s','Repeated steps','Input age P95'],[
    ['Main','116.0','39.32%','74.9 ms'],['Worker','115.7','0.04%','35.6 ms']],[316,426,R-9],24,(2,))
note(635,'Three 8-second runs of each variant with a synthetic 240 Hz input source on the main queue. A repeated position is an unchanged offset between two positive reports about one refresh apart.',650)
box(P,673,width,90,tint)
txt(P+14,695,'What the experiment establishes',11.2,'Bold',teal)
para(P+14,714,'The split design prevented most stall-related gaps. With 50 ms stalls, it still missed 3.97% of estimated updates after zero-time drawables were counted in the clock test. Apple permits scheduling delays. No setting guaranteed perfect delivery.',width-28,10.5,14.8,end=750)
c.showPage()
top(2,'MOTION AND COST','Make each step count',
    'A run showed all 960 submitted frames and still repeated about one in five positions. Frame counts capture delivery. A second measurement must track how far the content actually moved.')
section(192,'Where the uneven motion comes from')
txt(P,214,'Pixels per 120 Hz refresh with a 97 Hz input stream',10,'Regular',sub)
marker(355,214,'Latest input',orange);marker(452,214,'Interpolated',teal)
left,right=75,R-4
def px(i):return left+(right-left)*i/35
def py(v):return 333-v*1.4
for v in [0,25,50,75]:
    line(left,py(v),right,py(v))
    txt(left-9,py(v)+3,str(v),8.7,'Regular',sub,'right')
for name,color in [('latest97',orange),('smooth97',teal)]:
    vals=read_steps(name)
    for i,v in enumerate(vals):
        if i>0:line(px(i-1),py(vals[i-1]),px(i),py(v),color,1.45)
    for i,v in enumerate(vals):
        c.setFillColor(HexColor(color));c.circle(px(i),H-py(v),1.65,fill=1,stroke=0)
for j in (1,6,12,18,24,30,36):txt(px(j-1),349,str(j),8.6,'Regular',sub,'center')
note(367,'First 36 adjacent displacement steps in the first trial of each policy. The list moved at 6,000 physical px/s. A steady 50 px step is ideal. The latest sample sometimes repeated, then jumped more than 60 px.',383)
para(P,409,'Across three trials per policy, an 11 ms interpolation delay removed repeats on this constant-speed trace. Median motion age rose from 29.6 to 36.0 ms. A bounded 3 ms lead reduced that to 33.0 ms. Test starts, stops and reversals before applying prediction to real gestures.',end=457)
section(488,'What it costs to move the same list')
table(503,['Rendering strategy','Content','App CPU','CPU P99','GPU P99'],[
    ['Retained, classic Metal','128 KiB','4.21%','190 µs','1,571 µs'],
    ['Retained, Metal 4','128 KiB','4.18%','98 µs','1,591 µs'],
    ['Rebuild visible instances','121 KiB','4.50%','216 µs','1,626 µs'],
    ['Sample a baked strip','17.5 MiB','4.01%','206 µs','1,379 µs'],
    ['Clear only','0 KiB','4.15%','199 µs','852 µs'],
],[284,370,454,R-9],22,(1,2))
note(653,'Three 9-second trials per path, 1440 × 900 physical pixels. Content is allocated scene and atlas storage. App CPU is the median percentage of one core. CPU P99 spans callback to commit and present return. GPU P99 spans GPU start to end. Each represents a wall interval.',685)
para(P,712,'Keep the packed list and an R8 glyph atlas. Update a 16-byte viewport and draw visible ranges. The baked strip cost 140 times as many content bytes. Even the empty pass exceeded the 500 µs GPU target at P99, so the tail needs independent profiling.',end=758)
c.showPage()

top(3,'PROCESS MEMORY','Why the process stays large',
    'The list and its glyph atlas needed 128 KiB. The active classic process held 217.2 MiB. Most of that footprint belonged to the graphics system. Keeping the list cached was cheap.')
section(191,'What remained after a single on-demand paint')
txt(P,212,'Process footprint in MiB, seconds after launch',10.2,'Regular',sub)
marker(327,212,'Process total',teal)
marker(421,212,'Unmapped graphics',orange)
with (ROOT/'results/memory/summary.csv').open() as source:
    history=[m for m in csv.DictReader(source) if m['path']=='oneShot']
assert len(history)==5
base=370
for v in [0,50,100,150,200]:
    yy=base-.60*v
    line(76,yy,R,yy); txt(67,yy+3,str(v),8.7,'Regular',sub,'right')
for i,m in enumerate(history):
    x=126+i*94
    for off,k,color in [(-20,'total_mib',teal),(20,'unmapped_graphics_mib',orange)]:
        v=float(m[k])
        box(x+off-16,base-.6*v,32,.6*v,color)
        txt(x+off,base-.6*v-6,f'{v:.1f}',8.6,'Bold',color,'center')
    txt(x,388,str(round(float(m['seconds'])))+' s',9,'Bold',sub,'center')
note(411,'One process kept its queue, list, atlas and 5.1 MiB of IOSurface memory. The macOS footprint tool includes unmapped graphics in the total. The timing of reclamation can vary by machine and load.',430)
section(459,'Even infrequent draws can keep graphics memory active')
table(474,['One snapshot at 3.5 s','Process','Unmapped graphics','IOSurface'],[
    ['Clear only, 1440 × 900','208.2 MiB','169.8 MiB','20.3 MiB'],
    ['Retained, 1440 × 900','217.2 MiB','177.8 MiB','20.3 MiB'],
    ['Retained, 3024 × 1964','306.0 MiB','184.4 MiB','91.8 MiB'],
    ['One change every 250 ms','206.8 MiB','177.8 MiB','10.2 MiB'],
],[311,448,R-9],22)
para(P,607,'Stop submissions when the view is unchanged. Use a small cached layer for a predictable caret or indicator. Budget each promoted group. Releasing useful list geometry would save very little compared with a full-size backing surface.',end=654)
box(P,665,width,100,tint)
txt(P+14,687,'Reserve pixels in the direction of motion',11.3,'Bold',teal)
para(P+14,706,'At 6,000 px/s, content taking 20 ms to become usable needs 120 px ahead. Add 50 px for one refresh of uncertainty. With 256 px BGRA8 tiles and a horizontally aligned 3024 × 1964 viewport, that costs up to 30 MiB including the visible area. This is a capacity model.',width-28,10.4,14.2,end=755)
c.showPage()

def finalpage():
    ss=summary('soak')
    idle=summary('idle')
    top(4,'RELEASE CRITERIA','What to ship first',
        'Make retained composition opt-in for eligible scroll groups. Preserve the existing path for unsupported effects, changes of scale and blocking input decisions. Verify the last mutation before pausing.')
    section(189,'Continuous scrolling under contention')
    rows=[]
    for k,label in [('classic','Classic Metal'),('modern','Metal 4')]:
        m=ss[k]
        rows.append([label, f"{int(m['positive']):,}", f"{float(m['missed_update_pct']):.2f}%",f"{float(m['critical_us_99']):,.0f} µs", f"{float(m['gpu_us_99']):,.0f} µs", f"{float(m['input_to_shown_us_95'])/1000:.1f} ms"])
    table(205,['Backend','Shown','Misses','CPU P99','GPU P99','Input P95'],rows,[205,278,358,446,R-9],23)
    note(291,'Three 30-second runs per backend with a 240 Hz synthetic input source. A worker stalled for 50 ms at a requested 8 Hz. Misses include estimated callback gaps, skipped submissions and zero-time drawables. Age ends at the reported presentation time. No optical measurement was made.',322)
    section(351,'Use a different path when the work changes')
    def item(y,label,s):
        txt(P,y,label,10.5,'Bold',teal)
        para(160,y,s,R-160,10.2,14.1,end=y+44)
    item(376,'Continuous input','Combine all accepted deltas into a timestamped position. Let a dedicated CAMetalDisplayLink consume the newest valid state. Cap unfinished work at two submissions across three resource versions.')
    item(434,'Infrequent input','Acquire a drawable on a worker and wake the presenter once. Confirm the latest change and bound retries. Pausing immediately after submit left all 96 measured changes per backend without a positive report.')
    item(492,'Known animation',f"A cached group with a Core Animation translation used {float(idle['ca']['cpu_pct_median']):.2f}% of one app core and {float(idle['ca']['phys_mib_median']):.1f} MiB of process footprint. No recurring Metal submissions were needed. Motion delivery and system CPU remain unverified.")
    item(550,'Static content','Both on-demand trials confirmed their first paint. Each measured idle window then recorded zero submissions and zero run-loop wakes. Keep a dirty generation to avoid losing a wake when a new change arrives.')
    box(P,614,width,88,tint)
    txt(P+13,636,'Before targeting fewer than one miss per thousand updates',11.1,'Bold',teal)
    para(P+13,656,'Repeat under a defined quiet load on the slowest supported Mac. Check real trackpads, nested scrolling, content misses, reversals, occlusion and resize. Profile allocations and blocked stacks separately. This shared desktop cannot certify a release threshold.',width-26,10.2,14.1,end=691)
    note(725,'The lab uses a finite list and Dream with a native AppKit host. See REPORT.md for the findings, DESIGN.md for the integration plan and DATA.md for metric definitions and reproducible traces.',744)
    x=link(P,764,'Dream source','https://github.com/zeronsh/dream/tree/66457e52b34f993566084e484c36c31e7373ca37')
    x=link(x,764,'Apple display link','https://developer.apple.com/documentation/quartzcore/cametaldisplaylink')
    x=link(x,764,'Presentation timing','https://developer.apple.com/documentation/metal/mtldrawable/presentedtime')
    x=link(x,764,'Motion study','https://gery.casiez.net/async/')
    c.showPage()
if (ROOT/'results/soak/summary.csv').exists():finalpage()
c.save()
print(path)
