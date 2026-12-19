import {esc, formatReply} from "./reply.js";
import {voiceControls} from "./voice.js";
const $ = s => document.querySelector(s);
const paths = {
  mic:"M9 5a3 3 0 1 1 6 0v6a3 3 0 1 1-6 0ZM5 10v1a7 7 0 0 0 14 0v-1M12 18v4M9 22h6",
  speaker:"M3 9h4l5-4v14l-5-4H3zM16 8a6 6 0 0 1 0 8M19 5a10 10 0 0 1 0 14",
  copy:"M9 9h12v12H9zM15 6V3H3v12h3",
  history:"M3 4v6h6M3 10a9 9 0 1 1 1 7M12 7v5l3 2",
  panel:"M5 3h14q2 0 2 2v14q0 2-2 2H5q-2 0-2-2V5q0-2 2-2ZM9 3v18",
  plus:"M5 12h14M12 5v14", up:"M12 20V4m-7 7 7-7 7 7", down:"m6 9 6 6 6-6",
  search:"M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0ZM16 16l5 5",
  shield:"m12 2 8 3v6q0 7-8 11-8-4-8-11V5ZM8.5 12l2.5 2.5 5-5",
  settings:"m10 2 4 0 .8 2.6 2.3 1.3 2.6-.6 2 3.5-1.9 2V13l1.9 2.1-2 3.5-2.6-.6-2.3 1.3L14 22h-4l-.8-2.7L7 18l-2.7.6-2-3.5L4.2 13v-2.3l-1.9-2 2-3.5 2.6.6 2.3-1.2ZM15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0",
  cpu:"M5 5h14v14H5ZM9 9h6v6H9ZM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3",
  folder:"M2 7V5q0-1 2-1h5l2 3h9q2 0 2 2v9q0 2-2 2H4q-2 0-2-2ZM2 10h20",
  paperclip:"M20 11 11 20A6 6 0 0 1 2.5 11.5L12 2a4.3 4.3 0 0 1 6 6l-9.5 9.5a2.2 2.2 0 0 1-3-3L14 6",
  chat:"M21 11a9 8.5 0 0 1-12 8L3 21l1.6-5A9 8.5 0 1 1 21 11Z",
  lines:"M4 5h16M4 10h12M4 15h16M4 20h8",
  compare:"M2 5h8v14H2zM14 5h8v14h-8z",
  bulb:"M9 18h6M10 22h4M9 15c0-2-4-3-4-7a7 7 0 0 1 14 0c0 4-4 5-4 7",
  x:"M6 6l12 12M6 18 18 6", trash:"M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7",
  file:"M5 2h9l5 5v15H5ZM14 2v6h5M9 13h6M9 17h4"
};
const icon = key => '<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[key]+'"/></svg>';
document.querySelectorAll("[data-i]").forEach(el=>el.insertAdjacentHTML("afterbegin",icon(el.dataset.i)));
const setupKey=new URLSearchParams(location.hash.slice(1)).get("setup");
if(setupKey)window.history.replaceState(null,"",location.pathname);
const session=setupKey?null:JSON.parse(sessionStorage.getItem("docecho.session")||"null");
const preferences="dm.settings."+(session?.name||"");
let config=JSON.parse(localStorage.getItem(preferences)||(session?.name==="owner"&&localStorage.getItem("dm.settings"))||"{}");
let mode="Chat", chat=null, list=[], available={}, toastTimer, version=0;
const pending = new Map(), drafts = new Map(), dialog=$("dialog"), input=$("#query");
const voice=voiceControls(window,input,toast,
  (text,signal)=>api("speech",{text},"POST",false,signal),
  (pcm,signal)=>api("transcribe",pcm,"POST",true,signal),
  label=>{
    $("#dictation").hidden=!label;
    $("#dictation span").textContent=label;
    $("#send").disabled=!!label||pending.has(chat?.id);
  });
$("#dictate").onclick=e=>voice.dictate(e.currentTarget);
$("#dictation button").onclick=voice.stop;
document.addEventListener("keydown",e=>{if(e.key==="Escape")voice.stop()});
window.addEventListener("pagehide",voice.stop);
document.addEventListener("visibilitychange",()=>{if(document.hidden)voice.stop()});
const failuresByChat = new Map();
const indexing=new Map();
const mobile=()=>matchMedia("(max-width:760px)").matches;
const showSide = visible => document.body.classList.toggle("closed",!visible);
showSide(!mobile());
matchMedia("(max-width:760px)").addEventListener("change",()=>showSide(!mobile()));
$("#collapse").onclick=()=>showSide(false);
$("#expand").onclick=()=>showSide(true);
$("main").addEventListener("click",e=>{
  if(mobile() && !document.body.classList.contains("closed") && !e.target.closest("#expand")){
    e.stopPropagation();showSide(false);
  }
},true);

