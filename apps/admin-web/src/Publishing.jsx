import {useEffect, useState} from "react";
import {Link, useNavigate, useParams} from "react-router-dom";
import {useAuth} from "./authContext.js";
import {readCsrfCookie} from "./api.js";
import {ResultChart} from "./Governance.jsx";

const root = "/admin/publishing/";
const kinds = {homepage:"Homepage introduction", about:"About SmartFood AI", features:"Application features", "how-it-works":"How it works",
  download:"APK download information", faq:"FAQ", contact:"Contact information", privacy:"Privacy policy", terms:"Terms and conditions", announcement:"Release announcements"};
const headers = () => ({"X-CSRF-Token":readCsrfCookie()});

function useRecord(path, version=0) {
  const {request} = useAuth();
  const [result,setResult] = useState({});
  useEffect(()=>{
    let active = true;
    request(root+path).then(data=>{if(active)setResult({path,version,data});})
      .catch(e=>{if(active)setResult({path,version,error:e.message});});
    return ()=>{active=false;};
  },[request,path,version]);
  return result.path===path && result.version===version ? result : {};
}

function Feedback({result}) {
  return result.error ? <p role="alert">{result.error}</p> : !result.data ? <p role="status">Loading…</p> : null;
}

function Audit({items}) {
  return <section className="panel"><h2>Audit history</h2>{items.length ? items.map((h,i)=><p key={i}>{new Date(h.at).toLocaleString()} · {h.action}{h.review_reference && ` · Review: ${h.review_reference}`}</p>) : <p>No events recorded.</p>}</section>;
}

export function PublishingList({mode="releases", kind=""}) {
  const [q,setQ] = useState("");
  const [status,setStatus] = useState("");
  const [offset,setOffset] = useState(0);
  const result = useRecord(mode+"?"+new URLSearchParams({q,status,...(kind?{kind}:{}),limit:25,offset}).toString().replace("status=&", ""));
  const {permissions=[]} = useAuth();
  const isRelease = mode==="releases";
  const title = isRelease ? "Application releases" : kinds[kind] || "Website content";
  return <section className="content-page publishing"><div className="page-intro"><h1>{title}</h1>
    <p>{isRelease ? "Verified APK files and controlled publication." : "Plain text content with draft previews and version history."}</p></div>
    <div className="panel publishing-toolbar"><label>Search <input type="search" value={q} onChange={e=>{setQ(e.target.value);setOffset(0);}}/></label>
      <label>Status <select value={status} onChange={e=>{setStatus(e.target.value);setOffset(0);}}><option value="">All statuses</option>
        {(isRelease?["draft","validated","published","archived"]:["draft","published"]).map(s=><option key={s}>{s}</option>)}</select></label>
      {permissions.includes(isRelease?"releases:write":"content:write") && <Link className="button button-primary" to={isRelease?"/releases/new":`/website/new?kind=${kind || "about"}`}>{isRelease?"Create release":"Create content"}</Link>}
    </div><Feedback result={result}/>{result.data && <div className="panel">
      {!result.data.items.length && <p>No matching records.</p>}
      {result.data.items.map(row=><article className="publishing-row" key={row.id || row.slug}>
        <Link to={isRelease?`/releases/${row.id}`:`/website/${row.slug}`}>{row.version_name || row.title}</Link>
        <span className="status-pill">{row.status}</span>{row.is_recommended && <strong>Recommended</strong>}
        {!isRelease && <small>{kinds[row.kind]} · {row.locale} · revision {row.revision}</small>}
        {isRelease && <small>Signature: {row.signature_status} · {row.file_size_bytes == null ? "No APK uploaded" : `${(row.file_size_bytes/1048576).toFixed(2)} MiB`}</small>}
      </article>)}<div className="pagination"><span>{result.data.total} records</span><button disabled={!offset} onClick={()=>setOffset(offset-25)}>Previous</button>
      <button disabled={offset+25>=result.data.total} onClick={()=>setOffset(offset+25)}>Next</button></div></div>}</section>;
}

