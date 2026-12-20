# 外部レポート「Safari/iOSのメモリ制約」採否・照合表

Date: 2026-12-20

Status: review memo. 外部レポート由来の端末上限値・クラッシュ閾値は一次情報と同一条件の再現計測が済むまで未検証とする。本書はSafari共通の固定RAM上限を定義しない。

## 1. プロジェクト側の前提を訂正

- このプロジェクトのCSRは **Compressed Sparse Row** 形式の道路グラフであり、JavaScriptのTypedArrayを用いるバイナリ表現を指す。「Client-Side Routing」やC++実装という意味ではない。
- NAVICSR1は既定経路ではない実験形式。schemaVersion 3 JSON.gzが引き続き既定・正本であり、CSRを不採用と決定したわけではない。
- 地図描画エンジンはLeafletではなく、既存のMapLibreとPMTilesを使う構成。Leaflet前提の提案はこのリポジトリには直接適用しない。
- 「POI閉路」「PA/SA閉路」という表現は、今回確認したプロジェクト資料上の意味・根拠を確認できていない。道路グラフ上の閉路、閉じたOSM way、施設ポリゴン、アクセス道路は別概念として扱う。
- 端末の100 MB／200 MB等のクラッシュ観測は、元の一次資料・端末・OS・測定方法を確認できていないため未検証。固定上限・安全予算・合否閾値には採用しない。

## 2. データ値と出典の境界

| 値 | 数値 | 状態・注意 |
|---|---:|---|
| routing gzip（Run #158） | 77,434,953 B | GitHub Run #158の検証済みパッケージ値 |
| directed edges（Run #158） | 4,173,293 | Run #158 build report |
| nodes（Run #158） | 1,945,027 | Run #158 build report |
| POI records（Run #158） | 90,734 | Run #158 build report。外部メモの90,723件とは異なるため混同しない |
| POI展開後 | 29.4 MB / 90,723件 | 外部レポート提示値。今回のRun #158同一Artifactでの再測定は未実施 |
| addresses展開後 | 2.9 MB / 17,392件 | 外部レポート提示値。今回のRun #158同一Artifactでの再測定は未実施 |
| routing JSON展開後 | 937 MB | 過去の検証Runでの展開ファイルサイズ。Run #158のfresh expanded-byte計測値として転記しない |
| CSR/NAVICSR1 | 約98 MB | 過去の実験バイナリサイズ。Safariのロード後ヒープやプロセスRAMではない |

外部レポートが示す「4,173,284 edges」とRun #158の4,173,293 edgesは一致しない。比較・Before/Afterには、同じRun ID、artifact SHA-256、データ件数を固定した測定だけを使う。

## 3. 提案ごとの採否

