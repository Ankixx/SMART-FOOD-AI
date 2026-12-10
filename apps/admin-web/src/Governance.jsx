import { useCallback, useEffect, useState } from "react";
import { useAuth } from "./authContext.js";

export function ResultChart({ chart }) {
  if (chart.kind === "matrix") {
    if (!chart.matrix?.length) return <p>Data currently unavailable.</p>;
    const max = Math.max(1, ...chart.matrix.flat());
    return <div className="table-scroll"><p>{chart.unit}</p><table className="data-table"><thead><tr><th>Actual / predicted</th>{chart.labels.map(x => <th key={x}>{x}</th>)}</tr></thead><tbody>{chart.matrix.map((row,i) => <tr key={chart.labels[i]}><th>{chart.labels[i]}</th>{row.map((n,j) => <td key={j} title={"Actual "+chart.labels[i]+", predicted "+chart.labels[j]+": "+n} style={{ background: "rgba(16,185,129,"+(0.12+0.6*n/max)+")" }}>{n}</td>)}</tr>)}</tbody></table></div>;
  }
  if (!chart.rows?.length) return <p>Data currently unavailable.</p>;
  const max = chart.unit === "Percent" ? 100 : Math.max(1,...chart.rows.map(r=>r.value));
  return <div aria-label={chart.title}><p>{chart.unit} · scale 0–{max}</p>{chart.rows.map((r,i)=><div key={i} style={{marginBottom:12}}><div>{r.label} <strong>{Number(r.value.toFixed(2))}</strong></div><svg role="img" aria-label={r.label+": "+r.value+" "+chart.unit} viewBox="0 0 600 20" style={{width:"100%",height:20}}><title>{r.label}: {r.value} {chart.unit}</title><rect width="600" height="18" fill="#e2e8f0"/><rect width={600*r.value/max} height="18" fill="#047857"/></svg></div>)}</div>;
}

