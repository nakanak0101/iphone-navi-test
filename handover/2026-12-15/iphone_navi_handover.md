# iPhone単体ナビ — 開発引き継ぎ・現状記録

**記録日:** 2026-12-15（JST）  
**対象:** `nakanak0101/iphone-navi-test`  
**目的:** 検証根拠・設計判断・未完了項目・変更禁止事項・次工程の引き継ぎ。

## 1. プロジェクト目標
iPhone Safari/PWAで使えるオフラインナビ。地図データはiPhone内へ保存し、通信なしで地図表示・経路検索を行う。既存vendorのMapLibre GL、PMTiles、Protomapsを再利用し、新しい地図描画エンジンは追加しない。GPS現在地、将来的なノーズアップ、走行軌跡保存・GPX入出力を目指す。

## 2. 絶対に維持するルール
- 現在の成功動作を壊さず、小さな独立変更で進める。
- schemaVersion 3 JSON.gzの後方互換性を維持。
- CSR（NAVICSR1）は実験扱い。実道路での意味的同等性、規制対応、iPhone Safari実機メモリ/実行時間を確認するまで本番切替しない。
- PR #2/#6/#7/#8/#9/#10/#11はDraft維持、マージしない。
- GitHub Pages/Firebaseデプロイ、WIF認証、本番変更は明示許可がない限り実施しない。
- CI/Node検証をiPhone実機検証と混同しない。
- 実ファイルは現在のGit treeまたはPR変更ファイルから特定し、推測pathで変更しない。