| 提案 | 判定 | 理由・次の確認 |
|---|---|---|
| Safari Web Inspector実機計測 | 採用 | Mac接続のTimelines/Memoryを使う。Safariタブとホーム画面追加版、初回DL・再起動・検索・経路探索、通常/低メモリ条件を分離。Web Inspector表示値はプロセス全体RAMと同一とは限らない |
| Instruments Allocations | 任意採用 | 利用可能なiOS/端末/権限の範囲で補助観測。AllocationsをRSSやJetsam上限と同一視しない |
| POI/住所の遅延ロード | 優先して実験 | グラフ構築完了後のアイドルロードと検索画面を開いた時のロードを比較。二重ロード防止、検索初回遅延、オフライン、失敗再試行を確認 |
| POI tagsのスリム化・トップレベル昇格 | 条件付き採用 | 現行search patcherが参照する全キーと、描画・カテゴリ・UI・その他patcherのtags参照を棚卸ししてから実施。検索用キーだけ残したつもりで既存UIのタグを落とさない |
| キャッシュ縮小 | 要検証 | MapLibre/PMTiles/IndexedDB/アプリ側キャッシュを分離して計測。小さくすれば必ず総RAMが同量減るわけではなく、range read回数・再取得・描画遅延も比較 |
| consumeによる入力解放 | 要検証 | PR #39の合成Node実験はpost-GC retained heapであり、最大ピークでもiPhone実測でもない。全Chiba実データ、例外経路、共有参照、制限情報を含む回帰確認が必要 |
| ストリーミングJSONパース | 部分採用・単独解決策としては見送り | 全文JSON文字列とJSON.parseの同時保持を減らす可能性はあるが、現行のオブジェクト型グラフ構築は別に残る。過去ホスト実験でノード・空間構造構築だけで約1.04 GB RSS、50万edge時約1.17 GB RSS。ホスト値でありiPhone RAMではない |
| 部分的TypedArray化 | 要検証 | 実機・Nodeプロファイルで特定した構造（例: 空間索引や探索scratch）を限定して比較。検索・経路・GPS snappingの同値性を維持する |
| CSR（Compressed Sparse Row） | 実験継続・既定OFF | TypedArrayの道路グラフ形式として評価対象。約98 MBのファイルサイズだけで安全/危険を判定しない。名前・形状・空間索引・制限・探索scratchを含む総メモリと経路意味論を検証 |
| CSRを全面不採用 | 不採用 | 用語の取り違えに基づく結論。実験を継続し、実機と意味論のゲートで判断する |
| 空間分割CSR / Blob.sliceページング | 設計調査のみ | 実機メモリが必要性を示した場合に設計。境界ノード、長いedge、turn restriction、cross-chunk経路の意味論を保持。現時点で実装しない |

## 4. ストリーミング単独で目標に届かない理由

外部レポート提示値の展開後routing JSON約937 MB、edge約4,173,284本（ただしRun #158の値は4,173,293本）を扱う場合、ストリーミングtokenizerが削減するのは主として全文テキストとparse用一時構造の重複である。現行 `NaviOSMGraph.toGraph()` 相当のノードobject、隣接配列、edge object、空間索引をすべて構築するなら、その常駐グラフは残る。

既存のホスト側実験では、tokenizer単体は全文文字列を作らずレコードを復元できた一方、同じ現行object graph builderへノードを投入した段階で大きなRSSを消費した。したがって、ストリーミング化だけで「80 MB以下」などのメモリ目標を達成したと見なすことはできない。80 MBという値自体も外部レポート由来の未検証目標であり、採用済みの端末予算ではない。

## 5. POIスリム化時に保持対象を確認する

現在の検索patcher（`tools/apply_search_patch.py` / `tools/search_v162.js`）は、少なくとも以下の値を検索用に参照する。

- 名前: `name`, `alt_name`, `brand`, `official_name`, `short_name`, `old_name`, `name:ja`, `name:ja-Hira`, `name:ja_kana`, `operator`
- 住所: `addr:province`, `addr:state`, `addr:city`, `addr:suburb`, `addr:quarter`, `addr:district`, `addr:place`, `addr:street`, `addr:housenumber`
- その他: `postcode`, `addr:postcode`, `category`

この一覧は検索patcherの確認範囲であり、MapLibre表示、POIアイコン、カテゴリ分類、詳細表示、経路候補、他のpatcherが参照するタグを網羅したと断定しない。全リポジトリ・ビルドpatcherの参照を調査してからtagsの削除を許可する。トップレベル昇格後も既存schema/検索APIとの後方互換を保つ。

## 6. 最低iOSバージョン

`DecompressionStream` のgzip利用に関する最低対応を iOS 16.4以上として案内する案を採用候補とする。ただし実際のアプリ全体の最低iOSは、MapLibre、PMTiles、IndexedDB、Web APIs、Service Worker等の依存も含めた実機確認が必要であり、本書だけで正式確定しない。iOS 16.4未満のUI案内は、対象ブラウザで機能検出した場合に表示する。単にUA文字列から断定しない。

## 7. Before/Afterと受け入れ記録

実装候補は1項目1コミットとし、同じ入力ArtifactでBefore/Afterを比較する。実測していない値を推定で埋めない。

