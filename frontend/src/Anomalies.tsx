import { useState } from "react";
import { Activity, Play, Radar, ScanLine, Trash2 } from "lucide-react";
import { CartesianGrid, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";
import { modelNames, type Dataset, type Model } from "./api";
import { Button, Empty, Panel, Tag } from "./ui";

export function Anomalies({data, busy, run, review}: {data: Dataset; busy: boolean; run: (n: number) => void; review: (ids: number[]) => void}) {
  const [sensitivity, setSensitivity] = useState(data.sensitivity);
  const [model, setModel] = useState<Model>("isolation");
  const [selected, setSelected] = useState<number[]>([]);
  const [focus, setFocus] = useState<number | null>(null);
  const d = data.detection;
  const flags = d.models[model]?.rows ?? [];
  const flagKey = model === "isolation" ? "isolationFlag" : "lofFlag";
  const highlighted = flags.find(r => r.id === focus);
  const heatRows = flags.slice(0, 10);
  const features = [...new Set(heatRows.flatMap(r => r.reasons.map(x => x.feature)))].slice(0, 10);
  return <>
    <Panel title="Detection settings" description="Sensitivity sets the target share of flagged records. Higher values surface more candidates.">
      <div className="toolbar detect-toolbar"><label htmlFor="sensitivity"><strong>Sensitivity</strong> <Tag tone="green">{sensitivity}%</Tag></label><input id="sensitivity" type="range" min={1} max={20} step={1} value={sensitivity} onChange={e => setSensitivity(Number(e.target.value))}/><Button disabled={busy} onClick={() => {setSelected([]);setFocus(null);run(sensitivity);}}><Play size={16}/> Run detection</Button></div>
    </Panel>
    {d.reason ? <Panel><Empty title="Detection unavailable">{d.reason}</Empty></Panel> : <>
      <div className="model-grid">
        <Panel><div className="model-card"><span className="metric-icon green"><Radar size={18}/></span><div><p>Isolation Forest</p><strong>{d.models.isolation?.count ?? 0} flagged</strong></div></div></Panel>
        <Panel><div className="model-card"><span className="metric-icon violet"><ScanLine size={18}/></span><div><p>Local Outlier Factor</p><strong>{d.models.lof?.count ?? 0} flagged</strong></div></div></Panel>
        <Panel><div className="model-card"><span className="metric-icon amber"><Activity size={18}/></span><div><p>Shared flags</p><strong>{d.overlap} records</strong></div></div></Panel>
      </div>
      <Panel title="Anomaly scores" description="Both models score every row. The plot shows a sample plus every flagged record." action={<select className="select compact" aria-label="Highlight model" value={model} onChange={e => {setModel(e.target.value as Model);setSelected([]);setFocus(null);}}><option value="isolation">Isolation Forest</option><option value="lof">Local Outlier Factor</option></select>}>
        <div className="scatter" role="img" aria-label="Isolation Forest versus Local Outlier Factor scores"><ResponsiveContainer width="100%" height={300} minWidth={0}><ScatterChart margin={{top:12,right:24,bottom:24,left:12}}><CartesianGrid stroke="var(--border)" strokeDasharray="4 4"/><XAxis type="number" dataKey="isolation" name="Isolation Forest" domain={["auto","auto"]} tick={{fill:"var(--muted)",fontSize:11}} label={{value:"Isolation Forest score",position:"insideBottom",offset:-12,fill:"var(--muted)"}}/><YAxis type="number" dataKey="lof" name="Local Outlier Factor" domain={["auto","auto"]} tick={{fill:"var(--muted)",fontSize:11}}/><Tooltip cursor={{strokeDasharray:"3 3"}} content={({payload}) => {const p = payload?.[0]?.payload; return p ? <div className="plot-tip">Row #{p.id}<br/>Isolation Forest: {p.isolation}<br/>Local Outlier Factor: {p.lof}</div> : null;}}/><Scatter name="Other records" data={d.points.filter(p => !p[flagKey])} fill="var(--chart)" opacity={.49}/><Scatter name="Flagged records" data={d.points.filter(p => p[flagKey])} fill="var(--danger)" onClick={point => setFocus(point.id)}/></ScatterChart></ResponsiveContainer></div>
        {highlighted && <div className="notice"><strong>Row #{highlighted.id}</strong>{highlighted.reasons.map(r => <span key={r.feature}>{r.feature} · {r.detail}</span>)}</div>}
      </Panel>
      <Panel title="Feature deviation heatmap" description="For the top 10 flags, darker cells indicate higher-ranked deviations.">
        {features.length ? <div className="table-wrap"><table className="heatmap"><thead><tr><th>Record</th>{features.map(f => <th key={f}>{f}</th>)}</tr></thead><tbody>{heatRows.map(r => <tr key={r.id}><th>#{r.id}</th>{features.map(f => {
          const rank = r.reasons.findIndex(x => x.feature === f);
          return <td key={f} style={{background: rank < 0 ? undefined : `color-mix(in srgb, var(--chart) ${64-rank*20}%, var(--surface))`}} title={r.reasons[rank]?.detail}>{rank < 0 ? "—" : rank + 1}</td>;
        })}</tr>)}</tbody></table></div> : <Empty title="No feature deviations to chart"/>}
      </Panel>
      <Panel title={modelNames[model] + " flags"} description="Review the strongest deviations and select records for an optional removal preview." action={<Button variant="outline" disabled={!selected.length || busy} onClick={() => review(selected)}><Trash2 size={15}/> Review removal{selected.length > 0 && ` (${selected.length})`}</Button>}>
        {flags.length ? <div className="table-wrap"><table><thead><tr><th>Select</th><th>Row</th><th>Model score</th><th>Feature-level explanation</th></tr></thead><tbody>{flags.map(row => <tr key={row.id}><td><input type="checkbox" aria-label={`Select row ${row.id}`} checked={selected.includes(row.id)} onChange={e => setSelected(e.target.checked ? [...selected,row.id] : selected.filter(id => id !== row.id))}/></td><th>#{row.id}</th><td>{row.score.toFixed(4)}</td><td>{row.reasons.map(r => <div className="reason" key={r.feature}><strong>{r.feature}</strong> · {r.detail}</div>)}{!row.reasons.length && "No individual deviation available."}</td></tr>)}</tbody></table></div> : <Empty title="No flags for this model"/>}
      </Panel>
    </>}
  </>;
}
