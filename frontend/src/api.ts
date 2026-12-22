export type Cell = string | number | boolean | null;
export type Row = { id: number; values: Cell[] };
export type Kind = "Number" | "Date" | "Email" | "Boolean" | "Text";
export type Action = { kind: "impute" | "convert" | "deduplicate" | "remove"; column?: string; target?: Kind; ids?: number[] };
export type Column = { name: string; type: Kind; missing: number; invalid: number; unique: number; median: number | null; min: number | null; max: number | null; distribution: {label: string; count: number; end?: string}[] };
export type Profile = { rows: number; columns: Column[]; missing: number; invalid: number; duplicates: number; score: number; parts: Record<string, number>; recommendations: Action[] };
export type Model = "isolation" | "lof";
export type Flag = { id: number; score: number; reasons: { feature: string; detail: string }[] };
export type Point = { id: number; isolation: number; lof: number; isolationFlag: boolean; lofFlag: boolean };
export type Detection = { models: Partial<Record<Model, { count: number; rows: Flag[] }>>; overlap: number; points: Point[]; features: string[]; reason: string | null };
export type Dataset = { id: string; name: string; profile: Profile; baseline: Profile; detection: Detection; revision: number; canUndo: boolean; sensitivity: number; sample: boolean };
export type Preview = { token: string; before: Profile; after: Profile; removedCount: number; removedIds: number[]; changedCount: number; changes: {id: number; column: string; before: Cell; after: Cell}[] };
export const number = (n: number) => n.toLocaleString("en-US");
export const pretty = (s: string) => s.replaceAll("_", " ");
export const modelNames = { isolation: "Isolation Forest", lof: "Local Outlier Factor" };
export const kinds: Kind[] = ["Number", "Date", "Email", "Boolean", "Text"];

export async function api<T>(path: string, options: RequestInit = {}, id?: string): Promise<T> {
  const headers = new Headers(options.headers);
  if (id) headers.set("X-Dataset", id);
  const response = await fetch("/api" + path, { ...options, headers });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const error = new Error(typeof body.detail === "string" ? body.detail : `Request failed (${response.status}).`);
    error.name = String(response.status);
    throw error;
  }
  return response.json();
}

export const json = (body: unknown): RequestInit => ({
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

export function upload(file: File, id: string | undefined, progress: (n: number) => void): Promise<Dataset> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("POST", "/api/datasets?" + new URLSearchParams({filename: file.name}));
    if (id) request.setRequestHeader("X-Dataset", id);
    request.setRequestHeader("Content-Type", "application/octet-stream");
    request.timeout = 120_000;
    request.upload.onprogress = e => { if (e.lengthComputable) progress(e.loaded / e.total); };
    request.responseType = "json";
    request.onload = () => {
      if (request.status === 201) resolve(request.response);
      else reject(new Error(typeof request.response?.detail === "string" ? request.response.detail : "Upload failed."));
    };
    request.onerror = () => reject(new Error("Could not reach the DataMedic API."));
    request.ontimeout = () => reject(new Error("The upload timed out."));
    request.send(file);
  });
}

export async function download(kind: "csv" | "xlsx" | "html", id: string) {
  const response = await fetch("/api/export/" + kind, {headers: {"X-Dataset": id}});
  if (!response.ok) throw new Error(response.status === 404 ? "The dataset has expired. Load it again before exporting." : "Export failed.");
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = kind === "html" ? "datamedic-report.html" : "datamedic-cleaned." + kind;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
