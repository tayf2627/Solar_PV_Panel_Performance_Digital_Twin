"""Generate grafana/dashboards/pv_twin.json.

Run from the repository root after changing panels:
    python grafana/build_dashboard.py
"""
import json, sys

OUT = sys.argv[1] if len(sys.argv) > 1 else "grafana/dashboards/pv_twin.json"
DS = {"type": "influxdb", "uid": "influxdb-pv"}

# Light-mode reference palette: categorical slots + fixed status colors
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
GREY = "#9c9c9c"      # neutral (low irradiance / none)
INK_2 = "#666666"     # secondary ink (reference line: expected at MPP)
GOOD, WARN, SERIOUS, CRIT = "#0aac23", "#fbb315", "#f18a59", "#dc3c3d"

BASE = 'from(bucket: "pv")\n  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)\n'

def flt(meas, fields):
    cond = " or ".join(f'r._field == "{f}"' for f in fields)
    return (BASE + f'  |> filter(fn: (r) => r._measurement == "{meas}" and r.panel_id == "${{panel}}")\n'
            f'  |> filter(fn: (r) => {cond})\n')

def series_q(meas, fields, fn="mean"):
    return (flt(meas, fields)
            + f'  |> aggregateWindow(every: v.windowPeriod, fn: {fn}, createEmpty: false)\n'
            + '  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")\n'
            + '  |> drop(columns: ["_start", "_stop", "_measurement", "panel_id"])')

def last_q(meas, fields):
    return (flt(meas, fields)
            + '  |> group(columns: ["_field"])\n  |> sort(columns: ["_time"])\n  |> last()\n'
            + '  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")\n'
            + '  |> group()\n  |> keep(columns: ' + json.dumps(fields) + ')')

def daily_hist_q(fields):
    return (flt("pv_daily", fields)
            + '  |> group(columns: ["_field"])\n'
            + '  |> aggregateWindow(every: 1d, fn: last, createEmpty: false, timeSrc: "_start")\n'
            + '  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")\n'
            + '  |> keep(columns: ' + json.dumps(["_time"] + fields) + ')')

def target(q):
    return [{"refId": "A", "datasource": DS, "query": q}]

def rename(name, display, color=None, extra=None):
    props = [{"id": "displayName", "value": display}]
    if color:
        props.append({"id": "color", "value": {"mode": "fixed", "fixedColor": color}})
    props += extra or []
    return {"matcher": {"id": "byName", "options": name}, "properties": props}

STATUS_MAP = [{"type": "value", "options": {
    "NORMAL": {"text": "✔ NORMAL", "color": GOOD, "index": 0},
    "WARNING": {"text": "⚠ WARNING", "color": WARN, "index": 1},
    "FAULT": {"text": "✖ FAULT", "color": CRIT, "index": 2},
    "LOW IRRADIANCE": {"text": "☾ LOW IRRADIANCE", "color": GREY, "index": 3},
    "SOILING": {"text": "Soiling", "color": SERIOUS, "index": 4},
    "SHADING": {"text": "Shading", "color": SERIOUS, "index": 5},
    "NONE": {"text": "None", "color": GREY, "index": 6},
}}]

panels = []
pid = [0]

HEADER_H = 5


def add(p, x, y, w, h, offset=HEADER_H):
    pid[0] += 1
    p.update({"id": pid[0], "gridPos": {"x": x, "y": y + offset, "w": w, "h": h}})
    if p.get("type") != "text":
        p["datasource"] = DS
    panels.append(p)

def stat(title, q, unit="none", decimals=1, color=None, thresholds=None, mappings=None,
         text_mode="value", overrides=None, desc=""):
    defaults = {"unit": unit, "decimals": decimals, "mappings": mappings or [],
                "thresholds": thresholds or {"mode": "absolute", "steps": [{"color": color or BLUE, "value": None}]},
                "color": {"mode": "thresholds"}}
    return {"type": "stat", "title": title, "description": desc, "targets": target(q),
            "fieldConfig": {"defaults": defaults, "overrides": overrides or []},
            "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "/.*/", "values": False},
                        "colorMode": "background" if mappings else "value", "graphMode": "none",
                        "textMode": text_mode, "justifyMode": "center", "orientation": "auto"}}