export function CreatePublishing({mode}) {
  const navigate = useNavigate();
  const {request} = useAuth();
  const release = mode==="releases";
  const proposedKind = new URLSearchParams(window.location.search).get("kind");
  const [form,setForm] = useState(release ? {version_name:"", version_code:1, package_name:"", release_notes:""} :
    {slug:"", kind:kinds[proposedKind]?proposedKind:"about", locale:"en", title:"", body:""});
  const [error,setError] = useState("");
  const [busy,setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();setBusy(true);setError("");
    try {const row = await request(root+mode,{method:"POST",headers:headers(),body:form});navigate(release?`/releases/${row.id}`:`/website/${row.slug}`);}
    catch(e){setError(e.message);}finally{setBusy(false);}
  }
  return <section className="content-page publishing"><h1>{release?"Create release draft":"Create content draft"}</h1>
    <form className="panel" onSubmit={submit}>{release ? <>
      <label>Version name<input required maxLength={32} pattern="[A-Za-z0-9][A-Za-z0-9._+\-]*" value={form.version_name} onChange={e=>setForm({...form,version_name:e.target.value})}/></label>
      <label>Version code<input required type="number" min="1" max="2100000000" value={form.version_code} onChange={e=>setForm({...form,version_code:Number(e.target.value)})}/></label>
      <label>Android package identifier<input required maxLength={160} value={form.package_name} onChange={e=>setForm({...form,package_name:e.target.value})}/></label>
      <label>Release notes<textarea required maxLength={20000} value={form.release_notes} onChange={e=>setForm({...form,release_notes:e.target.value})}/></label>
    </> : <>
      <label>Slug<input required pattern="[a-z0-9]+(-[a-z0-9]+)*" maxLength={64} value={form.slug} onChange={e=>setForm({...form,slug:e.target.value})}/></label>
      <label>Content type<select value={form.kind} onChange={e=>setForm({...form,kind:e.target.value})}>{Object.entries(kinds).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label>
      <label>Language<select value={form.locale} onChange={e=>setForm({...form,locale:e.target.value})}><option value="en">English</option><option value="kn">Kannada</option><option value="hi">Hindi</option></select></label>
      <TextFields form={form} setForm={setForm}/>
    </>}{error&&<p role="alert">{error}</p>}<button className="button button-primary" disabled={busy}>{busy?"Saving…":"Save draft"}</button></form></section>;
}

function TextFields({form,setForm}) {
  return <><label>Title / question<input required maxLength={160} value={form.title} onChange={e=>setForm({...form,title:e.target.value})}/></label>
    <label>Body / answer<textarea required maxLength={50000} rows={10} value={form.body} onChange={e=>setForm({...form,body:e.target.value})}/></label>
    <p>Plain text only. Markup is removed when saved. Preserve original language; create a separate localized entry for translations.</p>
    <details><summary>Draft preview</summary><article className="publishing-preview"><h2>{form.title}</h2><p>{form.body}</p></article></details></>;
}

export function ReleaseDetail() {
  const {id} = useParams();
  const [reload,setReload] = useState(0);
  const result = useRecord("releases/"+id,reload);
  return <section className="content-page publishing"><h1>Release details and history</h1><Feedback result={result}/>
    {result.data && <ReleaseEditor key={result.data.revision} row={result.data} refresh={()=>setReload(reload+1)}/>}</section>;
}

function ReleaseEditor({row,refresh}) {
  const {request,permissions=[]} = useAuth();
  const [error,setError] = useState("");
  const [busy,setBusy] = useState(false);
  const [file,setFile] = useState(null);
  const [progress,setProgress] = useState(null);
  const [confirm,setConfirm] = useState("");
  const [download,setDownload] = useState("");
  useEffect(()=>()=>{if(download)URL.revokeObjectURL(download);},[download]);
  async function act(action) {
    setBusy(true);setError("");
    try {
      if(action==="upload") {
        await request(root+`releases/${row.id}/apk?expected_revision=${row.revision}`, {method:"PUT", body:file,
          headers:{...headers(),"Content-Type":"application/vnd.android.package-archive"},onUploadProgress:setProgress});
      } else if(action==="download") {
        const blob = await request(root+`releases/${row.id}/download`,{blob:true});
        setDownload(URL.createObjectURL(blob));return;
      } else await request(root+`releases/${row.id}/actions`,{method:"POST",headers:headers(),body:{action,expected_revision:row.revision,confirmation:true}});
      refresh();
    } catch(e){setError(e.message);}finally{setBusy(false);setConfirm("");}
  }
  return <><div className="panel"><h2>{row.version_name} · {row.status}</h2><dl className="publishing-metadata">
    {Object.entries({"Version code":row.version_code,"Package":row.package_name,"Minimum Android API":row.min_android_sdk,"File size (bytes)":row.file_size_bytes,
      "SHA-256":row.sha256_checksum,"Certificate SHA-256":row.certificate_sha256,"Signature":row.signature_status,
      "Debug build":row.is_debug==null?null:row.is_debug?"Yes":"No","Release date":row.released_at,"Recommended":row.is_recommended?"Yes":"No"}).map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value ?? "Unavailable"}</dd></div>)}
    </dl><p className="publishing-preview">{row.release_notes}</p>{row.publication_blocker&&<p role="note">Publication blocked: {row.publication_blocker}</p>}
    {row.status==="draft"&&permissions.includes("releases:write")&&<form onSubmit={e=>{e.preventDefault();act("upload");}}><h3>APK upload</h3>
      <label>APK file<input type="file" accept=".apk" required onChange={e=>{setFile(e.target.files[0]);setProgress(null);}}/></label>
      <button className="button button-primary" disabled={busy||!file}>Upload and inspect</button>
      {busy&&progress!=null&&<p role="status"><progress max="100" value={progress}/>{progress}% uploaded{progress===100?" · Inspecting signature…":""}</p>}</form>}
    <div className="publishing-toolbar">{row.signature_status==="verified"&&<button disabled={busy} onClick={()=>act("download")}>Prepare authorized download</button>}
      {download&&<a href={download} download={`smartfood-${row.version_code}.apk`}>Download inspected APK</a>}
      {permissions.includes("releases:publish")&&(row.status==="draft"?["validate"]:row.status==="validated"?["publish"]:row.status==="published"?["recommend","archive"]:[]).map(action=><button disabled={busy} key={action} onClick={()=>setConfirm(action)}>{action}</button>)}
    </div>{confirm&&<Confirm busy={busy} title={`${confirm} release ${row.version_name}?`} onCancel={()=>setConfirm("")} onConfirm={()=>act(confirm)}/>}
    {busy&&<p role="status">Working…</p>}{error&&<p role="alert">{error}</p>}</div><Audit items={row.history}/></>;
}

