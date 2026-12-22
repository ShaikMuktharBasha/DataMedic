import { useEffect, useState } from "react";
import { ArrowDown, ArrowDownUp, ArrowUp, ChevronLeft, ChevronRight, Search } from "lucide-react";
import { api, number, type Dataset, type Row } from "./api";
import { Busy, Button, Empty, Panel, Tag } from "./ui";

export function Explorer({data, initialIssue}: {data: Dataset; initialIssue: string}) {
  const [query, setQuery] = useState("");
  const [issue, setIssue] = useState(initialIssue);
  const [column, setColumn] = useState("");
  const [term, setTerm] = useState("");
  const [sort, setSort] = useState("");
  const [desc, setDesc] = useState(false);
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(20);
  const [result, setResult] = useState<{total: number; rows: Row[]}>({total: 0, rows: []});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      setLoading(true);
      setError("");
      const params = new URLSearchParams({q: query, issue, column, value: term, sort, direction: desc ? "desc" : "asc", page: String(page), size: String(size)});
      api<typeof result>("/rows?" + params, {signal: controller.signal}, data.id)
        .then(answer => { if (!controller.signal.aborted) setResult(answer); })
        .catch(e => { if (!controller.signal.aborted) setError(e.message); })
        .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    }, 180);
    return () => {window.clearTimeout(timer); controller.abort();};
  }, [data.id, data.revision, data.sensitivity, query, issue, column, term, sort, desc, page, size]);
  const pages = Math.max(1, Math.ceil(result.total / size));
  return <Panel title="Records" description="Search across all columns or narrow the results with filters.">
    <div className="toolbar">
      <label className="search"><Search size={16}/><input aria-label="Search records" placeholder="Search records…" value={query} onChange={e => {setQuery(e.target.value);setPage(1);}} maxLength={250}/></label>
      <select className="select" aria-label="Quality filter" value={issue} onChange={e => {setIssue(e.target.value);setPage(1);}}><option value="all">All records</option><option value="missing">Missing values</option><option value="duplicates">Duplicates</option><option value="invalid">Invalid formats</option><option value="isolation">Isolation Forest flags</option><option value="lof">Local Outlier Factor flags</option></select>
      <select className="select" aria-label="Filter column" value={column} onChange={e => {setColumn(e.target.value);setTerm("");setPage(1);}}><option value="">Any column</option>{data.profile.columns.map(c => <option key={c.name}>{c.name}</option>)}</select>
      {column && <input className="input" aria-label="Column contains" placeholder="Column contains…" value={term} onChange={e => {setTerm(e.target.value);setPage(1);}}/>}
    </div>
    {error ? <Empty title="Records unavailable">{error}</Empty> : loading ? <Busy label="Loading records…"/> : result.total === 0 ? <Empty title="No matching records">Adjust the search or filters.</Empty> :
      <div className="table-wrap"><table><thead><tr><th scope="col">Row</th>{data.profile.columns.map(c => {
        const Icon = sort === c.name ? desc ? ArrowDown : ArrowUp : ArrowDownUp;
        return <th key={c.name} scope="col" aria-sort={sort === c.name ? desc ? "descending" : "ascending" : "none"}><button className="sort" onClick={() => {setDesc(sort === c.name && !desc);setSort(c.name);setPage(1);}}>{c.name}<Icon size={13}/></button></th>;
      })}</tr></thead><tbody>{result.rows.map(r => <tr key={r.id}><th scope="row" className="mono muted">#{r.id}</th>{r.values.map((v, i) => <td key={i} className="data-cell" title={v == null ? undefined : String(v)}>{v == null ? <Tag tone="amber">Missing</Tag> : String(v)}</td>)}</tr>)}</tbody></table></div>}
    <div className="pagination"><span>{loading || error ? "—" : `${number(result.total ? (page-1)*size+1 : 0)}–${number(Math.min(page*size,result.total))} of ${number(result.total)} records`}</span><div><select aria-label="Rows per page" className="select compact" value={size} onChange={e => {setSize(Number(e.target.value));setPage(1);}}>{[10,20,50,100].map(n => <option key={n} value={n}>{n} / page</option>)}</select><Button variant="outline" size="icon" aria-label="Previous page" disabled={page === 1 || loading} onClick={() => setPage(page-1)}><ChevronLeft size={17}/></Button><Button variant="outline" size="icon" aria-label="Next page" disabled={page >= pages || loading} onClick={() => setPage(page+1)}><ChevronRight size={17}/></Button></div></div>
  </Panel>;
}