def ts(title, q, unit, overrides, thresholds=None, bars=False, desc="", min0=True):
    custom = {"lineWidth": 2, "fillOpacity": 0, "showPoints": "never", "spanNulls": False,
              "drawStyle": "bars" if bars else "line", "axisSoftMin": 0 if min0 else None}
    if bars:
        custom.update({"fillOpacity": 80, "lineWidth": 1, "barAlignment": 0})
    if thresholds:
        custom["thresholdsStyle"] = {"mode": "dashed"}
    defaults = {"unit": unit, "custom": custom, "color": {"mode": "palette-classic"}}
    if thresholds:
        defaults["thresholds"] = thresholds
    return {"type": "timeseries", "title": title, "description": desc, "targets": target(q),
            "fieldConfig": {"defaults": defaults, "overrides": overrides},
            "options": {"legend": {"displayMode": "list", "placement": "bottom", "showLegend": True},
                        "tooltip": {"mode": "multi", "sort": "none"}}}

# ---- Header: logo + title
HEADER_HTML = """
<div style="display:flex;align-items:center;gap:24px;height:100%;padding:0 8px;">
  <img src="/public/img/tayf_logo.png" alt="TAYF logo" style="height:120px;width:auto;" />
  <div>
    <div style="font-size:28px;font-weight:600;color:#191919;line-height:1.2;">
      Solar PV Panel Performance Digital Twin
    </div>
    <div style="font-size:15px;color:#666666;margin-top:6px;">
      Single-diode model (pvlib) &middot; measured vs expected power &middot;
      soiling / shading detection &middot; daily energy yield and performance ratio
    </div>
  </div>
</div>
"""
add({"type": "text", "title": "", "transparent": True,
     "options": {"mode": "html", "content": HEADER_HTML}}, 0, 0, 24, HEADER_H, offset=0)

# ---- Row 1: live status tiles
add(stat("Status", last_q("pv_twin", ["status"]), mappings=STATUS_MAP,
         desc="Twin status: NORMAL, WARNING (deviation above threshold, not persistent yet), FAULT, LOW IRRADIANCE"), 0, 0, 5, 4)
add(stat("Fault type", last_q("pv_twin", ["fault_type"]), mappings=STATUS_MAP,
         thresholds={"mode": "absolute", "steps": [{"color": GREY, "value": None}]},
         desc="SHADING = sudden drop, SOILING = gradual / uniform loss"), 5, 0, 4, 4)
add(stat("Measured power", last_q("pv_twin", ["p_measured_w"]), unit="watt", color=BLUE), 9, 0, 4, 4)
add(stat("Expected power", last_q("pv_twin", ["p_expected_w"]), unit="watt", color=ORANGE,
         desc="Single-diode model at the measured voltage"), 13, 0, 4, 4)
add(stat("Deviation (last valid)", last_q("pv_twin", ["deviation_avg_pct"]), unit="percent",
         thresholds={"mode": "absolute", "steps": [{"color": GOOD, "value": None}, {"color": CRIT, "value": 15}]},
         desc="Alarm threshold 15 %"), 17, 0, 4, 4)
add(stat("Irradiance", last_q("pv_twin", ["irradiance_w_m2"]), unit="W/m²", decimals=0, color=YELLOW), 21, 0, 3, 4)

# ---- Row 2: power curve + today's energy
add(ts("Measured vs expected power",
       series_q("pv_twin", ["p_measured_w", "p_expected_w", "p_mpp_w"]), "watt",
       [rename("p_measured_w", "Measured", BLUE),
        rename("p_expected_w", "Expected (model @ measured V)", ORANGE),
        rename("p_mpp_w", "Expected at MPP", INK_2,
               [{"id": "custom.lineStyle", "value": {"fill": "dash", "dash": [8, 6]}},
                {"id": "custom.lineWidth", "value": 1}])]), 0, 4, 16, 10)

add(stat("Today's energy", last_q("pv_daily", ["energy_measured_wh", "energy_expected_wh"]),
         unit="suffix: Wh", decimals=0, color=BLUE, text_mode="value_and_name",
         overrides=[rename("energy_measured_wh", "Measured", BLUE),
                    rename("energy_expected_wh", "Expected (MPP)", ORANGE)]), 16, 4, 8, 5)

pr = stat("Performance ratio (today)", last_q("pv_daily", ["performance_ratio_pct"]), unit="percent",
          thresholds={"mode": "absolute", "steps": [{"color": CRIT, "value": None},
                                                    {"color": WARN, "value": 60},
                                                    {"color": GOOD, "value": 75}]},
          desc="PR = final yield / reference yield (IEC 61724)")
pr["type"] = "gauge"
pr["fieldConfig"]["defaults"].update({"min": 0, "max": 100})
pr["options"] = {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "/.*/", "values": False},
                 "showThresholdMarkers": True, "showThresholdLabels": False}
add(pr, 16, 9, 8, 5)

