const assert=require("node:assert/strict");

function createLoader(loadAsset){
  const values=new Map(),pending=new Map(),counts=new Map();
  async function get(region,key){
    const id=region+":"+key;
    if(values.has(id))return values.get(id);
    if(pending.has(id))return pending.get(id);
    const task=(async()=>{
      const blob=await loadAsset(region,key);
      if(blob==null)throw new Error("missing:"+id);
      counts.set(id,(counts.get(id)||0)+1);
      const parsed=JSON.parse(blob);
      if(!Array.isArray(parsed))throw new Error("invalid:"+id);
      values.set(id,parsed);
      return parsed;
    })();
    pending.set(id,task);
    try{return await task;}
    finally{if(pending.get(id)===task)pending.delete(id);}
  }
  return {get,values,pending,counts};
}
(async()=>{
  let fetches=0;
  const loader=createLoader(async(region,key)=>{
    fetches++;await new Promise(r=>setTimeout(r,5));
    return JSON.stringify([{id:region+":"+key+":1"},{id:region+":"+key+":2"}]);
  });
  const [a,b,c]=await Promise.all([
    loader.get("chiba","poi"),loader.get("chiba","poi"),loader.get("chiba","poi")
  ]);
  assert.strictEqual(a,b);assert.strictEqual(b,c);
  assert.equal(fetches,1,"single-flight suppresses duplicate loads");
  assert.equal(loader.counts.get("chiba:poi"),1,"one parse per asset");
  assert.deepEqual(a.map(x=>x.id),["chiba:poi:1","chiba:poi:2"],"record order is stable");
  assert.strictEqual(await loader.get("chiba","poi"),a,"repeated search reuses cached data");

  let attempts=0;
  const retry=createLoader(async(region,key)=>{
    attempts++;if(attempts===1)throw new Error("temporary");
    return JSON.stringify([{id:"recovered"}]);
  });
  await assert.rejects(retry.get("chiba","addresses"),/temporary/);
  assert.equal(retry.pending.size,0,"failed task clears in-flight state");
  assert.equal((await retry.get("chiba","addresses"))[0].id,"recovered");
  assert.equal(attempts,2,"retry re-fetches once");

  const malformed=createLoader(async()=>JSON.stringify({not:"an array"}));
  await assert.rejects(malformed.get("chiba","poi"),/invalid:/);
  assert.equal(malformed.values.size,0,"malformed payload is not cached as successful");
  assert.equal(malformed.pending.size,0,"malformed payload clears in-flight state");

  console.log("PASS: single-flight, reuse, order, retry and malformed-payload contracts");
})().catch(error=>{console.error(error);process.exitCode=1;});