export default function GovernancePage({ mode }) {
  const { request, permissions } = useAuth();
  const [data,setData]=useState(null);
  const [history,setHistory]=useState([]);
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const [form,setForm]=useState(null);
  const [model,setModel]=useState(null);
  const load=useCallback(async()=>{
    try {
      setData(await request("/admin/governance/"+mode));
      if(mode==="models") setHistory((await request("/admin/governance/history")).items);
    } catch(e) {setError(e.message);}
  },[mode,request]);
  useEffect(()=>{setData(null);setForm(null);setModel(null);load();},[load]);
  async function mutate(path,body) {
    setBusy(true);setError("");
    try {await request("/admin/governance/"+path,{method:"POST",body});setForm(null);setModel(null);await load();}
    catch(e){setError(e.message);}
    finally{setBusy(false);}
  }
  const canWrite=permissions.includes(mode==="rules"?"recommendations:write":"ml_models:write");
  const startEdit=(row)=>{
    setForm({version_tag:"",parent_version:row?.version_tag || null,notes:"",config:structuredClone(row?.rules_config || data.defaults)});
  };
  return <section className="content-page"><div className="page-intro"><h1>{mode==="rules"?"Recommendation rules":mode==="models"?"ML governance":"Evaluation results"}</h1><p>Versioned settings and recorded evaluation data.</p></div>
    {error&&<div role="alert" className="inline-error">{error}</div>}
    {!data?<p>Loading…</p>:mode==="results"?<div className="model-grid">{data.charts.map(c=><section key={c.key} className="panel" style={{padding:24}}><h2>{c.title}</h2><ResultChart chart={c}/></section>)}</div>:<>
    {mode==="rules"&&<><p>Effective version {data.active_version}. Deactivation restores built-in defaults when no stored version is active.</p>{canWrite&&<button className="button button-primary" onClick={()=>startEdit(null)}>Create rule version</button>}</>}
    <div className="table-scroll"><table className="data-table"><thead><tr><th>Version</th><th>Status</th><th>Details</th><th>Actions</th></tr></thead><tbody>{data.items.map((r,i)=><tr key={i}><td>{r.model_name} {r.version_tag}</td><td>{r.is_active?"Active":"Inactive"}{mode==="models"&&<small>{r.verified?"Artifact verified":"Artifact unavailable or unverified"}</small>}</td><td>{mode==="rules"?<>{r.rules_config.description}<small>{r.created_at} · {r.notes}</small></>:<><div>{r.algorithm}</div><div>Accuracy {r.metrics?.accuracy == null?"Unavailable":(100*r.metrics.accuracy).toFixed(2)+"%"}</div><div>Confidence threshold {r.confidence_threshold}</div><small>{r.dataset_source}</small><small>Runtime {r.runtime_status}</small></>}</td><td>{canWrite&&(mode==="rules"?<><button className="button button-secondary" onClick={()=>startEdit(r)}>Edit as new version</button><button disabled={busy} className="button button-secondary" onClick={()=>mutate("rules/"+encodeURIComponent(r.version_tag)+"/"+(r.is_active?"deactivate":"activate"))}>{r.is_active?"Deactivate":"Activate / rollback"}</button></>:<button className="button button-secondary" disabled={!r.verified||busy} onClick={()=>setModel({...r,reason:""})}>Configure / rollback</button>)}</td></tr>)}</tbody></table></div>
    {form&&<form className="panel" style={{padding:24}} onSubmit={e=>{e.preventDefault();mutate("rules",{version_tag:form.version_tag,parent_version:form.parent_version,notes:form.notes,rules_config:form.config});}}>
      <h2>New immutable rule version</h2>
      {["version_tag","notes"].map(k=><label className="management-label" key={k}>{k}<input required={k==="version_tag"} value={form[k]} onChange={e=>setForm({...form,[k]:e.target.value})}/></label>)}
      {["rule_label","category","description"].map(k=><label className="management-label" key={k}>{k}<input value={form.config[k]} onChange={e=>setForm({...form,config:{...form.config,[k]:e.target.value}})}/></label>)}
      <label className="management-label">References, one per line<textarea value={form.config.references.join("\n")} onChange={e=>setForm({...form,config:{...form.config,references:e.target.value.split("\n").filter(Boolean)}})}/></label>
      {["per_100g","per_100ml","condition_multipliers"].map(group=><fieldset key={group}><legend>{group}</legend>{Object.entries(form.config[group]).map(([key,value])=><label key={key} className="management-label">{key}<input type="number" step="any" required value={value} onChange={e=>setForm({...form,config:{...form.config,[group]:{...form.config[group],[key]:Number(e.target.value)}}})}/></label>)}</fieldset>)}
      {["min_completeness_for_buy","min_ocr_confidence_for_buy"].map(k=><label key={k} className="management-label">{k}<input type="number" step="0.01" min="0.1" max="1" value={form.config[k]} onChange={e=>setForm({...form,config:{...form.config,[k]:Number(e.target.value)}})}/></label>)}
      {Object.entries(form.config.explanation_templates).map(([key,value])=><label key={key} className="management-label">{key}<textarea required value={value} onChange={e=>setForm({...form,config:{...form.config,explanation_templates:{...form.config.explanation_templates,[key]:e.target.value}}})}/></label>)}
      <button className="button button-primary" disabled={busy}>Save inactive version</button><button type="button" className="button button-secondary" onClick={()=>setForm(null)}>Cancel</button>
    </form>}
    {model&&<form className="panel" style={{padding:24}} onSubmit={e=>{e.preventDefault();mutate("models/"+model.model_name+"/activate",{version_tag:model.version_tag,confidence_threshold:Number(model.confidence_threshold),reason:model.reason});}}><h2>Activate {model.model_name} {model.version_tag}</h2><p>Prototype estimates require physical-label verification.</p><label className="management-label">Confidence threshold<input type="number" min={model.model_name==="nova_tfidf_logreg"?0.5:0.45} max="1" step="0.01" value={model.confidence_threshold} onChange={e=>setModel({...model,confidence_threshold:e.target.value})}/></label><label className="management-label">Review reason<textarea required minLength={3} value={model.reason} onChange={e=>setModel({...model,reason:e.target.value})}/></label><button className="button button-primary" disabled={busy}>Confirm activation</button><button type="button" className="button button-secondary" onClick={()=>setModel(null)}>Cancel</button></form>}
    {mode==="models"&&<section className="panel" style={{padding:24}}><h2>Governance history</h2>{history.length?history.map((h,i)=><p key={i}>{h.created_at} · {h.action} · {h.metadata.version_tag} {h.metadata.reason}</p>):<p>No governance events recorded.</p>}</section>}
    </>}
  </section>;
}
