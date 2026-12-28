local choices = {"Flick 1","Flick 2","Flick 3","Flick 4"}
local s = ui.state { index = 1, lost = true }
local function sample(path, when)
    local last = path[1][2]
    for i,p in ipairs(path) do
        if p[1] > when then break end
        last = p[2]
    end
    return last
end
return function()
    local d = traces[s.index]
    return ui.column {gap=12,
        ui.text { "Distance left to scroll", size="lg", weight=600 },
        ui.tabs {options=choices, value=choices[s.index], on_change=function(v)
            for i,k in ipairs(choices) do if v==k then s.index=i end end
        end},
        ui.row {gap=18,wrap=true,
            ui.text { "●  Glide", color="chart1",weight=600,size="sm" },
            ui.text { "●  Raw", color="chart2",weight=600,size="sm" },
            ui.text { "Physical pixels", color="muted",size="sm" } },
        ui.canvas {height=261,draw=function(g,w,h,t)
            local right=w-13
            local left=33
            local top=31
            local bottom=h-38
            local x=ui.scale(-250,125,left,right)
            local y=ui.scale(0,d.dy*4,bottom,top)
            for i=0,4 do
                local p=d.dy*i
                g:line(left,y(p),right,y(p),{color="border",width=1})
                g:text(left-9,y(p),tostring(p),{color="muted",size="xs",align="end",baseline="middle",mono=true})
            end
            for i=-250,100,50 do
                if w>490 or i%100==0 then
                    g:text(x(i),bottom+18,tostring(i),{color="muted",size="xs",align="center",baseline="top",mono=true})
                end
            end
            g:line(x(0),top,x(0),bottom,{color="faint",width=1})
            g:text(x(0),top-8,"Final input",{color="muted",size="xs",align="center",baseline="bottom"})
            local function stairs(path,color)
                local prev=path[1]
                for i,p in ipairs(path) do
                    if i>1 then
                        g:line(x(prev[1]),y(prev[2]),x(p[1]),y(prev[2]),{color=color,width=2})
                        g:line(x(p[1]),y(prev[2]),x(p[1]),y(p[2]),{color=color,width=1.5})
                        g:circle(x(p[1]),y(p[2]),1.8,{fill=color})
                    end
                    prev=p
                end
                g:line(x(prev[1]),y(prev[2]),right,y(prev[2]),{color=color,width=2})
            end
            stairs(d.raw,"chart2")
            stairs(d.glide,"chart1")
            if s.lost then
                for _,v in ipairs(d.drops) do
                    g:line(x(v),bottom+5,x(v),bottom+12,{color="danger",width=2.5})
                end
            end
            local m=g.pointer
            if m and m.x>=left and m.x<=right and m.y>=top and m.y<=bottom then
                local ms=ui.lerp(-250,125,(m.x-left)/(right-left))
                local a=sample(d.raw,ms)
                local b=sample(d.glide,ms)
                g:line(m.x,top,m.x,bottom,{color="muted",width=1})
                g:circle(m.x,y(a),3.4,{fill="chart2"})
                g:circle(m.x,y(b),3.4,{fill="chart1"})
                g:text(2,5,string.format("%.0f ms   %.2f / %.2f px",ms,b,a),{color="text",size="xs",mono=true,baseline="top"})
            end
        end },
        ui.text { "Milliseconds from the last movement packet. Each step holds until the next positive Metal presentation report.",size="sm",color="muted" },
        ui.toggle {label="Mark Glide targets with zero presentation time", value=s.lost, on_change=function(v) s.lost=v end},
        ui.text { "First raw and Glide runs of the synthetic mixed replay on the primary 120 Hz display. Positions come from draw commands. Times come from Metal.",size="xs",color="muted" },
    }
end
