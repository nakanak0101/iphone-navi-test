(function(root,factory){
  const api=factory();
  if(typeof module==="object"&&module.exports)module.exports=api;
  if(root)root.NaviOfflineCatalogAdapter=api;
})(typeof window!=="undefined"?window:globalThis,function(){
  "use strict";

  const HASH_RE=/^[a-f0-9]{64}$/i;

  function normalizeCatalog(catalog,region,options){
    const opts=options||{};
    if(!catalog||catalog.schemaVersion!==1||!catalog.regions||typeof catalog.regions!=="object")
      throw new TypeError("Unsupported regional catalog schema");
    if(typeof region!=="string"||!region)throw new TypeError("Region is required");
    const pkg=catalog.regions[region];
    if(!pkg||pkg.status!=="ready")throw new Error(pkg&&pkg.message?pkg.message:"Region package is not ready");
    if(pkg.region!==region||typeof pkg.version!=="string"||!pkg.version||
       !Array.isArray(pkg.files)||pkg.files.length===0)
      throw new TypeError("Invalid ready-region package definition");

    const baseUrl=opts.baseUrl||(typeof location!=="undefined"?location.href:null);
    if(!baseUrl)throw new TypeError("A base URL is required");
    const base=new URL(baseUrl);
    if(base.protocol!=="https:"&&base.protocol!=="http:")
      throw new TypeError("Base URL must use HTTP(S)");
    const suppliedHashes=opts.sha256ByKey||{};
    const seen=new Set();
    const files=pkg.files.map(file=>{
      if(!file||typeof file.key!=="string"||!file.key||seen.has(file.key)||
         typeof file.name!=="string"||!file.name||
         typeof file.url!=="string"||!file.url||
         !Number.isSafeInteger(file.bytes)||file.bytes<=0)
        throw new TypeError("Invalid or duplicate regional file entry");
      seen.add(file.key);
      const url=new URL(file.url,base);
      if(url.origin!==base.origin||url.protocol!==base.protocol)
        throw new TypeError("Regional package files must be same-origin HTTP(S) resources");
      const hash=file.sha256||suppliedHashes[file.key];
      if(typeof hash!=="string"||!HASH_RE.test(hash))
        throw new TypeError("Missing trusted SHA-256 for regional file: "+file.key);
      return Object.freeze({
        key:file.key,size:file.bytes,sha256:hash.toLowerCase(),
        name:file.name,type:file.type||"application/octet-stream",
        url:url.href
      });
    });
    return Object.freeze({
      region,version:pkg.version,
      files:Object.freeze(files)
    });
  }

  function createAdapter(options){
    const opts=options||{};
    const repository=opts.repository;
    const fetcher=opts.fetcher;
    if(!repository||typeof repository.stageAndCommit!=="function")
      throw new TypeError("Offline package repository is required");
    if(!fetcher||typeof fetcher.fetchFile!=="function")
      throw new TypeError("Resumable HTTP fetcher is required");

    function manifest(catalog,region,overrides){
      return normalizeCatalog(catalog,region,{
        baseUrl:(overrides&&overrides.baseUrl)||opts.baseUrl,
        sha256ByKey:Object.assign({},opts.sha256ByKey||{},overrides&&overrides.sha256ByKey||{})
      });
    }
    async function install(catalog,region,generation,settings){
      const config=settings||{};
      const pkg=manifest(catalog,region,config);
      return repository.stageAndCommit(pkg,generation,
        (file,context)=>fetcher.fetchFile(file,{
          region:pkg.region,generation,url:file.url,signal:context&&context.signal,
          checkpoint:context&&context.checkpoint
        }),config);
    }
    return Object.freeze({manifest,install});
  }

  return Object.freeze({normalizeCatalog,createAdapter});
});
