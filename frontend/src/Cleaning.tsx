import { useState } from "react";
import { Check, CircleAlert, Eye, FileDown, FileSpreadsheet, FileText, ListPlus, RotateCcw, Undo2, X } from "lucide-react";
import { kinds, number, type Action, type Dataset, type Kind, type Preview } from "./api";
import { Comparison } from "./Overview";
import { Button, Empty, Panel, Tag } from "./ui";

function description(action: Action) {
  if (action.kind === "deduplicate") return "Remove duplicate rows";
  if (action.kind === "remove") return `Remove ${action.ids?.length ?? 0} selected anomalies`;
  if (action.kind === "convert") return `Convert ${action.column} to ${action.target}`;
  return `Fill missing values in ${action.column}`;
}
function rationale(action: Action) {
  if (action.kind === "deduplicate") return "Keep the first occurrence of each identical record.";
  if (action.kind === "remove") return "Remove the selected row IDs after explicit approval.";
  if (action.kind === "convert") return "Normalize values to the selected type. Invalid values become missing.";
  return "Use the median for numbers and the most frequent valid value for other types.";
}

export function Cleaning({data, plan, setPlan, preview, busy, request, apply, restore}: {
  data: Dataset; plan: Action[]; setPlan: (a: Action[]) => void; preview: Preview | null; busy: boolean;
  request: () => void; apply: (approved: boolean) => void; restore: (op: "undo" | "reset") => void;
}) {
  const [column, setColumn] = useState(data.profile.columns[0].name);
  const [target, setTarget] = useState<Kind>("Number");
  const [approval, setApproval] = useState("");
  const removal = plan.some(a => a.kind === "remove");
  const contains = (action: Action) => plan.some(item => JSON.stringify(item) === JSON.stringify(action));
  const proposed: Action = {kind:"convert",column,target};
  const recommendations = data.profile.recommendations;
  return <>
    <div className="clean-grid">
      <Panel title="Recommendations" description="Build a cleaning plan from your column profile.">
        {recommendations.length ? <div className="list">{recommendations.map((a,i) => <div className="list-row" key={i}><div><strong>{description(a)}</strong><p>{rationale(a)}</p></div><Button variant="outline" size="sm" disabled={busy || contains(a) || plan.length >= 60} onClick={() => setPlan([...plan,a])}>{contains(a) ? <Check size={14}/> : <ListPlus size={14}/>} {contains(a) ? "Added" : "Add"}</Button></div>)}</div> : <Empty title="No cleaning recommendations"/>}
        <div className="custom-action"><strong>Choose a column type</strong><div className="toolbar"><select className="select" aria-label="Column to convert" value={column} onChange={e=>setColumn(e.target.value)}>{data.profile.columns.map(c => <option key={c.name}>{c.name}</option>)}</select><select className="select" aria-label="Target type" value={target} onChange={e => setTarget(e.target.value as Kind)}>{kinds.map(k => <option key={k}>{k}</option>)}</select><Button size="sm" disabled={busy || contains(proposed) || plan.length >= 60} variant="outline" onClick={() => setPlan([...plan,proposed])}>Add conversion</Button></div></div>
      </Panel>
      <Panel title="Cleaning plan" description="Actions run in the order shown." action={<Tag>{plan.length} actions</Tag>}>
        {plan.length ? <div className="list">{plan.map((a,i) => <div className="list-row" key={i}><div><strong>{description(a)}</strong><p>{rationale(a)}</p></div><Button variant="ghost" size="icon" disabled={busy} aria-label={`Remove action ${i+1}`} onClick={() => setPlan(plan.filter((_,k) => k !== i))}><X size={16}/></Button></div>)}</div> : <Empty title="Your plan is empty">Add a recommendation or select flagged records in Anomaly Detection.</Empty>}
        <div className="toolbar"><Button disabled={!plan.length || busy} onClick={request}><Eye size={16}/> Preview changes</Button><Button disabled={!data.canUndo || busy} variant="outline" onClick={() => restore("undo")}><Undo2 size={16}/> Undo</Button><Button disabled={data.revision === 0 || busy} variant="outline" onClick={() => restore("reset")}><RotateCcw size={15}/> Reset data</Button></div>
      </Panel>
    </div>
    {preview && <Panel title="Change preview" description={`${number(preview.changedCount)} changed cells · ${number(preview.removedCount)} removed rows`} action={<Button disabled={busy || (removal && approval !== preview.token)} onClick={() => apply(approval === preview.token)}><Check size={16}/> Apply changes</Button>}>
      <Comparison before={preview.before} after={preview.after}/>
      {removal && <label className="notice approval"><CircleAlert size={17}/><input type="checkbox" checked={approval === preview.token} onChange={e => setApproval(e.target.checked ? preview.token : "")}/> I approve removing the selected flagged records.</label>}
      {!!preview.removedIds.length && <div className="notice"><strong>Removed row IDs{preview.removedCount > 30 ? " (first 30)" : ""}</strong><span>{preview.removedIds.map(id => "#" + id).join(", ")}</span></div>}
      {!!preview.changes.length && <div className="table-wrap"><table><caption>Changed cells{preview.changedCount > 30 ? " (first 30)" : ""}</caption><thead><tr><th>Row</th><th>Column</th><th>Original value</th><th>Proposed value</th></tr></thead><tbody>{preview.changes.map((c,i) => <tr key={i}><th>#{c.id}</th><td>{c.column}</td><td>{c.before == null ? "Missing" : String(c.before)}</td><td>{c.after == null ? "Missing" : String(c.after)}</td></tr>)}</tbody></table></div>}
    </Panel>}
  </>;
}

export function Reports({data, busy, save}: {data: Dataset; busy: boolean; save: (kind: "csv"|"xlsx"|"html") => void}) {
  return <>
    <Panel title="Before and after" description="Compare the original upload with the current dataset."><Comparison before={data.baseline} after={data.profile}/></Panel>
    <Panel title="Downloads" description="Export the current version or save a standalone quality report."><div className="list">
      {([{kind:"csv",label:"Cleaned dataset · CSV",description:"UTF-8 comma-separated data.",icon:FileDown},{kind:"xlsx",label:"Cleaned dataset · XLSX",description:"Excel workbook with one data sheet.",icon:FileSpreadsheet},{kind:"html",label:"Quality report · HTML",description:"Quality scores, column profiles, and anomaly explanations.",icon:FileText}] as const).map(({kind,label,description,icon:Icon}) => <div className="list-row" key={kind}><div className="report-item"><span className="metric-icon green"><Icon size={18}/></span><div><strong>{label}</strong><p>{description}</p></div></div><Button variant="outline" disabled={busy} onClick={() => save(kind)}><FileDown size={15}/> Download</Button></div>)}
    </div></Panel>
    <Panel title="Health score methodology"><div className="method"><p><strong>Completeness · 45%</strong> Populated cells divided by all cells.</p><p><strong>Uniqueness · 30%</strong> Nonduplicate records divided by all records.</p><p><strong>Validity · 25%</strong> Populated cells that match the expected format divided by populated cells. With no populated cells, this dimension is 100%.</p><p>Each dimension is expressed as a percentage. Potential anomalies are reported separately.</p></div></Panel>
  </>;
}