# ---- Row 3: deviation + alarms
add(ts("Power deviation vs alarm threshold",
       series_q("pv_twin", ["deviation_pct", "deviation_avg_pct"]), "percent",
       [rename("deviation_pct", "Deviation", INK_2, [{"id": "custom.lineWidth", "value": 1}]),
        rename("deviation_avg_pct", "Smoothed deviation", BLUE)],
       thresholds={"mode": "absolute", "steps": [{"color": "transparent", "value": None},
                                                 {"color": CRIT, "value": 15}]},
       desc="Dashed red line: alarm threshold (15 %)", min0=False), 0, 14, 16, 8)

alarm_q = (BASE + '  |> filter(fn: (r) => r._measurement == "pv_alarm" and r.panel_id == "${panel}")\n'
           '  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")\n'
           '  |> group()\n'
           '  |> keep(columns: ["_time", "status", "fault_type", "deviation_avg_pct"])\n'
           '  |> sort(columns: ["_time"], desc: true)')
add({"type": "table", "title": "Alarm events", "targets": target(alarm_q),
     "fieldConfig": {"defaults": {"mappings": STATUS_MAP, "custom": {"align": "auto"}},
                     "overrides": [rename("_time", "Time", None, [{"id": "custom.width", "value": 170}]),
                                   rename("status", "Status", None,
                                          [{"id": "custom.cellOptions", "value": {"type": "color-text"}}]),
                                   rename("fault_type", "Type"),
                                   rename("deviation_avg_pct", "Deviation %", None,
                                          [{"id": "decimals", "value": 1}])]},
     "transformations": [{"id": "organize", "options": {"indexByName": {
         "_time": 0, "status": 1, "fault_type": 2, "deviation_avg_pct": 3}}}],
     "options": {"showHeader": True, "cellHeight": "sm"}}, 16, 14, 8, 8)

# ---- Row 4: status timeline
status_q = flt("pv_twin", ["status"]) + '  |> keep(columns: ["_time", "_value"])'
add({"type": "state-timeline", "title": "Status timeline", "targets": target(status_q),
     "fieldConfig": {"defaults": {"mappings": STATUS_MAP, "color": {"mode": "thresholds"},
                                  "thresholds": {"mode": "absolute", "steps": [{"color": GREY, "value": None}]},
                                  "custom": {"fillOpacity": 80, "lineWidth": 0}},
                     "overrides": [rename("_value", "Status")]},
     "options": {"showValue": "never", "mergeValues": True, "rowHeight": 0.8,
                 "legend": {"showLegend": True, "displayMode": "list", "placement": "bottom"}}}, 0, 22, 24, 4)

# ---- Row 5: model inputs (separate charts: different units, no dual axis)
add(ts("Irradiance", series_q("pv_twin", ["irradiance_w_m2"]), "W/m²",
       [rename("irradiance_w_m2", "Irradiance", YELLOW)]), 0, 26, 12, 7)
add(ts("Panel temperature", series_q("pv_twin", ["t_back_c", "t_cell_c"]), "celsius",
       [rename("t_back_c", "Back of module (DS18B20)", BLUE),
        rename("t_cell_c", "Cell (estimated)", ORANGE)], min0=False), 12, 26, 12, 7)

# ---- Row 6: history (last 7 days)
h1 = ts("Daily energy yield (last 7 days)", daily_hist_q(["energy_measured_wh", "energy_expected_wh"]), "watth",
        [rename("energy_measured_wh", "Measured", BLUE), rename("energy_expected_wh", "Expected (MPP)", ORANGE)],
        bars=True)
h1["timeFrom"] = "7d"
add(h1, 0, 33, 12, 7)
h2 = ts("Daily performance ratio (last 7 days)", daily_hist_q(["performance_ratio_pct"]), "percent",
        [rename("performance_ratio_pct", "Performance ratio", BLUE)], bars=True)
h2["timeFrom"] = "7d"
h2["fieldConfig"]["defaults"].update({"min": 0, "max": 100})
add(h2, 12, 33, 12, 7)

dashboard = {
    "uid": "pv-digital-twin",
    "title": "Solar PV Digital Twin",
    "tags": ["pv", "digital-twin"],
    "timezone": "browser",
    "schemaVersion": 39,
    "version": 1,
    "editable": True,
    "refresh": "5s",
    "time": {"from": "now/d", "to": "now/d"},
    "templating": {"list": [{
        "name": "panel", "label": "Panel", "type": "query", "datasource": DS,
        "query": 'import "influxdata/influxdb/schema"\nschema.tagValues(bucket: "pv", tag: "panel_id", start: -30d)',
        "refresh": 2, "current": {"text": "panel1", "value": "panel1"}, "includeAll": False}]},
    "annotations": {"list": []},
    "panels": panels,
}
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(dashboard, f, indent=2, ensure_ascii=False)
print("panels:", len(panels))
