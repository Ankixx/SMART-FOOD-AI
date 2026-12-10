import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useAuth } from "./authContext.js";
import { readCsrfCookie } from "./api.js";
import { ResultChart } from "./Governance.jsx";

const root = "/admin/support/";
const statuses = ["Submitted", "Under review", "Additional information required", "Resolved", "Rejected"];
const sections = { complaints: "Complaints", reports: "Reports", notifications: "Notification history", analytics: "Complaint analytics" };
const groups = {status:"Complaint status", category:"Complaint categories", submissions:"Submissions by day",
  resolutions:"Resolutions by day", reports:"Reports by day", notifications:"Notification readership", workload:"Pending cases by reviewer"};

function useRecord(path, version = 0) {
  const { request } = useAuth();
  const [result,setResult] = useState({});
  useEffect(() => {
    let active = true;
    request(root + path).then(data => { if(active) setResult({path,version,data}); })
      .catch(error => { if(active) setResult({path,version,error:error.message}); });
    return () => { active = false; };
  },[request,path,version]);
  return result.path === path && result.version === version ? result : {};
}

function Feedback({result}) {
  return result.error ? <p role="alert">{result.error}</p> : !result.data ? <p role="status">Loading…</p> : null;
}

function Metrics({data}) {
  return <><div className="panel"><dl>{Object.entries({total:"Total complaints",pending:"Pending",under_review:"Under review",resolved:"Resolved",
    average_resolution_hours:"Mean hours to resolution"}).map(([key,label])=><div key={key}><dt>{label}</dt><dd>{data[key] == null ? "No timed resolutions" : Number(data[key].toFixed(2))}</dd></div>)}</dl></div>
    {Object.entries(groups).map(([key,title])=><section className="panel" key={key}><h2>{title}</h2>
      {Object.values(data[key]).some(Boolean) ? <ResultChart chart={{title, unit:"Records", rows:Object.entries(data[key]).map(([label,value])=>({label,value}))}}/>
      : <p>No records in this period.</p>}</section>)}</>;
}

export function SupportList({mode}) {
  const [filters,setFilters] = useState({});
  const [offset,setOffset] = useState(0);
  function filter(key,value) { setFilters({...filters,[key]:value}); setOffset(0); }
  const query = new URLSearchParams(Object.entries(filters).filter(([,value])=>value));
  if(mode !== "analytics") { query.set("limit","25"); query.set("offset",offset); }
  const result = useRecord(mode+"?"+query);
  const data = result.data;
  return <section className="content-page"><h1>{sections[mode]}</h1><div className="panel">
    {["reports","complaints"].includes(mode) && <label>Search <input type="search" value={filters.q || ""} onChange={e=>filter("q",e.target.value)}/></label>}
    {mode==="complaints" && <><label>Status <select onChange={e=>filter("status",e.target.value)}><option value="">All statuses</option>{statuses.map(s=><option key={s}>{s}</option>)}</select></label>
    <label>Category <input onChange={e=>filter("category",e.target.value)}/></label></>}
    {mode==="notifications" && <label>Read status <select onChange={e=>filter("is_read",e.target.value)}><option value="">All</option><option value="true">Read</option><option value="false">Unread</option></select></label>}
    {["reports","analytics"].includes(mode) && ["start","end"].map(k=><label key={k}>{k==="start"?"From":"Through"} <input type="date" onChange={e=>filter(k,e.target.value)}/></label>)}</div>
    <Feedback result={result}/>{data && (mode==="analytics" ? <Metrics data={data}/> : <div className="panel">
      {!data.items.length && <p>No matching records.</p>}
      {data.items.map(r=><article key={r.id}><p>{mode==="notifications" ? <strong>{r.category} · {r.is_read?"Read":"Unread"}</strong> :
        <Link to={"/"+mode+"/"+r.id}>{r.ticket || r.code} · {r.product || "Product unavailable"}</Link>}
        {" "}{r.status} · {new Date(r.created).toLocaleString()}</p></article>)}
      <div className="pagination"><span>{data.total} records</span><button disabled={!offset} onClick={()=>setOffset(offset-25)}>Previous</button><button disabled={offset+25>=data.total} onClick={()=>setOffset(offset+25)}>Next</button></div>
    </div>)}</section>;
}

