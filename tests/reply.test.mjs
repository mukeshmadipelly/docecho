import test from "node:test";
import assert from "node:assert/strict";
import {formatReply} from "../docecho/web/reply.js";

test("old answers render emphasis, lists, and source buttons and copy as plain text",()=>{
  const title="Improvement Strategy (using only exact facts from excerpts):";
  const reply=formatReply("**"+title+"**\n\n* Highlight *design* [1].\n- **Show results [2]**",2);
  assert.ok(reply.html.includes("<strong>"+title+"</strong>"));
  assert.match(reply.html,/<ul><li>Highlight <em>design<\/em>/);
  assert.equal(reply.html.match(/class="cite"/g).length,2);
  assert.equal(reply.text,title+"\n\n• Highlight design.\n• Show results");
  assert.equal(formatReply("**When**: Friday  \n**Where**: Birch Hall [1]",1).text,"When: Friday\nWhere: Birch Hall");
});

test("draft copy excludes commentary, fences, and references, including misplaced ones",()=>{
  const reply=formatReply("## Invitation\r\n```text\r\nHello,\r\n\r\nJoin **Juniper** [1].\r\n```\r\n[1] [2]",2);
  assert.deepEqual(reply.blocks,["Hello,\n\nJoin Juniper."]);
  assert.equal(reply.text,"Invitation\nHello,\n\nJoin Juniper.");
  assert.match(reply.html,/data-copy="0">Copy text/);
  assert.match(reply.html,/data-n="2"/);
});

test("Qwen drafts with missing or misplaced closing fences still copy cleanly",()=>{
  for(const ending of ["[1]","``` [1]","[1]\n```"]){
    const reply=formatReply("```text\nJoin us at noon.\n"+ending,1);
    assert.deepEqual(reply.blocks,["Join us at noon."]);
    assert.match(reply.html,/<\/section><p><button class="cite"/);
  }
});

test("code remains literal and can be copied separately",()=>{
  const code="  a[1] = b ** 2 < 5";
  const reply=formatReply("Use `a[1]` [1]\n```js\n"+code+"\n```",1);
  assert.equal(reply.text,"Use a[1]\n"+code);
  assert.deepEqual(reply.blocks,[code]);
  assert.equal(reply.html.match(/class="cite"/g).length,1);
  assert.match(reply.html,/&lt; 5/);
});

test("untrusted markup remains inert and ordinary punctuation survives",()=>{
  const input='**<img src=x onerror=alert(1)>** [x](javascript:test)\n```text\n</div><script>bad</script>\n```';
  assert.doesNotMatch(formatReply(input,1).html,/<(?:img|script|a)\b/);
  assert.equal(formatReply("3 * 4 = 12 [7]",1).text,"3 * 4 = 12 [7]");
});
