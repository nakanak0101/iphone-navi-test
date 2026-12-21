#!/usr/bin/env python3
from pathlib import Path
import argparse

def patch(source: str) -> str:
    marker='  async function ensureSearchData(region){'
    if marker in source:
        required=(
            'searchDataPromise',
            'activeSearchRecords',
            'searchDataGeneration',
            'if(searchDataRegion!==region||searchDataGeneration!==generation)return false;',
            'async function routeTo(destination)',
            'async function startDemo()',
            'for(let i=0;i<addresses.length;i++)pois.push(addresses[i]);',
            'activeSearchRecords=pois;',
            'if(poiBlob){',
            '    try{\n    let result=null;',
            '    }catch(error){',
            '目的地検索またはルート計算に失敗しました:'
        )
        missing=[item for item in required if item not in source]
        if 'activePois' in source or 'activeAddresses' in source:
            missing.append('legacy POI/address arrays still retained')
        if missing:
            raise ValueError('partial lazy-load patch: '+', '.join(missing))
        return source

    old_decl='  let graph=NaviGraph, activePois=[], activeAddresses=[], destinationSnaps=[];'
    new_decl='  let graph=NaviGraph, activeSearchRecords=[], destinationSnaps=[];\n  let searchDataRegion=null, searchDataPromise=null, routeRequestId=0, searchDataGeneration=0;'
    if source.count(old_decl)!=1:
        raise ValueError('unique app state anchor not found')
    source=source.replace(old_decl,new_decl,1)

    old_eager='''    const poiBlob=await NaviDataManager.getAsset(region,region+"-poi");
    activePois=poiBlob?JSON.parse(await decodePackageJSON(poiBlob)):[];
    const addressBlob=await NaviDataManager.getAsset(region,region+"-addresses");
    activeAddresses=addressBlob?JSON.parse(await decodePackageJSON(addressBlob)):[];'''
    new_eager='''    // Search payloads are loaded on first explicit destination lookup, not during map boot.
    activeSearchRecords=[];
    searchDataRegion=region;searchDataPromise=null;searchDataGeneration++;routeRequestId++;'''
    if source.count(old_eager)!=1:
        raise ValueError('unique eager POI/address load block not found')
    source=source.replace(old_eager,new_eager,1)

    add_func='''  async function ensureSearchData(region){
    if(searchDataRegion!==region){
      activeSearchRecords=[];
      searchDataRegion=region;searchDataPromise=null;searchDataGeneration++;
    }
    if(searchDataPromise)return searchDataPromise;
    const generation=searchDataGeneration;
    const task=(async()=>{
      let poiBlob=null,poiText=null,pois=[];
      poiBlob=await NaviDataManager.getAsset(region,region+"-poi");
      // Preserve the previous behavior: an absent POI file still permits address-only search.
      if(poiBlob){
        poiText=await decodePackageJSON(poiBlob);
        pois=JSON.parse(poiText);
      }
      poiText=null;poiBlob=null;
      if(!Array.isArray(pois))throw new Error("施設検索データの形式が不正です");
      let addressBlob=null,addressText=null;
      addressBlob=await NaviDataManager.getAsset(region,region+"-addresses");
      if(addressBlob){
        addressText=await decodePackageJSON(addressBlob);
        let addresses=JSON.parse(addressText);
        addressText=null;addressBlob=null;
        if(!Array.isArray(addresses))throw new Error("住所検索データの形式が不正です");
        // Append in-place so we retain one search array instead of POI + address + concat arrays.
        for(let i=0;i<addresses.length;i++)pois.push(addresses[i]);
        addresses=null;
      }
      if(searchDataRegion!==region||searchDataGeneration!==generation)return false;
      activeSearchRecords=pois;
      return true;
    })();
    searchDataPromise=task;
    try{return await task;}
    catch(error){if(searchDataPromise===task)searchDataPromise=null;throw error;}
  }
'''
    anchor='  function status(t){$("statusLine").textContent=t}\n'
    if source.count(anchor)!=1:
        raise ValueError('status function anchor not unique')
    source=source.replace(anchor,add_func+anchor,1)

    old_route_start='  function routeTo(destination){'
    new_route_start='  async function routeTo(destination){\n    try{'
    if source.count(old_route_start)!=1:
        raise ValueError('unique routeTo function declaration not found')
    source=source.replace(old_route_start,new_route_start,1)

    old_route='''      const hits=NaviOSMGraph.searchName(activePois.concat(activeAddresses),destination,1);'''
    new_route='''      const requestId=++routeRequestId, routeGraph=graph, routeRegion=graph.region;
      status("目的地検索データを読み込み中…");
      try{
        const loaded=await ensureSearchData(routeRegion);
        if(!loaded||requestId!==routeRequestId||graph!==routeGraph||graph.region!==routeRegion)return;
      }catch(error){
        if(requestId===routeRequestId)status("目的地検索データを読み込めませんでした。再試行してください: "+error.message);
        return;
      }
      if(requestId!==routeRequestId||graph!==routeGraph||graph.region!==routeRegion)return;
      const hits=NaviOSMGraph.searchName(activeSearchRecords,destination,1);'''
    if source.count(old_route)!=1:
        raise ValueError('unique searchName call not found')
    source=source.replace(old_route,new_route,1)

    old_route_end='''    activeRoute=result;renderActiveRoute(true);
  }
  function updateProgressGuidance'''
    new_route_end='''    activeRoute=result;renderActiveRoute(true);
    }catch(error){
      status("目的地検索またはルート計算に失敗しました: "+(error?.message||String(error)));
    }
  }
  function updateProgressGuidance'''
    if source.count(old_route_end)!=1:
        raise ValueError('unique routeTo closing boundary not found')
    source=source.replace(old_route_end,new_route_end,1)

    old_demo='  function startDemo(){\n    stopDemo();if(!activeRoute)routeTo("千葉駅");'
    new_demo='  async function startDemo(){\n    stopDemo();if(!activeRoute)await routeTo("千葉駅");'
    if source.count(old_demo)!=1:
        raise ValueError('unique demo start call site not found')
    source=source.replace(old_demo,new_demo,1)
    return source

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--app-dir',type=Path,required=True)
    app=p.parse_args().app_dir
    f=app/'js/app.js'
    old=f.read_text(encoding='utf-8')
    new=patch(old)
    if new!=old:
        f.write_text(new,encoding='utf-8',newline='\n')
    print('POI/address lazy load patch '+('applied' if new!=old else 'already applied'))

if __name__=='__main__':
    main()