| 項目 | Before | After | テストログ | 実機/WebKit |
|---|---|---|---|---|
| POI遅延ロード | 未計測 | 未計測 | 未実施 | 未計測 |
| POIスリム化 | Run #158: 29,449,657 B expanded / 4,811,538 B gzip | 13,419,454 B expanded / 2,732,333 B gzip | Run #158 exact-data transform + GitHub Actions Run #5 | iPhone/WebKit未計測 |
| 住所遅延ロード | 未計測 | 未計測 | 未実施 | 未計測 |
| JSON展開・parse・グラフ | Run/Artifact固定後に測定 | 未実施 | 未実施 | 未計測 |
| Node retained heap / peak RSS | 未計測（同一入力の新規基準値が必要） | 未実施 | 未実施 | 対象外 |
| Safari Web Inspector | 未計測 | 未実施 | 対象外 | 未計測 |
| Instruments Allocations | 未計測 | 未実施 | 対象外 | 未計測 |

代表クエリ候補: `千葉駅`, `幕張メッセ`, `らーめん`, `260-0026`。これらはテスト対象の指定であり、現時点で同一結果を確認済みという意味ではない。

## 8. 変更禁止・互換性ゲート

- schemaVersion 3 JSON.gzを既定・正本として維持する。
- CSR/NAVICSR1は実験・既定OFF。CSRをClient-Side Routingと誤記しない。
- 道路許可リスト化や非車道除外は、90 directed IC/JCT ODと181 rural POIのcanonical fixtureでBefore/Afterを測るまで本番builderへ適用しない。約15%削減は未検証の仮説として扱う。
- track/service/services/rest_areaを一括除外しない。
- 既存JavaScript、address-search regression、patcher idempotency、package integrityを維持する。
- 1項目1コミット。各候補は独立して戻せるようにする。
- PRはDraft/openを維持。Merge、Pages公開、deployは禁止。


## 9. Run #158 POI slimming experiment (2026-12-20)

The exact Run #158 package was inspected. Its POI JSON contains 90,734 records; every record has a `tags` dictionary. There are 1,058 distinct tag keys across the dataset. The address JSON contains 17,394 records (not 17,392 in the external report) and expands to 2,867,028 B. Address data was not changed.

A candidate POI serializer was tested by promoting the current search-consumed fields to each POI record's top level and omitting the full `tags` object. Node POIs and named-way POIs use the same helper.

| Run #158 POI measure | Before | Candidate after | Difference |
|---|---:|---:|---:|
| Records | 90,734 | 90,734 | unchanged |
| gzip bytes | 4,811,538 | 2,732,333 | -2,079,205 (-43.21%) |
| expanded JSON bytes | 29,449,657 | 13,419,454 | -16,030,203 (-54.43%) |
| Records retaining full `tags` | 90,734 | 0 | all removed |

Five independent Node v24/Linux processes were run per representation. After parsing and executing the four representative queries, post-GC median measurements were:

| Node host metric | Before | Candidate after | Difference |
|---|---:|---:|---:|
| retained JS heap | 105,311,840 B | 69,388,792 B | -35,923,048 B |
| process RSS | 260,538,368 B | 169,762,816 B | -90,775,552 B |

These are Node host measurements, not Safari/WebKit or iPhone measurements. They do not establish iPhone RAM savings. The same host test also measured parse-only post-GC heap medians of 113,683,816 B before and 49,895,744 B after; report this separately from post-search values.

Exact ordered search result IDs matched between the original Run #158 POI data and the slim candidate for all four representative queries: `千葉駅`, `幕張メッセ`, `らーめん`, and `260-0026`.

A package-wide scan of JavaScript files found the `record.tags` fallback only in `js/osm-graph.js`'s generic field accessor, which the Japanese search patcher uses. The promoted key set includes name aliases, brand, official/short/old names, Japanese name variants, operator, address components and postcodes. Builder-level tests cover both node and named-way POI serialization, helper selection, idempotency and Python syntax.

