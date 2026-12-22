import { useState } from "react";
import { motion } from "framer-motion";
import { Activity, ArrowRight, CircleAlert, Columns3, Copy, Database, Hash, Layers3, ScanLine, Type, CalendarDays } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { number, pretty, type Dataset, type Profile } from "./api";
import { Button, Empty, Panel, Tag } from "./ui";

const weight = {Completeness: 45, Uniqueness: 30, Validity: 25} as Record<string, number>;

export function Score({profile}: {profile: Profile}) {
  const score = profile.score;
  return <Panel title="Dataset health" description="Weighted score across three dimensions." className="health-panel">
    <div className="ring-wrap">
      <svg className="health-ring" viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="52" className="ring-track"/><motion.circle cx="60" cy="60" r="52" className="ring-progress" pathLength="1" strokeDasharray="1" initial={{strokeDashoffset: 1}} animate={{strokeDashoffset: 1 - score / 100}} transition={{duration: .8, ease: "easeOut"}} transform="rotate(-90 60 60)"/></svg>
      <div className="ring-label"><strong>{score.toFixed(1)}</strong><span>out of 100</span></div>
    </div>
    <div className="score-parts">{Object.entries(profile.parts).map(([part, amount]) => <div key={part} className="score-part"><span><i/>{part}<small>{weight[part]}%</small></span><strong>{amount.toFixed(1)}%</strong></div>)}</div>
  </Panel>;
}

export function Overview({data, open, filter}: {data: Dataset; open: (page: "Data Explorer" | "Anomaly Detection") => void; filter: (issue: string) => void}) {
  const p = data.profile;
  const [feature, setFeature] = useState("");
  const selected = p.columns.find(c => c.name === feature) ?? p.columns.find(c => c.distribution.length && c.name === "order_value") ?? p.columns.find(c => c.type === "Number" && c.distribution.length) ?? p.columns[0];
  const flagged = data.detection.models.isolation?.count;
  const metrics = [
    { label:"Records", value:number(p.rows), icon:Database, foot:`${p.columns.length} columns in dataset`, tone:"green", click:() => filter("all") },
    { label:"Missing values", value:number(p.missing), icon:ScanLine, foot:`${(p.missing / (p.rows * p.columns.length) * 100).toFixed(1)}% of all cells`, tone:"amber", click:() => filter("missing") },
    { label:"Duplicate rows", value:number(p.duplicates), icon:Copy, foot:`${(p.duplicates / p.rows * 100).toFixed(1)}% of records`, tone:"violet", click:() => filter("duplicates") },
    { label:"Flagged anomalies", value:flagged === undefined ? "—" : number(flagged), icon:Activity, foot:"Isolation Forest", tone:"rose", click:() => open("Anomaly Detection") },
  ];
  return <>
    <div className="metric-grid">{metrics.map(({label,value,icon:Icon,foot,tone,click}) => <button key={label} className="metric panel" onClick={click}><span className="metric-top"><span className={"metric-icon " + tone}><Icon size={17}/></span><ArrowRight size={15} className="metric-arrow"/></span><span className="metric-label">{label}</span><strong>{value}</strong><span className="muted metric-foot">{foot}</span></button>)}</div>
    <div className="overview-grid">
      <Score profile={p}/>
      <Panel title="Feature distribution" description={selected?.type === "Number" ? "Value frequencies, with extreme tails grouped when needed." : "Most frequent values in the selected column."} action={<select className="select compact" aria-label="Distribution column" value={selected?.name} onChange={e => setFeature(e.target.value)}>{p.columns.map(c => <option key={c.name} value={c.name}>{pretty(c.name)}</option>)}</select>}>
        {selected?.distribution.length ? <div className="distribution">
          <div className="chart-summary"><span className="chart-dot"/>{pretty(selected.name)}<span className="muted">·</span><span className="muted">{number(selected.unique)} distinct values</span></div>
          <div className="chart" role="img" aria-label={`Distribution for ${selected.name}`}><ResponsiveContainer width="100%" height={205} minWidth={0}><BarChart data={selected.distribution} margin={{top:9,right:7,left:-20,bottom:3}}><CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="4 4"/><XAxis dataKey="label" tickLine={false} axisLine={false} tick={{fill:"var(--muted)",fontSize:11}} minTickGap={18}/><YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{fill:"var(--muted)",fontSize:11}}/><Tooltip cursor={{fill:"var(--hover)"}} labelFormatter={(_, items) => {const bin = items[0]?.payload; return bin?.end ? bin.label + " – " + bin.end : bin?.label;}}/><Bar isAnimationActive={false} dataKey="count" name="Records" fill="var(--chart)" radius={[5,5,0,0]} maxBarSize={44}/></BarChart></ResponsiveContainer></div>
        </div> : <Empty title="No distribution available">Choose a column with valid values.</Empty>}
      </Panel>
    </div>
    <Panel title="Column quality" description="Inferred types and validation across your dataset." action={<Button variant="outline" size="sm" onClick={() => open("Data Explorer")}><Columns3 size={15}/> Explore data <ArrowRight size={14}/></Button>}>
      <div className="table-wrap"><table><thead><tr><th>Column</th><th>Data type</th><th>Distinct</th><th>Missing</th><th>Invalid</th><th>Completeness</th></tr></thead><tbody>{p.columns.map(c => {
        const Icon = c.type === "Number" ? Hash : c.type === "Date" ? CalendarDays : Type;
        const complete = (1 - c.missing / p.rows) * 100;
        return <tr key={c.name}><th><span className="inline"><Icon size={15} className="muted"/>{c.name}</span></th><td><Tag>{c.type}</Tag></td><td>{number(c.unique)}</td><td>{c.missing ? <Tag tone="amber">{number(c.missing)}</Tag> : "0"}</td><td>{c.invalid ? <Tag tone="rose"><CircleAlert size={12}/>{number(c.invalid)}</Tag> : "0"}</td><td><div className="completeness"><span><i style={{width: complete + "%"}}/></span><small>{complete.toFixed(0)}%</small></div></td></tr>;
      })}</tbody></table></div>
    </Panel>
  </>;
}

export function Comparison({before, after}: {before: Profile; after: Profile}) {
  return <div className="table-wrap"><table><thead><tr><th>Quality metric</th><th>Before</th><th>After</th><th>Change</th></tr></thead><tbody>
    {([["score","Health score"],["rows","Records"],["missing","Missing values"],["duplicates","Duplicate rows"],["invalid","Invalid formats"]] as const).map(([key, label]) => {
      const change = Math.round((after[key] - before[key])*10)/10;
      return <tr key={key}><th><span className="inline"><Layers3 size={14} className="muted"/>{label}</span></th><td>{number(before[key])}</td><td>{number(after[key])}</td><td><Tag tone={change === 0 || key === "rows" ? "neutral" : (key === "score" ? change > 0 : change < 0) ? "green" : "amber"}>{change > 0 ? "+" : ""}{change}</Tag></td></tr>;
    })}
  </tbody></table></div>;
}