async function api(url, data, method, raw=false, signal) {
  const headers={"X-DocEcho":"local"};
  if(session)headers.Authorization="Bearer "+session.token;
  if(!raw) headers["Content-Type"]="application/json";
  const res=await fetch("/api/"+url,{method:method||(data?"POST":"GET"),headers,signal,body:raw?data:JSON.stringify(data)})
    .catch(()=>{throw Error("Connection lost. Check that DocEcho is running, then retry.")});
  if(!res.ok){
    if(res.status===401&&session)lock();
    let err=await res.json().catch(()=>({}));
    throw Error(typeof err.detail==="string"?err.detail:"Request failed. Please retry.");
  }
  return url==="speech"?res.blob():res.json();
}
function lock(){
  voice.stop();
  sessionStorage.removeItem("docecho.session");
  sessionStorage.removeItem("docecho.chat");
  location.reload();
}
if(setupKey){
  $("#signin h1").textContent="Create your password";
  $("#signin-info").textContent="Your existing chats belong to owner. Choose a password of at least 12 characters. This setup link lasts 15 minutes.";
  $("#account").value="owner";
  $("#account").readOnly=true;
  $("#password").autocomplete="new-password";
  $("#password").minLength=12;
  $("#confirm-field").hidden=false;
  $("#confirm-password").required=true;
  $("#signin button").textContent="Create password and sign in";
  $("#signin details").hidden=true;
  $("#password").focus();
}
$("#signin").onsubmit=async e=>{
  e.preventDefault();
  const password=$("#password").value;
  if(setupKey&&password!==$("#confirm-password").value){
    $("#login-error").textContent="Passwords don’t match. Please confirm your password again.";
    $("#confirm-password").select();
    return;
  }
  const submit=$("#signin button");
  submit.disabled=true;
  $("#login-error").textContent="";
  try{
    const auth=await api("login",{name:$("#account").value,password,setup:setupKey});
    sessionStorage.removeItem("docecho.chat");
    sessionStorage.setItem("docecho.session",JSON.stringify({...auth,until:Date.now()+auth.expiresIn*1000}));
    location.reload();
  }catch(error){
    $("#login-error").textContent=error.message;
  }finally{
    $("#password").value="";
    $("#confirm-password").value="";
    submit.disabled=false;
  }
};
$("#logout").onclick=async()=>{
  voice.stop();
  document.body.classList.add("locked");
  try{await api("logout",{})}finally{lock()}
};
function toast(message){
  clearTimeout(toastTimer);
  $("#toast").textContent=message;$("#toast").hidden=false;
  toastTimer=setTimeout(()=>$("#toast").hidden=true,5500);
}
window.addEventListener("unhandledrejection",e=>toast(e.reason.message||"Could not connect to DocEcho."));
function modal(title,content){
  $("#modal").innerHTML='<div class="modalhead"><h2>'+esc(title)+'</h2><button class="icon" aria-label="Close">'+icon("x")+'</button></div>'+content;
  $(".modalhead button").onclick=()=>dialog.close();
  if(!dialog.open)dialog.showModal();
}
dialog.onclick=e=>{if(e.target===dialog)dialog.close()};
function confirmDelete(title,body,fn){
  modal(title,"<p>"+esc(body)+'</p><div class="actions"><button id="cancel">Cancel</button><button class="danger" id="delete">Delete</button></div>');
  $("#cancel").onclick=()=>dialog.close();
  $("#delete").onclick=()=>{dialog.close();fn()};
}
function nav(){
  const items=list.filter(c=>c.title.toLowerCase().includes($("#find").value.toLowerCase()));
  $("nav").innerHTML=items.map(c=>'<div class="'+(c.id===chat?.id?"chosen":"")+'"><button title="'+esc(c.title)+'">'+esc(c.title)+'</button><button class="icon" aria-label="Delete chat">'+icon("trash")+'</button></div>').join("")||"<p>"+(list.length?"No matching chats":"No chats yet")+"</p>";
  document.querySelectorAll("nav div").forEach((el,i)=>{
    const c=items[i];
    el.firstChild.onclick=()=>switchChat(c.id);
    el.lastChild.onclick=()=>confirmDelete("Delete chat?","This removes all files, messages, and memory in “"+c.title+"”.",async()=>{
      await api("chats/"+c.id,undefined,"DELETE");
      drafts.delete(c.id);failuresByChat.delete(c.id);
      if(chat?.id===c.id)await switchChat(null);
      await refresh();
    });
  });
}
$("#find").oninput=nav;
async function refresh(){list=await api("chats");nav()}
async function switchChat(id){
  voice.stop();
  const token=++version;
  drafts.set(chat?.id,input.value);
  const job=id&&!pending.has(id)?await api("chats/"+id+"/progress"):null;
  const next=id?await api("chats/"+id):null;
  if(token!==version)return;
  if(job&&job.kind!=="index"&&!pending.has(id)){
    const work={...job,started:Date.now()-job.elapsed*1000,watching:true,previous:next.turns.length};
    pending.set(id,work);
    watchJob(id,work);
  }
  sessionStorage.setItem("docecho.chat",id||"");
  chat=next;input.value=id?(drafts.get(id)||""):"";
  if(job?.kind==="index")watchIndex(id,job.label);
  $("nav").scrollTop=0;
  if(mobile())showSide(false);
  render();
}
$("#new").onclick=()=>{switchChat(null);input.focus()};
function source(s,n,query=""){
  let page=["PDF","OCR"].includes(s.method)?" · p. "+s.page:s.method==="Sheet"?" · "+s.page:"";
  const terms=query.match(/[\p{L}\p{N}]+/gu)?.slice(0,32);
  const text=terms?s.body.split(new RegExp("("+terms.join("|")+")","giu")).map((t,i)=>i%2?"<mark>"+esc(t)+"</mark>":esc(t)).join(""):esc(s.body);
  return '<div class="passage"><strong>['+n+'] '+esc(s.name)+'</strong> · '+esc(s.method)+esc(page)+'<p>'+text+'</p></div>';
}
function fileCard(doc){
  const ext=doc.name.split(".").pop().toUpperCase();
  const label=doc.state||[ext,doc.policy?"Team policy":"",doc.scans?"OCR":""].filter(Boolean).join(" · ");
  return '<button class="file-card" title="'+esc(doc.name)+'" '+(doc.state?"disabled":"")+'>'+
    '<span class="file-icon '+(ext==="PDF"?"pdf":"")+'">'+icon("file")+'</span>'+
    '<span class="file-meta"><strong>'+esc(doc.name)+'</strong><small>'+esc(label)+'</small></span></button>';
}
function questionBlock(question,docs){
  return (docs.length?'<div class="sent-files">'+docs.map(fileCard).join("")+'</div>':"")+
    '<div class="question">'+esc(question)+'</div>';
}
const byline=(action="")=>'<div class="by"><img src="/mark.svg" alt="">DocEcho'+action+'</div>';
function turn(t,i){
  const answer=formatReply(t.answer,t.sources.length);
  const singleBlock=answer.blocks.length===1&&answer.text===answer.blocks[0].trim();
  const copy=t.mode==="Chat"&&answer.text&&!singleBlock?'<button class="copy" data-copy="all" title="Copy plain text without citations">'+icon("copy")+'Copy answer</button>':"";
  const docs=chat.docs.filter(d=>t.attachments?t.attachments.includes(d.id):t.sources.some(s=>s.doc===d.id));
  const read=t.mode==="Chat"&&answer.text?'<button class="icon" data-read title="Read aloud" aria-label="Read aloud" aria-pressed="false">'+icon("speaker")+'</button>':"";
  return '<article data-turn="'+i+'">'+questionBlock(t.question,docs)+byline(copy+read)+'<div class="answer">'+answer.html+'</div>'+
   (t.sources.length?'<details '+(t.mode==="Search"?"open":"")+'><summary>'+t.sources.length+' source passage'+(t.sources.length===1?"":"s")+'</summary>'+t.sources.map((s,j)=>source(s,j+1,t.mode==="Search"?t.question:"")).join("")+'</details>':"")+
   '<small>'+esc(t.steps.join("  ·  "))+'</small></article>';
}
async function copyReply(button,turn){
  const {text,blocks}=formatReply(turn.answer,turn.sources.length);
  const value=button.dataset.copy==="all"?text:blocks[button.dataset.copy];
  try{
    await navigator.clipboard.writeText(value);
    toast("Copied to clipboard");
  }catch{
    modal("Copy text",'<p>Clipboard access is blocked. Select and copy the text below.</p><textarea class="manual-copy" readonly aria-label="Text to copy"></textarea>');
    const field=$(".manual-copy");
    field.value=value;
    field.focus();
    field.select();
  }
}
$("#history").onclick=e=>{
  if(e.target.closest(".file-card"))return files();
  if(e.target.closest(".retry"))return send(failuresByChat.get(chat.id)?.question);
  const b=e.target.closest(".cite, [data-copy], [data-read]");if(!b)return;
  const turn=chat.turns[b.closest("article").dataset.turn];
  if(b.hasAttribute("data-read"))return voice.speak(b,formatReply(turn.answer,turn.sources.length).text);
  if(b.hasAttribute("data-copy"))return copyReply(b,turn);
  const s=turn.sources[b.dataset.n-1];
  modal("Source passage",source(s,b.dataset.n));
};
function pendingTurn(work,docs){
  return '<article>'+questionBlock(work.question,docs)+byline()+
    '<div class="working" role="status"><span class="spinner" aria-hidden="true"></span>'+
    '<span id="stage">'+esc(work.label)+'…</span><span id="elapsed" aria-hidden="true"></span></div></article>';
}
function updateIndicator(work){
  const stage=$("#stage");
  if(!stage)return;
  if(stage.textContent!==work.label+"…")stage.textContent=work.label+"…";
  const elapsed=Math.floor((Date.now()-work.started)/1000);
  $("#elapsed").textContent=elapsed<60?elapsed+"s":Math.floor(elapsed/60)+"m "+elapsed%60+"s";
}
async function watchIndex(id,label){
  if(indexing.has(id))return;
  indexing.set(id,label);
  try{
    while(chat?.id===id&&!pending.has(id)){
      $("#status").textContent=indexing.get(id)+"… You can send a question now.";
      await new Promise(resolve=>setTimeout(resolve,1000));
      if(chat?.id!==id||pending.has(id))return;
      const job=await api("chats/"+id+"/progress");
      if(job?.kind==="index")indexing.set(id,job.label);
      else if(job)return;
      else{
        const updated=await api("chats/"+id);
        if(chat?.id===id&&!pending.has(id)){
          chat=updated;
          if(config.embed&&updated.docs.some(d=>d.model!==config.embed))
            toast("Keyword search is ready. DocEcho will retry indexing on your next question.");
        }
        return;
      }
    }
  }catch{
    // The question route also checks the index if progress polling is interrupted.
  }finally{
    indexing.delete(id);
    if(chat?.id===id&&!pending.has(id))$("#status").textContent="";
  }
}
async function watchJob(id,work){
  while(pending.get(id)===work){
    await new Promise(resolve=>setTimeout(resolve,800));
    if(pending.get(id)!==work)return;
    try{
      const job=await api("chats/"+id+"/progress");
      if(pending.get(id)!==work)return;
      if(job)work.label=job.label;
      else if(work.watching){
        const updated=await api("chats/"+id);
        pending.delete(id);
        if(updated.turns.length===work.previous&&updated.turns.at(-1)?.question!==work.question)
          failuresByChat.set(id,{question:work.question,error:"The request ended without a saved answer."});
        if(chat?.id===id){chat=updated;render()}
        refresh();return;
      }
    }catch{
      work.label="Reconnecting to DocEcho";
      if(work.watching){
        pending.delete(id);
        failuresByChat.set(id,{question:work.question,error:"Lost the connection to DocEcho."});
        if(chat?.id===id)render();
        return;
      }
    }
    if(chat?.id===id&&pending.get(id)===work)updateIndicator(work);
  }
}
function render(){
  voice.stop();
  nav();
  displayConfig();
  $("#memory").hidden=!chat?.turns.length;
  const docs=chat?.docs||[], work=pending.get(chat?.id);
  $("#files span").textContent=docs.length;
  const lastFiles=chat?.turns.at(-1)?.attachments||[];
  const fresh=docs.filter(d=>!lastFiles.includes(d.id));
  const error=failuresByChat.get(chat?.id);
  $("#attached").innerHTML=work?.question||error&&!work?"":[...fresh,...(work?.uploads||[])].map(fileCard).join("");
  $("#status").textContent=work?.question?"":work?.label||indexing.get(chat?.id)||"";
  $("#send").disabled=$("#add").disabled=$("#dictate").disabled=!!work;
  let history=$("#history");
  history.innerHTML=(chat?.turns||[]).map(turn).join("")+(work?.question?pendingTurn(work,docs):
    error?'<article>'+questionBlock(error.question,docs)+byline()+'<div class="failed" role="alert">'+esc(error.error)+
      ' <button class="retry outlined">Retry</button></div></article>':"");
  $("#workspace").classList.toggle("talking",!!history.innerHTML);
  if(work?.question)updateIndicator(work);
  const last=history.lastElementChild;
  if(work?.question||error)history.scrollTop=history.scrollHeight;
  else if(last)history.scrollTop+=last.getBoundingClientRect().top-history.getBoundingClientRect().top-12;
}
$("#memory").onclick=()=>{
  const turns=chat.turns.filter(t=>t.mode==="Chat");
  const old=turns.filter(t=>t.id<=chat.through).length;
  modal("Chat memory","<p>Only this conversation is used for follow-ups. Search results are excluded.</p>"+
    "<p>"+turns.length+" chat turns saved · "+old+" summarized</p>"+
    (chat.summary?'<div class="passage"><strong>Saved summary</strong><p>'+esc(chat.summary)+'</p></div>':"<p>Older turns will be summarized when the recent conversation fills its context budget.</p>")+
    "<small>The original turns remain available here. The model can also recall a related earlier turn. Check generated summaries against the sources.</small>");
};
async function choosePolicies(){
  const current=version;
  const policies=await api("policies");
  if(current!==version||!dialog.open||!$("#policies"))return;
  const rows=policies.map((name,i)=>'<label class="policy"><input type="checkbox" value="'+i+'">'+esc(name)+'</label>').join("");
  modal("Team policies",'<p>Everyone signed in on this computer can select these PDFs. Your chat keeps a copy of the version you add.</p>'+
    (rows?'<div id="policy-list">'+rows+'</div><div class="actions"><button id="all-policies">Select all</button><button id="attach-policies" class="primary" disabled>Add selected</button></div>':
     '<p>No policies available. Run <b>DocEcho Policies.cmd</b> and put only approved PDFs in the folder it opens. Your chat uploads stay private.</p>'));
  if(!rows)return;
  const boxes=[...document.querySelectorAll("#policy-list input")];
  const add=$("#attach-policies");
  $("#policy-list").onchange=()=>{add.disabled=!boxes.some(b=>b.checked)};
  $("#all-policies").onclick=()=>{boxes.forEach(b=>b.checked=true);add.disabled=false};
  add.onclick=()=>{
    dialog.close();
    upload(boxes.filter(b=>b.checked).map(b=>({name:policies[b.value],policy:true})));
  };
}
function files(){
  const docs=chat?.docs||[];
  modal("Files in this chat",docs.map(d=>'<div class="doc">'+icon("file")+'<span><strong>'+esc(d.name)+'</strong><small>'+d.count+' section'+(d.count>1?"s":"")+(d.scans?" · "+d.scans+" OCR":"")+' · '+(d.model?"Indexed with "+esc(d.model):"Keyword ready")+'</small></span><button class="icon" aria-label="Remove file">'+icon("trash")+'</button></div>').join("")+
  '<p>Add PDFs, images, DOCX, XLSX, CSV, Markdown or text files. Up to 25 MB each. Scanned pages use local OCR.</p><div class="actions"><button id="policies">Team policies</button><button class="primary" id="more">Add files</button></div>');
  $("#policies").onclick=choosePolicies;
  $("#more").onclick=()=>{dialog.close();$("#pick").click()};
  document.querySelectorAll(".doc button").forEach((b,i)=>b.onclick=()=>confirmDelete("Remove file?", "Removing "+docs[i].name+" also clears this chat’s messages and memory. Other files stay available.",async()=>{
    const id=chat.id;
    await api("chats/"+id+"?doc="+docs[i].id,undefined,"DELETE");
    const updated=await api("chats/"+id);
    failuresByChat.delete(id);
    if(chat?.id===id){chat=updated;render()}
    await refresh();
  }));
}
$("#files").onclick=$("#attached").onclick=files;
$("#local").onclick=$("#privacy").onclick=()=>modal("Private by design",
  "<p>Files are processed on this computer. Extracted text, vectors and chat history are stored locally. Each chat has its own memory.</p><p>DocEcho connects only to Ollama or LM Studio on this computer. Use downloaded models and disable cloud features in your runtime. No API key is needed.</p><p>Storage is unencrypted. Keep your original files outside synced folders for local-only use.</p>");