function Asset({path,filename}) {
  const {request} = useAuth();
  const [url,setUrl] = useState("");
  const [error,setError] = useState("");
  useEffect(()=>()=>{if(url) URL.revokeObjectURL(url);},[url]);
  async function load() {
    try { setUrl(URL.createObjectURL(await request(root+path,{blob:true}))); }
    catch(e) {setError(e.message);}
  }
  return <div>{url ? filename ? <a href={url} download={filename}>Download PDF</a> : <img src={url} style={{maxWidth:"100%"}} alt="Complaint evidence"/> :
    <button onClick={load}>{filename?"Prepare PDF":"View evidence"}</button>}{error && <p role="alert">{error}</p>}</div>;
}

function ReviewForm({item,refresh}) {
  const {request} = useAuth();
  const reviewers = useRecord("reviewers");
  const [fields,setFields] = useState({});
  const [error,setError] = useState("");
  const [busy,setBusy] = useState(false);
  function field(key,value) {setFields({...fields,[key]:value});}
  async function submit(e) {
    e.preventDefault();
    if(!window.confirm("Save this complaint review? Status changes notify the customer.")) return;
    setBusy(true); setError("");
    try {
      const body = Object.fromEntries(Object.entries(fields).filter(([,v])=>v!==""));
      await request(root+"complaints/"+item.id,{method:"PATCH",body:{...body,expected_updated:item.updated},headers:{"X-CSRF-Token":readCsrfCookie()}});
      refresh();
    } catch(err) { setError(err.message); } finally {setBusy(false);}
  }
  return <form className="panel" onSubmit={submit}><h2>Review complaint</h2><Feedback result={reviewers}/>
    <label>Reviewer <select defaultValue={item.reviewer || ""} onChange={e=>field("reviewer",e.target.value || null)}><option value="">Unassigned</option>
      {reviewers.data?.map(r=><option value={r.id} key={r.id}>{r.name}</option>)}</select></label>
    <label>Status <select onChange={e=>field("status",e.target.value)}><option value="">Keep {item.status}</option>{item.next_statuses.map(s=><option key={s}>{s}</option>)}</select></label>
    <label>Internal note <textarea maxLength={2000} onChange={e=>field("note",e.target.value)}/></label>
    <label>Customer response <textarea maxLength={2000} onChange={e=>field("response",e.target.value)}/></label>
    <button disabled={busy || !Object.keys(fields).length}>Save review</button>{error && <p role="alert">{error}</p>}</form>;
}

export function SupportDetail({mode}) {
  const {id} = useParams();
  const [version,setVersion] = useState(0);
  const result = useRecord(mode+"/"+id,version);
  const r = result.data;
  return <section className="content-page"><Link to={"/"+mode}>Back to {sections[mode]}</Link><Feedback result={result}/>
    {r && <><h1>{r.ticket || r.code}</h1><div className="panel"><h2>{r.product || "Product unavailable"}</h2>
    <dl>{Object.entries({customer:"Customer",status:"Status",category:"Category",brand:"Brand",barcode:"Barcode",manufacturer:"Manufacturer",description:"Description",
      resolution:"Resolution",language:"Language",ingredients_text:"Ingredients",created:"Created",updated:"Last modified"}).filter(([k])=>k in r).map(([k,label])=><div key={k}><dt>{label}</dt><dd>{r[k] || "Unavailable"}</dd></div>)}</dl></div>
    {mode==="reports" ? <div className="panel"><h2>Nutrition</h2>{r.nutrients.length ? r.nutrients.map((n,i)=><p key={i}>{String(n.name)} · {String(n.value ?? "Unavailable")} {String(n.unit || "")} · {String(n.status || "")}</p>) : <p>No recorded nutrient values.</p>}
    <Asset path={mode+"/"+id+"/pdf"} filename={r.code+".pdf"}/></div> : <>
    <section className="panel"><h2>Supporting evidence</h2>{!r.evidence_count && <p>No evidence attached.</p>}{Array.from({length:r.evidence_count},(_,i)=><Asset key={id+i} path={mode+"/"+id+"/evidence/"+i}/>)}
    <h2>Related reports</h2>{r.reports.length ? r.reports.map(x=><p key={x.id}><Link to={"/reports/"+x.id}>{x.code}</Link></p>) : <p>No linked reports.</p>}</section>
    <Asset path={mode+"/"+id+"/pdf"} filename={r.ticket+".pdf"}/>
    <ReviewForm key={id+"-"+version} item={r} refresh={()=>setVersion(version+1)}/>
    <section className="panel"><h2>History</h2><p>{new Date(r.created).toLocaleString()} · Submitted</p>{r.history.map((h,i)=><p key={i}>{new Date(h.at).toLocaleString()} · {h.status || "Review updated"} {h.note} {h.response} {Object.hasOwn(h,"reviewer") && (" · Reviewer: "+(h.reviewer || "Unassigned"))}</p>)}</section></>}</>}</section>;
}