function Confirm({title,onConfirm,onCancel,busy,confirmDisabled=false,children}) {
  return <div role="dialog" aria-modal="false" aria-label={title} className="publishing-confirm"><h3>{title}</h3>{children}
    <button disabled={busy||confirmDisabled} className="button button-primary" onClick={onConfirm}>Confirm</button><button disabled={busy} onClick={onCancel}>Cancel</button></div>;
}

export function ContentDetail() {
  const {slug} = useParams();
  const [reload,setReload] = useState(0);
  const result = useRecord("content/"+slug,reload);
  return <section className="content-page publishing"><h1>Content editor</h1><Feedback result={result}/>
    {result.data&&<ContentEditor key={result.data.revision} row={result.data} refresh={()=>setReload(reload+1)}/>}</section>;
}

function ContentEditor({row,refresh}) {
  const {request,permissions=[]} = useAuth();
  const [form,setForm] = useState({title:row.title,body:row.body});
  const [error,setError] = useState("");
  const [busy,setBusy] = useState(false);
  const [confirm,setConfirm] = useState(null);
  const [review,setReview] = useState("");
  const [approval,setApproval] = useState(false);
  const legal = ["privacy","terms"].includes(row.kind);
  async function mutate(action,version) {
    setBusy(true);setError("");
    try {
      await request(root+`content/${row.slug}${action==="edit"?"":"/actions"}`,{method:action==="edit"?"PATCH":"POST",headers:headers(),
        body:action==="edit"?{...form,expected_revision:row.revision}:{action,version,expected_revision:row.revision,confirmation:true,review_reference:review||null}});
      refresh();
    }catch(e){setError(e.message);}finally{setBusy(false);setConfirm(null);}
  }
  return <><section className="panel"><p>{kinds[row.kind]} · {row.locale} · {row.status} · revision {row.revision}</p>
    <p>{row.published_version?`Public version ${row.published_version}, published ${new Date(row.published_at).toLocaleString()}. Draft edits and rollback require a separate publication.`:"No public version."}</p>
    {legal&&<p>Keep this document in draft until an appropriate reviewer approves this version. Publication requires a recorded review reference.</p>}
    {permissions.includes("content:write")&&<form onSubmit={e=>{e.preventDefault();mutate("edit");}}><TextFields form={form} setForm={setForm}/><button className="button button-primary" disabled={busy}>Save draft revision</button></form>}
    {permissions.includes("content:publish")&&<div className="publishing-toolbar"><button disabled={busy||form.title!==row.title||form.body!==row.body} onClick={()=>setConfirm({action:"publish"})}>Publish saved version</button>
      {row.published_version&&<button disabled={busy} onClick={()=>setConfirm({action:"unpublish"})}>Unpublish</button>}</div>}
    {confirm&&<Confirm busy={busy} confirmDisabled={confirm.action==="publish"&&legal&&(!approval||review.trim().length<10)} title={`${confirm.action} content?`} onCancel={()=>setConfirm(null)} onConfirm={()=>mutate(confirm.action,confirm.version)}>
      {confirm.action==="publish"&&legal&&<><label>Approval reference<input value={review} minLength={10} maxLength={500} onChange={e=>setReview(e.target.value)}/></label>
        <label><input type="checkbox" checked={approval} onChange={e=>setApproval(e.target.checked)}/> This saved version has been reviewed and approved.</label></>}
    </Confirm>}{error&&<p role="alert">{error}</p>}{busy&&<p role="status">Saving…</p>}</section>
    <section className="panel"><h2>Version history</h2>{row.versions.map(v=><details key={v.version}><summary>Version {v.version} · {v.title}</summary><p className="publishing-preview">{v.body}</p>
      {permissions.includes("content:publish")&&<button disabled={busy} onClick={()=>setConfirm({action:"rollback",version:v.version})}>Restore as new draft</button>}</details>)}</section><Audit items={row.history}/></>;
}

export function PublishingAnalytics() {
  const result = useRecord("analytics");
  const titles = {status:"Release status distribution",file_sizes:"APK file sizes by version",history:"Release history over time",validation:"APK validation status",content:"Website content publication status",faq:"FAQ publication status"};
  return <section className="content-page publishing"><h1>Release and website analytics</h1><Feedback result={result}/>{result.data&&<>
    <section className="panel"><h2>Total application releases</h2><ResultChart chart={{title:"Total application releases",unit:"Records",rows:[{label:"Releases",value:result.data.total}]}}/>
      {!result.data.total&&<p>No releases recorded.</p>}</section>
    {Object.entries(titles).map(([key,title])=><section className="panel" key={key}><h2>{title}</h2>{Object.values(result.data[key]).some(Boolean)?
      <ResultChart chart={{title,unit:key==="file_sizes"?"Bytes":"Records",rows:Object.entries(result.data[key]).map(([label,value])=>({label,value}))}}/>:<p>No records available.</p>}</section>)}
    <section className="panel"><h2>Download activity</h2><p>Unavailable: completed downloads are not reliably measured.</p></section></>}</section>;
}