function displayConfig(){
  $("#models span").textContent=config.model?.split("/").slice(1).join("/")||"Select model";
  $("#mode span").textContent=mode;
  $("#mode svg").outerHTML=icon(mode==="Chat"?"chat":"search");
  input.placeholder=mode!=="Chat"?"Search for a word or phrase…":
    chat?.docs.some(d=>/\.(xlsx|csv)$/i.test(d.name))?"Ask a question or try “Total Revenue by Team”…":"Ask anything about your files…";
}
async function discover(){
  available=await api("models");
  const keys=Object.entries(available).flatMap(([p,ms])=>(ms||[]).map(m=>p+"/"+m));
  if(!config.saved){
    const embedding=/embed|bge-|e5-|minilm/i;
    const preferred=["Ollama/qwen3:4b-instruct","Ollama/qwen3:1.7b"];
    config.model=preferred.find(k=>keys.includes(k))||keys.find(k=>!embedding.test(k))||"";
    config.embed=keys.find(k=>k==="Ollama/all-minilm:latest")||keys.find(k=>embedding.test(k))||"";
  }
  displayConfig();
  return keys;
}
function preload(){
  if(!config.preload||!config.model?.startsWith("Ollama/")||mode!=="Chat")return;
  api("models/preload",{model:config.model,context:config.context})
    .catch(()=>toast("Preloading failed. DocEcho will try again when you send a question."));
}
async function settings(){
  modal("Local models","<p>Checking Ollama and LM Studio…</p>");
  const keys=await discover();
  if(!dialog.open||!$("#modal").textContent.includes("Checking Ollama"))return;
  const options=(k,label)=>'<option value="">'+label+'</option>'+[...new Set([...keys,config[k]])].filter(Boolean).map(m=>'<option value="'+esc(m)+'" '+(config[k]===m?"selected":"")+'>'+esc(m)+(keys.includes(m)?"":" (offline)")+'</option>').join("");
  modal("Local models",Object.entries(available).map(([p,ms])=>'<small>'+esc(p)+' · '+(ms?ms.length+" local models":"Server offline")+'</small>').join("")+
    (!keys.length?'<p>Start Ollama on port 11434 or LM Studio’s local server on port 1234 with downloaded models. Refresh to connect. Search works without a model.</p>':"")+
    '<label for="llm">Chat model</label><select id="llm">'+options("model","Select a model")+'</select>'+
    '<label for="emb">Embedding model</label><select id="emb">'+options("embed","Keyword search only")+'</select><small>Indexing starts after uploads and retries on demand.</small>'+
    '<label for="ctx">Context window</label><select id="ctx">'+[4096,8192,16384,32768].map(c=>'<option value="'+c+'" '+(c===(config.context||4096)?"selected":"")+'>'+c+' tokens</option>').join("")+
    '</select><small>Choose a size supported by your loaded model.</small><label><input type="checkbox" id="ocr" '+(config.ocr?"checked":"")+'> Force OCR on all imported PDF pages</label>'+
    '<label><input type="checkbox" id="preload" '+(config.preload?"checked":"")+'> Preload Ollama chat model on open</label><small>Uses RAM while idle. Skipped during active requests.</small>'+
    '<div class="actions"><button id="reload">Refresh</button><button class="primary" id="save">Save settings</button></div>');
  $("#reload").onclick=settings;
  $("#save").onclick=()=>{
    config={model:$("#llm").value,embed:$("#emb").value,context:Number($("#ctx").value),ocr:$("#ocr").checked,preload:$("#preload").checked,saved:true};
    localStorage.setItem(preferences,JSON.stringify(config));
    mode=config.model?"Chat":"Search";displayConfig();dialog.close();preload();
  };
}
$("#models").onclick=$("#settings").onclick=settings;
$("#mode").onclick=()=>{
  modal("Choose mode",'<button class="choice" id="chatmode">'+icon("chat")+'<span>Chat<small>Generate answers with a local model</small></span></button><button class="choice" id="searchmode">'+icon("search")+'<span>Search<small>Read matching excerpts directly</small></span></button>');
  for(const m of ["Chat","Search"])$("#"+m.toLowerCase()+"mode").onclick=()=>{mode=m;dialog.close();displayConfig();input.focus()};
};
$("#add").onclick=()=>$("#pick").click();
$("#pick").onchange=e=>{upload([...e.target.files]);e.target.value=""};
async function upload(files){
  if(!files.length||pending.has(chat?.id))return;
  const selected=chat?.id,token=version,ocr=config.ocr,embed=config.embed;
  const uploads=files.map(file=>({name:file.name,state:"Queued"}));
  pending.set(selected,{label:"Preparing files…",uploads});render();
  let id=selected;
  try{
    if(!id){
      const created=await api("chats",{});id=created.id;
      pending.delete(selected);
      if(token===version){chat=created;sessionStorage.setItem("docecho.chat",id)}
    }
    const failures=[];
    for(const [i,file] of files.entries()){
      uploads[i].state="Reading…";
      pending.set(id,{label:"Reading file "+(i+1)+" of "+files.length,uploads:uploads.slice(i)});
      if(chat?.id===id)render();
      try{
        if(file.size>25*1024**2)throw Error("File exceeds 25 MB.");
        const updated=file.policy?await api("chats/"+id+"/policies?name="+encodeURIComponent(file.name),{}):
          await api("chats/"+id+"/files?name="+encodeURIComponent(file.name)+"&ocr="+!!ocr,file,"POST",true);
        if(chat?.id===id)chat=updated;
      }catch(e){failures.push(file.name+" — "+e.message)}
    }
    if(embed&&failures.length<files.length){
      try{
        await api("chats/"+id+"/index",{embed});
      }catch{
        toast("Keyword search is ready. Indexing will retry on your next question.");
      }
    }
    if(failures.length)toast(failures.join(" · "));
    else if(!config.model){mode="Search";displayConfig();toast("Files ready. Search now or select a chat model.")}
  }finally{
    pending.delete(id);
    if(embed&&chat?.id===id&&chat.docs.some(d=>d.model!==embed))watchIndex(id,"Preparing search index");
    render();await refresh();
  }
}
document.ondragover=e=>{e.preventDefault();if(!dialog.open)document.body.classList.add("drag")};
document.ondragleave=e=>{if(!e.relatedTarget)document.body.classList.remove("drag")};
document.ondrop=e=>{e.preventDefault();document.body.classList.remove("drag");if(session&&!dialog.open)upload([...e.dataTransfer.files])};
async function send(retryQuestion){
  if(!$("#dictation").hidden)return;
  voice.stop();
  const id=chat?.id,question=retryQuestion||input.value.trim();
  if(pending.has(id))return;
  if(!chat?.docs.length){$("#pick").click();return}
  if(!question){input.focus();return}
  if(mode==="Chat"&&!config.model){settings();return}
  const work={question,label:"Preparing your request",started:Date.now()};
  pending.set(id,work);failuresByChat.delete(id);
  if(!retryQuestion||input.value.trim()===question)input.value="";
  render();watchJob(id,work);
  try{
    const updated=await api("chats/"+id+"/ask",{question,mode,model:config.model,embed:config.embed,context:config.context});
    if(chat?.id===id)chat=updated;
  }catch(e){
    if(chat?.id===id&&!input.value)input.value=question;
    else if(!drafts.get(id))drafts.set(id,question);
    failuresByChat.set(id,{question,error:e.message});
  }finally{
    pending.delete(id);if(chat?.id===id)render();await refresh();
  }
}
$("#send").onclick=()=>send();
input.onkeydown=e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing){e.preventDefault();send()}};
document.querySelectorAll("#suggestions button").forEach((b,i)=>b.onclick=()=>{
  input.value=["Summarize the main ideas in my files.","Compare these files. Where do they agree and differ?","What are the key takeaways from my documents?"][i];
  mode="Chat";displayConfig();input.focus();
});
if(session){
  setTimeout(lock, Math.max(0,session.until-Date.now()));
  $("#logout").textContent="Sign out · "+session.name;
  refresh().then(()=>{
  document.body.classList.remove("locked");
  displayConfig();discover().then(preload);
  const id=sessionStorage.getItem("docecho.chat");
  if(!version&&id&&list.some(c=>c.id===id))switchChat(id);
  }).catch(err=>{$("#login-error").textContent=err.message});
}
