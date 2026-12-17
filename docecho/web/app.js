"use strict";
const $ = s => document.querySelector(s);
const paths = {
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
const esc = s => String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
let config = JSON.parse(localStorage.getItem("dm.settings")||"{}");
let mode="Chat", chat=null, list=[], available={}, toastTimer, version=0;
const pending = new Map(), drafts = new Map(), dialog=$("dialog"), input=$("#query");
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

async function api(url, data, method, raw=false) {
  const headers={"X-DocEcho":"local"};
  if(!raw) headers["Content-Type"]="application/json";
  const res=await fetch("/api/"+url,{method:method||(data?"POST":"GET"),headers,body:raw?data:JSON.stringify(data)});
  if(!res.ok){
    let err=await res.json().catch(()=>({}));
    throw Error(typeof err.detail==="string"?err.detail:"Request failed. Please retry.");
  }
  return res.json();
}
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
      drafts.delete(c.id);
      if(chat?.id===c.id)await switchChat(null);
      await refresh();
    });
  });
}
$("#find").oninput=nav;
async function refresh(){list=await api("chats");nav()}
async function switchChat(id){
  const token=++version;
  drafts.set(chat?.id,input.value);
  const next=id?await api("chats/"+id):null;
  if(token!==version)return;
  chat=next;input.value=id?(drafts.get(id)||""):"";
  $("nav").scrollTop=0;
  if(mobile())showSide(false);
  render();
}
$("#new").onclick=()=>{switchChat(null);input.focus()};
function source(s,n,query=""){
  let page=["PDF","OCR"].includes(s.method)?" · p. "+s.page:s.method==="Sheet"?" · "+s.page:"";
  const terms=query.match(/[\p{L}\p{N}]+/gu)?.slice(0,32);
  const text=terms?s.body.split(new RegExp("("+terms.join("|")+")","giu")).map((t,i)=>i%2?"<mark>"+esc(t)+"</mark>":esc(t)).join(""):esc(s.body);
  return '<div class="passage"><strong>['+n+'] '+esc(s.name)+'</strong> · '+esc(s.method)+page+'<p>'+text+'</p></div>';
}
function turn(t,i){
  let answer=esc(t.answer).replace(/\[(\d+)\]/g,(m,n)=>t.sources[n-1]?'<button class="cite" data-turn="'+i+'" data-n="'+n+'">'+m+'</button>':m);
  return '<article><div class="question">'+esc(t.question)+'</div><div class="by"><img src="/mark.svg" alt="">DocEcho</div><div class="answer">'+answer+'</div>'+
   (t.sources.length?'<details '+(t.mode==="Search"?"open":"")+'><summary>'+t.sources.length+' source passage'+(t.sources.length===1?"":"s")+'</summary>'+t.sources.map((s,j)=>source(s,j+1,t.mode==="Search"?t.question:"")).join("")+'</details>':"")+
   '<small>'+esc(t.steps.join("  ·  "))+'</small></article>';
}
$("#history").onclick=e=>{
  const b=e.target.closest(".cite");if(!b)return;
  const s=chat.turns[b.dataset.turn].sources[b.dataset.n-1];
  modal("Source passage",source(s,b.dataset.n));
};
function render(){
  nav();
  $("#memory").hidden=!chat?.turns.length;
  const docs=chat?.docs||[], work=pending.get(chat?.id);
  $("#files span").textContent=docs.length;
  $("#attached").innerHTML=docs.slice(0,3).map(d=>'<button title="'+esc(d.name)+'">'+esc(d.name)+'</button>').join("")+(docs.length>3?'<button>+'+(docs.length-3)+'</button>':"");
  $("#status").textContent=work?.label||"";
  $("#send").disabled=$("#add").disabled=!!work;
  let history=$("#history");
  history.innerHTML=(chat?.turns||[]).map(turn).join("")+(work?.question?'<div class="question">'+esc(work.question)+'</div>':"");
  $("#workspace").classList.toggle("talking",!!history.innerHTML);
  const last=history.lastElementChild;
  if(last)history.scrollTop+=last.getBoundingClientRect().top-history.getBoundingClientRect().top-12;
}
$("#memory").onclick=()=>{
  const turns=chat.turns.filter(t=>t.mode==="Chat");
  const old=turns.filter(t=>t.id<=chat.through).length;
  modal("Chat memory","<p>Only this conversation is used for follow-ups. Search results are excluded.</p>"+
    "<p>"+turns.length+" chat turns saved · "+old+" summarized</p>"+
    (chat.summary?'<div class="passage"><strong>Saved summary</strong><p>'+esc(chat.summary)+'</p></div>':"<p>Older turns will be summarized when the recent conversation fills its context budget.</p>")+
    "<small>The original turns remain available here. The model can also recall a related earlier turn. Check generated summaries against the sources.</small>");
};
function files(){
  const docs=chat?.docs||[];
  modal("Files in this chat",docs.map(d=>'<div class="doc">'+icon("file")+'<span><strong>'+esc(d.name)+'</strong><small>'+d.count+' section'+(d.count>1?"s":"")+(d.scans?" · "+d.scans+" OCR":"")+' · '+(d.model?"Indexed with "+esc(d.model):"Keyword ready")+'</small></span><button class="icon" aria-label="Remove file">'+icon("trash")+'</button></div>').join("")+
  '<p>Add PDFs, images, DOCX, XLSX, CSV, Markdown or text files. Up to 25 MB each. Scanned pages use local OCR.</p><button class="primary" id="more">Add files</button>');
  $("#more").onclick=()=>{dialog.close();$("#pick").click()};
  document.querySelectorAll(".doc button").forEach((b,i)=>b.onclick=()=>confirmDelete("Remove file?", "Removing "+docs[i].name+" also clears this chat’s messages and memory. Other files stay available.",async()=>{
    const id=chat.id;
    await api("chats/"+id+"?doc="+docs[i].id,undefined,"DELETE");
    const updated=await api("chats/"+id);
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
  input.placeholder=mode==="Chat"?"Ask anything about your files…":"Search for a word or phrase…";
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
async function settings(){
  modal("Local models","<p>Checking Ollama and LM Studio…</p>");
  const keys=await discover();
  if(!dialog.open||!$("#modal").textContent.includes("Checking Ollama"))return;
  const options=(k,label)=>'<option value="">'+label+'</option>'+[...new Set([...keys,config[k]])].filter(Boolean).map(m=>'<option value="'+esc(m)+'" '+(config[k]===m?"selected":"")+'>'+esc(m)+(keys.includes(m)?"":" (offline)")+'</option>').join("");
  modal("Local models",Object.entries(available).map(([p,ms])=>'<small>'+esc(p)+' · '+(ms?ms.length+" local models":"Server offline")+'</small>').join("")+
    (!keys.length?'<p>Start Ollama on port 11434 or LM Studio’s local server on port 1234 with downloaded models. Refresh to connect. Search works without a model.</p>':"")+
    '<label for="llm">Chat model</label><select id="llm">'+options("model","Select a model")+'</select>'+
    '<label for="emb">Embedding model</label><select id="emb">'+options("embed","Keyword search only")+'</select><small>Semantic indexing runs on the next question or search.</small>'+
    '<label for="ctx">Context window</label><select id="ctx">'+[4096,8192,16384,32768].map(c=>'<option value="'+c+'" '+(c===(config.context||4096)?"selected":"")+'>'+c+' tokens</option>').join("")+
    '</select><small>Choose a size supported by your loaded model.</small><label><input type="checkbox" id="ocr" '+(config.ocr?"checked":"")+'> Force OCR on all imported PDF pages</label>'+
    '<div class="actions"><button id="reload">Refresh</button><button class="primary" id="save">Save settings</button></div>');
  $("#reload").onclick=settings;
  $("#save").onclick=()=>{
    config={model:$("#llm").value,embed:$("#emb").value,context:Number($("#ctx").value),ocr:$("#ocr").checked,saved:true};
    localStorage.setItem("dm.settings",JSON.stringify(config));
    mode=config.model?"Chat":"Search";displayConfig();dialog.close();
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
  const selected=chat?.id,token=version,ocr=config.ocr;
  pending.set(selected,{label:"Preparing files…"});render();
  let id=selected;
  try{
    if(!id){
      const created=await api("chats",{});id=created.id;
      pending.delete(selected);
      if(token===version)chat=created;
    }
    const failures=[];
    for(const [i,file] of files.entries()){
      pending.set(id,{label:"Reading "+(i+1)+" of "+files.length+" · "+file.name});
      if(chat?.id===id)render();
      try{
        if(file.size>25*1024**2)throw Error("File exceeds 25 MB.");
        const updated=await api("chats/"+id+"/files?name="+encodeURIComponent(file.name)+"&ocr="+!!ocr,file,"POST",true);
        if(chat?.id===id)chat=updated;
      }catch(e){failures.push(file.name+" — "+e.message)}
    }
    if(failures.length)toast(failures.join(" · "));
    else if(!config.model){mode="Search";displayConfig();toast("Files ready. Search now or select a chat model.")}
  }finally{
    pending.delete(id);render();await refresh();
  }
}
document.ondragover=e=>{e.preventDefault();if(!dialog.open)document.body.classList.add("drag")};
document.ondragleave=e=>{if(!e.relatedTarget)document.body.classList.remove("drag")};
document.ondrop=e=>{e.preventDefault();document.body.classList.remove("drag");if(!dialog.open)upload([...e.dataTransfer.files])};
async function send(){
  const id=chat?.id,question=input.value.trim();
  if(pending.has(id))return;
  if(!chat?.docs.length){$("#pick").click();return}
  if(!question){input.focus();return}
  if(mode==="Chat"&&!config.model){settings();return}
  const indexing=config.embed&&chat.docs.some(d=>d.model!==config.embed);
  pending.set(id,{question,label:indexing?"Building the semantic index and searching…":mode==="Chat"?"Searching your files and writing an answer…":"Searching your files…"});
  input.value="";render();
  try{
    const updated=await api("chats/"+id+"/ask",{question,mode,model:config.model,embed:config.embed,context:config.context});
    if(chat?.id===id)chat=updated;
  }catch(e){
    if(chat?.id===id&&!input.value)input.value=question;
    else if(!drafts.get(id))drafts.set(id,question);
    toast(e.message);
  }finally{
    pending.delete(id);render();await refresh();
  }
}
$("#send").onclick=send;
input.onkeydown=e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing){e.preventDefault();send()}};
document.querySelectorAll("#suggestions button").forEach((b,i)=>b.onclick=()=>{
  input.value=["Summarize the main ideas in my files.","Compare these files. Where do they agree and differ?","What are the key takeaways from my documents?"][i];
  mode="Chat";displayConfig();input.focus();
});
displayConfig();refresh();discover();
