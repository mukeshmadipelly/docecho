// Only generate our own tags. Model text, HTML, image URLs and links stay inert.
export const esc = s => String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));

function inline(line, count) {
  let html="", text="", offset=0;
  const add=value=>{html+=esc(value);text+=value};
  const tokens=/`([^`\n]+)`|(\*\*|__)(\S(?:.*?\S)?)\2|(?<!\*)\*([^*\s](?:[^*]*?[^*\s])?)\*|\[([1-9])\]/g;
  for(const match of line.matchAll(tokens)){
    add(line.slice(offset,match.index));
    const [raw,code,,bold,italic,ref]=match;
    if(code){
      html+="<code>"+esc(code)+"</code>";
      text+=code;
    }else if(bold||italic){
      const tag=bold?"strong":"em";
      const inner=inline(bold||italic,count);
      html+="<"+tag+">"+inner.html+"</"+tag+">";
      text+=inner.text;
    }else if(ref<=count){
      html+='<button class="cite" aria-label="Source '+ref+'" data-n="'+ref+'">'+raw+'</button>';
      // Keep the separator between words but remove spaces before punctuation.
      if(!/[\p{L}\p{N}]/u.test(line[match.index+raw.length]||""))text=text.trimEnd();
    }else add(raw);
    offset=match.index+raw.length;
  }
  add(line.slice(offset));
  return {html,text};
}

export function formatReply(answer, count){
  const lines=answer.replace(/\r\n?/g,"\n").split("\n");
  const blocks=[], plain=[];
  let html="", group="";
  function groupBy(tag,start=""){
    if(tag===group)return;
    if(group)html+="</"+group+">";
    group=tag;
    if(group)html+="<"+group+start+">";
  }
  for(let i=0;i<lines.length;i++){
    const line=lines[i], trimmed=line.trim();
    const fence=trimmed.match(/^```\s*([\w.+#-]*)$/);
    if(fence){
      groupBy("");
      const body=[];
      while(++i<lines.length && !/^```(?:\s*\[\d\])*\s*$/.test(lines[i].trim()))body.push(lines[i]);
      const lang=fence[1], prose=/^(text|plain|plaintext|txt)$/i.test(lang);
      // Small models sometimes omit the closing fence or put sources on it.
      let refs=lines[i]?.trim().slice(3).trim()||"";
      if(prose && /^(?:\s*\[\d\])+\s*$/.test(body.at(-1))){
        refs=body.pop()+" "+refs;
      }
      const value=body.join("\n");
      const content=prose?inline(value,count):{text:value,html:esc(value)};
      if(prose)content.text=content.text.replace(/[ \t]+$/gm,"").trim();
      const index=blocks.push(content.text)-1;
      plain.push(content.text);
      html+='<section class="snippet"><div class="snippet-bar">'+(prose?"Ready to paste":esc(lang)||"Text")+
        '<button class="copy" data-copy="'+index+'">'+(prose||!lang?"Copy text":"Copy code")+'</button></div>'+
        (prose?'<div class="draft">'+content.html+'</div>':'<pre><code>'+content.html+'</code></pre>')+'</section>';
      if(refs)html+="<p>"+inline(refs,count).html+"</p>";
      continue;
    }
    if(!trimmed){
      groupBy("");
      plain.push("");
      continue;
    }
    const heading=trimmed.match(/^#{1,6}\s+(.+)$/);
    const item=trimmed.match(/^([-*+•]|(\d{1,6})[.)])\s+(.+)$/);
    const content=inline(heading?.[1]||item?.[3]||line,count);
    if(heading){
      groupBy("");
      html+="<h3>"+content.html+"</h3>";
    }else if(item){
      groupBy(item[2]?"ol":"ul",item[2]?' start="'+item[2]+'"':"");
      html+="<li>"+content.html+"</li>";
    }else{
      if(group==="p")html+="<br>";
      groupBy("p");
      html+=content.html;
    }
    if(content.text.trim())plain.push((item?(item[2]?item[1]:"•")+" ":"")+content.text.trimEnd());
  }
  groupBy("");
  return {html, text:plain.join("\n").trim(), blocks};
}
