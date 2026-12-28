#!/usr/bin/env python3
"""Prepare an interactive Zeron chart from the measured data, without any network access."""
import csv
import gzip
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/'results'

def summary(suite):
    with (ROOT/suite/'summary.csv').open() as source:
        return {row['label']:row for row in csv.DictReader(source)}

def read_steps(name,n=36):
    with gzip.open(ROOT/'motion'/(name+'-01.csv.gz'),'rt') as source:
        rows=[r for r in csv.DictReader(source) if r['measured']=='1' and float(r['actual'])>0]
    # Use the first run of adjacent presentations to separate spatial
    # jitter from missing display slots. No exclusions based on distance.
    steps=[]
    for a,b in zip(rows,rows[1:]):
        if abs((float(b['actual'])-float(a['actual']))*120-1)>=0.2:
            steps=[]
            continue
        steps.append((int(b['offset'])-int(a['offset'])+1536)%3072-1536)
        if len(steps)==n:
            return steps
    raise ValueError('insufficient contiguous samples')

def emit():
    stalls=summary('stalls')
    motion=summary('motion')
    metrics=['target_gap_pct','shown_hz','missed_update_pct']
    script='local sets = {\n'
    for name in metrics:
        script+='    {'
        for driver in ('main','split'):
            data=[float(stalls[driver+str(t)][name]) for t in (0,5,10,20,50)]
            script+='{'+','.join(f'{v:.5f}' for v in data)+'},'
        script+='},\n'
    script+='}\n'
    for name in ('latest97','smooth97'):
        script+='local '+name+' = {'+','.join(map(str,read_steps(name)))+'}\n'
    script+='local timing = {\n'
    for variant,label in [('latest97','Latest'),('smooth97','Interpolate'),('lead97','Limited lead')]:
        r=motion[variant]
        script+='    {"%s", "%.1f%%", "%.1f ms"},\n'%(label,float(r['unchanged_step_pct']),float(r['content_to_shown_us_50'])/1000)
    script+='}\n'
    with (ROOT/'memory'/'summary.csv').open() as source:
        mem=[m for m in csv.DictReader(source) if m['path']=='oneShot']
    assert len(mem)==5
    for key,field in [('memTotal','total_mib'),('memGraphics','unmapped_graphics_mib'),('memSurface','iosurface_mib')]:
        script+='local '+key+' = {'+','.join(f'{float(m[field]):.3f}' for m in mem)+'}\n'
    script+='''
local s = ui.state { tab = "Stalls", what = "Callback gaps", speed = 6000, ready = 20, budget = 30 }
local function stallView()
    local i = if s.what == "Callback gaps" then 1 elseif s.what == "Shown per second" then 2 else 3
    local notes = {
        "Estimated missing callbacks as a share of target intervals. A gap is counted once even if the previous drawable also arrived late.",
        "Positive presentation reports divided by elapsed measurement time. The graph includes scheduler and compositor variation.",
        "Includes estimated callback gaps, application skips and zero-time drawable reports. The trials ran under varying background load."
    }
    return ui.column { gap = 12,
        ui.text { "Document stalls at 120 Hz", size = "lg", weight = 600 },
        ui.tabs { options = {"Callback gaps","Shown per second","All misses"}, value = s.what,
            on_change = function(v) s.what = v end },
        ui.chart { type = "bar", height = 204, min = 0, unit = if i == 2 then " Hz" else "%", decimals = 2,
            x = {"0 ms","5 ms","10 ms","20 ms","50 ms"},
            series = {
                { name = "Main loop", values = sets[i][1], color = "chart2" },
                { name = "Separate loops", values = sets[i][2], color = "chart1" }
            }
        },
        ui.text { "Each stall ran eight times per second. Three trials per setting used continuous cached motion.", size = "sm", color = "muted" },
        ui.text { notes[i], size = "sm", color = "muted" }
    }
end
local function motionView()
    return ui.column { gap = 12,
        ui.text { "Motion per refresh at 6,000 px/s", size = "lg", weight = 600 },
        ui.chart { type = "line", height = 182, min = 0, unit = " px", decimals = 0,
            x = ui.map(latest97, function(v, i) return tostring(i) end),
            series = {
                { name = "Latest sample", values = latest97, color = "chart2" },
                { name = "Interpolated", values = smooth97, color = "chart1" }
            }
        },
        ui.text { "Each line shows 36 consecutive displacement steps from its first 97 Hz input trial. At 120 Hz the ideal step is 50 px.", size = "sm", color = "muted" },
        ui.table { columns = {"Sampling", { label = "Repeated steps", align = "end" }, { label = "Median age", align = "end" }}, rows = timing },
        ui.text { "The table pools three trials. Age refers to the time represented by the visible position. Limited lead allows up to 3 ms of extrapolation on a steady stroke.", size = "sm", color = "muted" }
    }
end
local function memoryView()
    return ui.column { gap = 12,
        ui.text { "Memory after a single paint", size = "lg", weight = 600 },
        ui.chart { type = "bar", height = 192, min = 0, unit = " MiB", decimals = 1,
            x = {"2 s","6 s","10 s","15 s","22 s"},
            series = {
                { name = "Process total", values = memTotal, color = "chart1" },
                { name = "Unmapped graphics", values = memGraphics, color = "chart2" },
                { name = "IOSurface", values = memSurface, color = "chart3" }
            }
        },
        ui.text { "One static on-demand launch, measured by macOS footprint. The total includes both categories. The process kept its 128 KiB scene, glyph atlas and command queue.", size = "sm", color = "muted" },
        ui.text { "Reclamation depends on the system. The observed timing is not a guaranteed timeout.", size = "sm", color = "muted" }
    }
end
local function cacheView()
    local margin = math.ceil(s.speed/120)
    local ahead = math.ceil(s.speed*s.ready/1000) + margin
    local bands = math.ceil((1964+255+ahead)/256)
    local bytes = 3*bands
    local reach = math.max(0,math.floor(s.budget/3)*256-1964-255)
    local ok = reach >= ahead
    return ui.column { gap = 14,
        ui.text { "How much cached content is enough?", size = "lg", weight = 600 },
        ui.text { "Modeled 3,024 × 1,964 px viewport. Each horizontal band has twelve 256 px BGRA8 tiles and uses 3 MiB.", size = "sm", color = "muted" },
        ui.slider { label = "Scroll speed", value = s.speed, min = 0, max = 16000, step = 500, unit = " px/s", on_change = function(v) s.speed = v end },
        ui.slider { label = "Time until ready", value = s.ready, min = 0, max = 100, step = 5, unit = " ms", on_change = function(v) s.ready = v end },
        ui.slider { label = "Tile budget", value = s.budget, min = 27, max = 54, step = 3, unit = " MiB", on_change = function(v) s.budget = v end },
        ui.row { gap = 24, wrap = true,
            ui.stat { label = "Needed ahead", value = tostring(ahead).." px" },
            ui.stat { label = "Required cache", value = tostring(bytes).." MiB" },
            ui.stat { label = "Covered ahead", value = tostring(math.min(reach,ahead)).." px" }
        },
        ui.text { if ok then "The requested reserve fits." else "The reserve is short by "..tostring(ahead-reach).." px.", color = if ok then "success" else "warning", weight = 600 },
        ui.text { "Allows one extra 120 Hz interval and the worst vertical tile alignment. Excludes drawables, atlas pages and overlapping generations.", size = "sm", color = "muted" }
    }
end
return function()
    return ui.column { gap = 16,
        ui.tabs { options = {"Stalls","Motion","Memory","Tile budget"}, value = s.tab, on_change = function(v) s.tab = v end },
        if s.tab == "Stalls" then stallView() elseif s.tab == "Motion" then motionView() elseif s.tab == "Memory" then memoryView() else cacheView()
    }
end
'''
    return dict(script=script,title="Dream scrolling on Apple M5 Max")
if __name__=='__main__':
    print(json.dumps(emit()))