Implementation remains isolated in Draft PR #48. Its latest dedicated GitHub Actions validation, Run #5 (`50584445516`, head `96cbe568154801bf7144ba16436b9034cebd64d6`), succeeded on the pinned V1.6.1 source archive. The workflow applies the Japanese search patch, runs the existing address-search regression, checks node and named-way POI serialization, verifies all 20 promoted tag keys, and compares search result IDs for the four representative Japanese queries plus every promoted key. The full Run #158 PBF rebuild with this patch has not yet been performed, so the sizes above remain an exact-data transformation experiment, not a newly emitted full-package artifact.

This experiment is POI slimming only. It does not yet implement POI/address lazy loading. No address schema, routing graph, schemaVersion 3, CSR/NAVICSR1, road eligibility or deployment behavior changed.


## 10. Run #158 highway-class accounting and the claimed ~15% reduction

The Run #158 build report contains per-highway compiled directed-edge counts. Total: 4,173,293 edges.

| Highway class | Directed edges | Share |
|---|---:|---:|
| `track` | 637,501 | 15.276% |
| `service` | 719,637 | 17.244% |
| `raceway` | 3,056 | 0.073% |
| `services` | 1,744 | 0.042% |
| `rest_area` | 710 | 0.017% |
| `corridor` | 438 | 0.010% |
| `platform` | 296 | 0.007% |
| `bus_stop` | 166 | 0.004% |
| `elevator` | 80 | 0.002% |
| `planned` | 52 | 0.001% |

The 15% headline is numerically very close to removing every `track` edge (15.276%). It is not evidence that all `track` ways are non-vehicle roads. Run #158's own effective-access audit records many `track` ways as allowed under the current helper; the tracktype cross-tab also includes grade1 and other grades. A blanket track exclusion could remove legitimate vehicle access and rural POI connectivity.

By contrast, the listed smaller non-road/facility-like classes above together account for only 6,553 edges (0.157%). Thus the claimed ~15% reduction is not achieved by merely removing the tiny obvious facility classes; it likely depends on a substantive decision about `track` or other major classes.

Decision: **do not apply a 15% allowlist/filter based on the external percentage**. First define the vehicle policy, then compare the exact candidate on all canonical 90 directed IC/JCT OD and 181 rural POI fixtures. The canonical fixtures were not available in the current Run #158 package, so no route-quality Before/After result is claimed. Preserve `track`, `service`, `services`, and `rest_area` in the current graph until that evidence is available.


## 11. Graph metadata lifetime guard (PR #47, 2026-12-20)

The Run #158 packaged application showed a real lifetime hazard: the routing JSON object is released after graph conversion, while routing metadata UI diagnostics must remain available. The current V1.6.2 integration workflow starts from the pinned V1.6.1 source archive and applies `tools/apply_graph_memory_patch.py` before the new guard. That existing memory patch already moves the four diagnostic reads from `raw.metadata` / `raw.turnRestrictions` to the converted `graph` metadata before setting `raw=null`.

PR #47 is therefore treated as a **regression guard**, not as proof that the current integration source still contains the original dereference. CI Run #161 (`50580614084`) failed because the first guard assumed function names from the packaged application that were not present in the pinned V1.6.1 source tree. Run #163 (`50584371875`) then reached the guard but failed because the guard incorrectly required a single occurrence of a graph metadata expression; the existing memory patch legitimately causes one expression to appear in more than one location. Neither run reached the Chiba data build; downstream steps were skipped.

The latest guard uses stable conversion/release anchors (`NaviOSMGraph.toGraph(raw,{consume:true})` followed by `raw=null;`) rather than loader function names. It repairs the four exact legacy diagnostic expressions if present, accepts one or more converted-graph references, and fails if stale `raw` metadata reads remain after release. A fixture exercises legacy-shape repair and idempotency; the actual extracted application tree is also checked.

At the time of this note, Run #165 (`50584649410`, head `702b85e16f03f9df64534eff1c7a45675a75a5a0`) is pending. Run #164 (`50584646406`) is an earlier run on the patcher-only commit and is not the final combined test revision. The guard is **not yet CI-verified** on the latest combined revision, and no successful full Chiba rebuild is claimed. The graph-memory benchmark values from these runs are synthetic Node/Linux results, not iPhone Safari measurements.