## 3. PR状態（2026-12-15確認時点）
| PR | 内容 | 状態 | HEAD |
|---|---|---|---|
| [#2](https://github.com/nakanak0101/iphone-navi-test/pull/2) | V1.6.2統合 | Open / Draft / 未マージ | `b8e5e861f0e76a29ddd1d7587d93ecd2dbabf548` |
| [#6](https://github.com/nakanak0101/iphone-navi-test/pull/6) | MapLibre・PMTilesランタイム契約テスト | Open / Draft / 未マージ | `03ce4970c27886c35041f8a9641152c49041de0b` |
| [#7](https://github.com/nakanak0101/iphone-navi-test/pull/7) | Firebase Hosting / Preview準備 | Open / Draft / 未マージ | `5c8f669ced37e56ce2cae6d06a50098f0cba16e1` |
| [#8](https://github.com/nakanak0101/iphone-navi-test/pull/8) | 実機ゲート・公開ガードレール | Open / Draft / 未マージ | `98a735c4dcd61a8e90c5cc240573d9332a0bd420` |
| [#9](https://github.com/nakanak0101/iphone-navi-test/pull/9) | 実機診断ドキュメント | Open / Draft / 未マージ | `a2f1dee574a7062eeb73f824f937a884e0076bf0` |
| [#10](https://github.com/nakanak0101/iphone-navi-test/pull/10) | 2026-12-15引き継ぎ資料 | Open / Draft / 未マージ | `6cbe04978f619fc6266a77a222d40f651e53ad47` |
| [#11](https://github.com/nakanak0101/iphone-navi-test/pull/11) | 非侵襲パッチ・整合性ガード | Open / Draft / 未マージ | `23d70ea220a5bd5d76b83434497bd9b5cb9b22e2` |

## 4. CI
PR #6 Run #317: [49463489456](https://github.com/nakanak0101/iphone-navi-test/actions/runs/49463489456) — **success**。Job ID `152266127793`。全27工程完了。JS回帰、日本語検索、Service Worker地域分離、メモリ/空間index patch、storage preflight/persistence、CSR builder/loader/typed arrays、Dijkstra差分、track storage/GPX契約シミュレーション、camera/GPS契約、MapLibre/PMTilesランタイム契約、Python/構文/static checksを実行。
- CI successはSafari実機のWebGL描画、実機メモリ、コンパス精度、production GPX UI統合を証明しない。
- PR #11 Run [49479658237](https://github.com/nakanak0101/iphone-navi-test/actions/runs/49479658237) はGraph memory patchのPythonテストで失敗。原因はfixture assertionの `set.keys()` 呼び出し（`set` に `keys()` はない）で、production codeの失敗ではない。テストを `set(...)` 比較へ修正したcommit `c15f7989a13375f75b3f59c8b6e4c738b0c28c36` をpush済み。
- 修正後Run [49480501506](https://github.com/nakanak0101/iphone-navi-test/actions/runs/49480501506) は現在実行中。Run #49479658237はGraph patch工程で停止したため、Chiba build/artifactは生成されていない。

## 5. 千葉オフラインデータ
Build Run [49440269900](https://github.com/nakanak0101/iphone-navi-test/actions/runs/49440269900) 成功。入力commit `b8e5e861f0e76a29ddd1d7587d93ecd2dbabf548`。
Artifacts:
- 本体ZIP ID `16836386684`: `iphone-navi-chiba-offline-package.zip`
- 診断ZIP ID `16836981442`: `chiba-build-diagnostics.zip`
- CSR実験ZIP ID `16836452417`: `chiba-routing-csr-experimental.zip`

ローカル検査:
- 本体ZIP 約180 MiB、1,113 entries、zipfile.testzip() = None（CRC合格）。
- PMTiles: 98,983,255 bytes。
- routing JSON.gz: 77,303,759 bytes → 展開後937,580,555 bytes（約937.6MB、約12.13倍）。
- POI gzip 4,809,456 → 29,436,620 bytes。
- 住所gzip 502,555 → 2,866,943 bytes。
- graph 1,944,862 nodes / 4,173,048 directed edges / 90,688 POIs。

### PMTiles local protocol
- vector tile。minZoom 0、maxZoom 15、center lon 140.3107247 / lat 35.5017401、9 vector layers。
- packaged vendor/pmtiles.jsをNode VMで使用しFile/FileSource経由でローカル取得。
- z12の3×3近傍9タイルすべて非空。サイズbytes: 79452, 74263, 69144, 74667, 76538, 48651, 77645, 122157, 20690。
- Protocol callback結果はgetZxy結果と一致。
- これはローカルPMTilesデータ経路を証明。MapLibre/WebGL実描画・Safari実機・iPhoneオフライン再起動は未証明。

## 6. メモリ課題
gzipが77.3MBでも、展開後JSONテキストは約937.6MB。巨大文字列とJSON.parseのピークメモリはgraph conversion後のconsume:trueによる保持量低減とは別問題。iPhone Safariでのクラッシュ/メモリ圧迫リスクが最大課題。
安全な順番:
1. schemaVersion 3現行ロードを固定し、DB open/manifest lookup/asset lookupを含むgetAsset、gzip decode、JSON parse、graph conversionを別々に計測。
2. 起動時に全検索indexを作らず、searchIndex()がsearchName()時にWeakMapで遅延生成される現行設計を尊重。
3. 分割/チャンク/必要領域のみ展開する案を小さくPoCし、旧形式の読み込み互換性を保つ。
4. 既存形式と新方式のroute結果を同条件で比較し、Safari実機のメモリ/起動時間/検索/経路計算を確認後に採用。
5. CSRは本番に切り替えない。

### CSR実験の限界
CSR ZIP約38MB、`chiba-routing.csr` 98,462,501 bytes、metadata 2,741 bytes。NAVICSR1、1,944,862 nodes、4,173,048 edges、392,207 ways。turnRelationsSeen=609、turnRowsCompiled=597、turnRelationsSkipped=12（from-way missing 4 / to-way missing 8）、restrictedViaNodes=375。
CSRにはroad names、route geometry、GPS spatial index、via-way/conditional restrictions、vehicle dimensions/weightがない。PWA production runtimeはCSRを使わずJSON graphを正とする。

## 7. 道路規制の既知課題
- via-way / conditional turn restrictions未コンパイル。
- 同一way内non-U-turn規制はturn geometry曖昧で未対応。
- 通常車を除外するbarrier node restrictions、車両寸法/重量制限はモデル化されていない。
- conditional access / conditional one-wayは保守的にskip。
診断値: restrictionRelationsFound=6939、turnRestrictionsCompiled=609、turnRestrictionsUnsupported=1788、turnRestrictionsOutsideGraph=4523、unsupportedAccessWaysSkipped=21330、unsupportedOnewayWaysSkipped=126。単純加算で整合するとは限らないため集計定義を確認。
次はrelation種別別に対応済/未対応/範囲外を棚卸しし、千葉実道路の同条件route差分で検証する。未対応規制を対応済みと誤認させない。

## 8. ノーズアップ・軌跡・GPX
- `js/camera.js`はGPS coords.heading（進行方向）を使う。磁気コンパス校正ではない。
- 角度wrap/smoothing、速度1.5m/s信頼性閾値、2D/3D pitchのhelperテストあり。実機GPS course/権限/コンパス挙動は未確認。
- track storage/GPXテストはインメモリ契約シミュレーション。本番PWAに録画器、IndexedDB永続化、track UI、GPX export統合はまだない。

## 9. MapLibre/PMTiles
production adapterはローカルPMTiles BlobからFileを作りpmtiles.FileSource、protocol登録を通じMapLibre vector sourceへ渡す設計。Node/CIでPMTiles protocolデータ経路を検証済み。
MapLibre load eventは最初のローカルtile描画と同義ではない。first local tile renderedのbrowser-level診断が必要。実ピクセル描画・iPhone Safari offline表示は未確認。

## 10. 計測とプライバシー
- getAssetはDB open / manifest / asset lookupを含む。
- gzip decode、JSON parse、graph conversionを分離。
- nearestSegments()はlive GPS fixとroute endpoint snap両方で呼ばれる。
- routeFromSnaps→findPathを別々に計測。
- performance.memoryはJS heapでありWebKit全体RAMではない。navigator.storage.estimate()はorigin storageでRAMではない。
- 診断にGPS座標、heading、住所、目的地、検索語、GPX、route geometry、道路識別子を含めない。
- build SHA/CI run IDをruntimeに関連付けられるようpackage時static metadataを検討。

## 11. 次の作業順
A. 最新PR HEAD/Draft/CIを再確認。PR #2 integration sourceの実ファイルをtree/changed filenamesから特定し、現行loader/buildを読む。  
B. メモリ計測を追加し、schemaVersion 3互換テストを保ったまま小さいPoCを行う。fallbackを残す。  
C. 道路restriction relationsを種別別に棚卸しし、fixture/千葉差分テストを追加。  
D. first local tile renderのbrowser test/diagnostic。Preview準備はguardrail順守、明示許可までdeployしない。  
E. Track/GPXはIndexedDB transaction、異常終了回復、容量管理を設計してから小さく統合。

## 12. GitHub作業上の注意
2026-12-15の前回調査ではrepo metadata/treeは取得できた一方、 guessed paths（例: tools/build_chiba_routing.py 等）は404。main tree上のトップレベル実在ファイルは .github/workflows/deploy-chiba.yml、DEVELOPMENT_STATUS.md、PATCH_NOTES.md、iphone_navi_v1_6.zip、tests/...、tools/apply_routing_barrier_patch.py等。作業時はtree/PR changed filenamesから正確なpathを取り直す。

## 13. 総合判定
**検証済み:** 千葉パッケージbuild、ZIP CRC、PMTiles local protocol 3x3 tile取得、Run #317 CI、camera helper logic。  
**未検証:** iPhone Safari実描画、実機メモリ/クラッシュ耐性、offline restart、実道路restriction意味同等性、production track/GPX、実機コンパス挙動。  
**最大リスク:** routing JSON.gz展開後約937.6MB。  
**採用原則:** schema v3互換と既存MapLibre/PMTilesを維持し、計測→小変更→CI→千葉データ差分→iPhone実機の順で判断する。

## 参照
- Repository: https://github.com/nakanak0101/iphone-navi-test
- Chiba build: https://github.com/nakanak0101/iphone-navi-test/actions/runs/49440269900
- Runtime Run #317: https://github.com/nakanak0101/iphone-navi-test/actions/runs/49463489456
- PR #2/#6/#7/#8/#9/#10/#11: https://github.com/nakanak0101/iphone-navi-test/pulls


## 14. Binary data package manifest (2026-12-15)
The full downloadable handover ZIP contains the actual binary artifacts as nested ZIPs; these are not committed into the Git repository to avoid adding ~226MB of generated binary files to source history.

- Chiba offline package: Actions artifact ID `16836386684`, 188,157,940 bytes, SHA-256 `9bb6d2520d50fc1e5c228204285d1ea136a73e3a71da6520176331dd13593f6d`.
- Chiba build diagnostics: artifact ID `16836981442`, 2,056 bytes, SHA-256 `22b96bcd785b1a85e57f26e6f0af7e7644f862da11ea6d229a9c72151e98faeb`.
- Experimental CSR: artifact ID `16836452417`, 39,790,014 bytes, SHA-256 `0b2c1993b2e4f273688f453896a70469268731aef68078cb38ab5f86b30ff46a`.
- PWA source review archive: 7,175,971 bytes, SHA-256 `c827246cc70bcce3aee9817024d5d8734f00388fb83cedb4ab4458abce51821a`.

Original Actions artifacts are available from build Run [49440269900](https://github.com/nakanak0101/iphone-navi-test/actions/runs/49440269900) and expire according to GitHub artifact retention. The complete handover bundle includes a `MANIFEST.json` with all file paths, byte sizes and SHA-256 values, and has passed ZIP CRC validation.


## 15. PR #11 review caveats found during follow-up (2026-12-15)
The following items are deliberately recorded as **not yet complete**; a test fixture or build-time metadata must not be described as a production-runtime implementation.

- `tests/spatial-index-readiness.test.js` loads the graph module, but defines its own local `nearest()`, `nearestSegments()`, and index-builder functions. Its 80,000-cell / 2,000-call timing result is a synthetic contract check; it does not call or benchmark the production lookup functions.
- `tools/apply_graph_memory_patch.py` does not currently add `_spatialReady` / `_segmentsReady` flags or patch the production `nearest` / `nearestSegments` functions. Avoid claiming that repeated production key enumeration has been fixed. The real implementation and an actual-runtime benchmark remain open.
- `tools/measure_mobile_payload.py` and `tools/finalize_package_integrity.py` generate streamed PMTiles SHA-256 and 4 MiB chunk hashes in build metadata. The iPhone download/runtime path has not yet been wired to consume these hashes and incrementally verify chunks; client-side verification remains open.
- The package preparation step in `.github/workflows/validate-v162.yml` had appended the Python string `"\\n"` to `build-info.json`, which writes literal backslash+n and can make strict JSON parsing fail. Fixed in commit `23d70ea220a5bd5d76b83434497bd9b5cb9b22e2`: it now writes a real newline and immediately reloads the file with `json.loads`, asserting a round-trip match. The fix still requires CI verification.
- PR #11 Run [49480501506](https://github.com/nakanak0101/iphone-navi-test/actions/runs/49480501506) passed the Graph patch, storage, routing simulation, CSR loader, and static-check steps, then failed during Geofabrik Kanto PBF download because the runner could not connect to `download.geofabrik.de:443` after all retries. No Chiba routing data, offline package, or CSR artifact was produced; only diagnostics artifact ID `16851467534` was uploaded.
- Latest Run [49481641246](https://github.com/nakanak0101/iphone-navi-test/actions/runs/49481641246), for commit `23d70ea220a5bd5d76b83434497bd9b5cb9b22e2`, has advanced to the full Chiba basemap/routing/POI/address build and remains in progress as of the latest status check.

These caveats do not invalidate the already-completed source-level and synthetic tests. They define the remaining proof needed before calling the corresponding production behaviors complete.
