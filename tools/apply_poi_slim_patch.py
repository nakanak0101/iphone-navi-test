#!/usr/bin/env python3
"""Promote search-consumed OSM tags into POI records and omit the full tags map."""
from __future__ import annotations
import argparse, os, stat, tempfile
from pathlib import Path

HELPER = '''POI_SEARCH_TAG_KEYS = (
    "alt_name", "brand", "official_name", "short_name", "old_name",
    "name:ja", "name:ja-Hira", "name:ja_kana", "operator",
    "addr:province", "addr:state", "addr:city", "addr:suburb",
    "addr:quarter", "addr:district", "addr:place", "addr:street",
    "addr:housenumber", "postcode", "addr:postcode",
)

def poi_search_fields(tags):
    return {key: tags[key] for key in POI_SEARCH_TAG_KEYS if key in tags}


'''
NODE_OLD = '''                self.pois.append({"id":str(n.id),"lon":lon,"lat":lat,"name":tags.get("name",""),
                                  "category":category,"tags":tags})'''
NODE_NEW = '''                poi={"id":str(n.id),"lon":lon,"lat":lat,"name":tags.get("name",""),
                     "category":category}
                poi.update(poi_search_fields(tags))
                self.pois.append(poi)'''
WAY_OLD = '''                    self.pois.append({"id":"way/"+str(w.id),"lon":lon,"lat":lat,
                                      "name":tags.get("name",""),"category":category,"tags":tags})'''
WAY_NEW = '''                    poi={"id":"way/"+str(w.id),"lon":lon,"lat":lat,
                         "name":tags.get("name",""),"category":category}
                    poi.update(poi_search_fields(tags))
                    self.pois.append(poi)'''

def write_atomic(path:Path,content:str)->None:
    mode=stat.S_IMODE(path.stat().st_mode)
    fd,tmp=tempfile.mkstemp(prefix=path.name+".",dir=path.parent)
    try:
        os.fchmod(fd,mode)
        with os.fdopen(fd,"w",encoding="utf-8",newline="") as stream: stream.write(content)
        os.replace(tmp,path)
    except Exception:
        try: os.unlink(tmp)
        except OSError: pass
        raise

def patch(app_dir:Path)->None:
    target=app_dir/"tools/build_region.py"
    source=target.read_text(encoding="utf-8")
    updated=source
    changed=0
    helper_marker="class Collector(osmium.SimpleHandler):"
    if "def poi_search_fields(tags):" not in updated:
        if updated.count(helper_marker)!=1: raise SystemExit("Could not locate unique Collector class anchor")
        updated=updated.replace(helper_marker,HELPER+helper_marker,1)
        changed+=1
    elif updated.count("def poi_search_fields(tags):")!=1:
        raise SystemExit("Unexpected duplicate poi_search_fields helper")
    for old,new,label in ((NODE_OLD,NODE_NEW,"node POI"),(WAY_OLD,WAY_NEW,"way POI")):
        old_count,new_count=updated.count(old),updated.count(new)
        if old_count==1 and new_count==0:
            updated=updated.replace(old,new,1);changed+=1
        elif old_count==0 and new_count==1:
            continue
        else:
            raise SystemExit(f"Unexpected {label} serializer shape (old={old_count}, new={new_count})")
    if changed: write_atomic(target,updated)
    print("POI search-field slimming patch applied" if changed else "POI search-field slimming patch already applied")

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--app-dir",type=Path,required=True)
    patch(parser.parse_args().app_dir.resolve())
