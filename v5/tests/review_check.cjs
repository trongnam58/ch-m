// Exercise the offline rendering and actual form handler without a network or a browser.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const html=fs.readFileSync(process.argv[2],"utf8");
const payload=html.match(/id="payload" type="application\/json">([\s\S]+?)<\/script>/)[1];
const code=html.match(/<script>\s*([\s\S]+?)<\/script>/)[1];
const nodes={};
class Element{
  constructor(){this.children=[];this.value="";this.textContent=""}
  appendChild(e){this.children.push(e)}
  replaceChildren(){this.children=[];this.value=""}
  click(){this.clicked=true}
}
for(const [,id] of html.matchAll(/\sid="([a-z]+)"/g))nodes[id]=new Element();
nodes.payload.textContent=payload;
nodes.scope.value="supported";
const doc={getElementById:id=>nodes[id],createElement:()=>new Element()};
let data;
const url={createObjectURL:blob=>{data=blob;return "blob:test"},revokeObjectURL:()=>{}};
vm.runInNewContext(code,{document:doc,Blob,URL:url,setTimeout:fn=>fn()});
const {records,summary}=JSON.parse(payload);
for(let i=0;i<records.length;i++){
  nodes.case.value=i;
  for(const scope of ["supported","observed","status"]){
    nodes.scope.value=scope;
    nodes.scope.onchange();
    assert.equal(nodes.rules.children.length,22);
    assert.equal(nodes.events.children.length,records[i].events.length);
  }
}
nodes.case.value=0;
nodes.filter.value="UNKNOWN";
nodes.filter.onchange();
assert.equal(nodes.rules.children.length,Object.values(records[0].rules).filter(x=>x.status==="UNKNOWN").length);
if(!summary.simulation){
  const i=records.findIndex(r=>r.missing.length);
  if(i<0){
    assert.ok(nodes.form.hidden);
    console.log("OK",records.length,"cases with no editable fields");
    process.exit(0);
  }
  nodes.case.value=i;
  nodes.case.onchange();
  const index=process.argv[3]?records[i].missing.findIndex(x=>x.binding):0;
  nodes.missing.value=String(index);
  nodes.missing.onchange();
  const m=records[i].missing[index];
  nodes.value.value=m.binding?"420.0":m.field==="Selected"?"false":m.field==="OfferID"?"example":"23";
  nodes.document.value="manual";
  nodes.reviewer.value="P007";
  nodes.form.onsubmit({preventDefault:()=>{}});
  assert.ok(data);
  data.text().then(text=>{
    const [reply]=JSON.parse(text);
    assert.equal(reply.revision,records[i].revision);
    assert.equal(reply.event,m.event);
    assert.equal(reply.document,"manual");
    assert.equal(reply.reviewer,"P007");
    assert.equal(reply.case,records[i].case);
    if(m.binding){
      assert.equal(reply.commitment,m.binding.commitment);
      assert.equal(reply.issuer,m.binding.issuer);
    }else assert.equal(reply.status,"pending");
    if(process.argv[3])fs.writeFileSync(process.argv[3],text);
  });
}
console.log("OK",records.length,"cases");
