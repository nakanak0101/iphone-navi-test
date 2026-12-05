# iPhone NAVI — Project Handoff

最終更新: 2026-12-04 (JST)
対象リポジトリ: https://github.com/nakanak0101/iphone-navi-test
対象PR: #1 — V1.6.2: 車両向け道路バリアをルート探索へ反映
PR: https://github.com/nakanak0101/iphone-navi-test/pull/1
作業ブランチ: improve/routing-barriers-v162
ベースブランチ: main

## 1. 再開時の最優先ルール
- PR #1 は Draft のまま維持する。Ready for review / merge は行わない。
- Pages へのアップロード・デプロイは、ユーザーが明示的に許可するまで実行しない。
- V1.6.1 ZIP を基準ソースとして扱い、CIで V1.6.2 パッチを適用する構成。ZIP自体に V1.6.2 が統合済みとは表現しない。
- テストが通ったことと、千葉の実PBF生成・成果物検証が成功したことを混同しない。
- 変更前に必ずブランチとHEADを確認し、同じファイルの更新を並列実行しない。
- 既存の検索機能・POI・住所の座標を壊さない。変更はルーティング用座標に限定する。
- 現地の交通規制・標識がナビのデータより優先される。

## 2. 現在のGit状態（2026-12-04確認）
- リポジトリ: nakanak0101/iphone-navi-test
- PR: #1
- 作業ブランチ: improve/routing-barriers-v162
- ベース: main
- 2026-12-05 01:xx JST時点の最新コードcommit:
  - 36924cf9dcd35cf7980a1fda29b4e2d754abf467 — Harden Collector and routing-rule regression patch across legacy ZIP variants
  - 074f7e52e9988175a0d84294d3b8d21d607f66f9 — Fix replacement of legacy barrier helper and Collector initialization
  - e3c39d767a709dbfe9ca3a51e168f8b467006554 — Correct generated Collector initializer newline
- それ以前の安全変更:
  - 662e9adbbaa825a02d37a3c9210263b8d4f1ae55 — Keep manual and PR runs from publishing GitHub Pages
  - b1b275e1273a4097e82c675c43fd61670e77ad14 — Correct generated PBF order guard quoting
- その後の引き継ぎ文書更新commit:
  - 4fd2577f97c55ffed94072d9797eb209afaf2f88 — Update handoff with CI failure analysis and hardening work
- PRのHEADはその後もコード修正で進んでいる。
- その直前:
  - 4ecd257fa9b8fdb67deffa1a2c626fec20a20abd — Fail closed on unsorted PBF and validate Geofabrik checksum sidecar
  - bc72e12e145726c0a3632f52e2cfcc80d5d7ff72 — Harden barrier patching and Geofabrik download retries
  - 557f52094bfa380af7767eadaf6b48e48b9b3efb — Prevent Pages deployment from non-main manual runs
  - 231fd252a30722ff73bc7c93485cddc71da14031 — Make barrier helper import patch compatible with archive variants
  - b1664afd4ba71198a837f85b900cb4248064ddf0 — Harden barrier patch initialization and validation
- 以前の main 側コミット:
  - 200a3cca2695b6896c5191e5e5471ea5d68ab04b — Make V1.6.2 barrier patch safe to reapply
- 重要: main と作業ブランチは分岐している。作業開始時に必ず compare_commits で最新の ahead/behind と merge-base を再確認する。古い差分数を前提にしない。
- PRの変更ファイルとして確認したもの:
  - .github/workflows/deploy-chiba.yml
  - tools/apply_routing_barrier_patch.py
- PRのレビューコメント／レビューは確認時点でなし。

## 3. PRの目的と設計
V1.6.1 の正式ソースZIPに対し、CIで V1.6.2 の車両向け物理バリア処理を適用する。
- OSM node の barrier/access タグを読み、車が通れないと判定したノードを記録。
- 道路 way のルーティング用座標列だけ、該当ノード位置を None にしてセグメント分割する。
- POI/住所用の元座標は維持する。
- 物理バリアで車ルートが通過してしまう誤りを抑制する。
- 判定は OSMタグの範囲であり、現実の全てのバリア・時間帯・車両寸法を網羅するものではない。

## 4. 現行CIワークフローの確認事項
ファイル: .github/workflows/deploy-chiba.yml
- pull_request (main向け) で検証を実行。
- push main の対象ファイル変更、および workflow_dispatch で起動可能。
- PR用のconcurrency groupをPR番号/refごとに分離。
- Ubuntu 24.04、Node 24、Python 3.12、Go stable。
- iphone_navi_v1_6.zip を展開し VERSION.txt が 1.6.1 であることを確認。
- apply_routing_barrier_patch.py を実行し、2回目実行後に対象ファイルのハッシュが変わらないことを検証。
- routing helper、Collector初期化、node検出、Python AST parse を検証。
- JavaScript tests、routing_rules_test.py、py_compile、bash -n を実行。
- 千葉の地図/道路グラフ/POI/住所を生成し、manifestとrelease validatorを実行。
- source review / build report / diagnostics をartifact化する構成。
- Pages関連ステップはPRでは実行しない構成。

### 2026-12-04に追加した安全ガード
手動 workflow_dispatch は既定ブランチ以外からも実行できるため、PR用ブランチからの手動実行でPagesデプロイされる可能性を避けるため、次の3ステップにガードを追加した:
- Configure GitHub Pages
- Upload GitHub Pages artifact
- Deploy to GitHub Pages

条件（2026-12-04の最新修正）:
`if: github.event_name == 'push' && github.ref == 'refs/heads/main'`

PRとworkflow_dispatchはPagesのConfigure/Upload/Deployをすべてskipし、mainへのpushだけが公開経路になる。手動テストでPagesが公開されないことをCIで確認する。

変更コミット:
557f52094bfa380af7767eadaf6b48e48b9b3efb

注意: このガード変更はGitHub上へコミット済みだが、変更後のCI実行・workflow_dispatchの挙動はまだ実行確認していない。次の作業でYAML構文、条件、PR実行経路を再確認する。

## 5. バリアパッチの現状と注意点
ファイル: tools/apply_routing_barrier_patch.py
確認済みの処理:
- routing_rules.py に barrier_blocks_motor_vehicle を追加。
- accessタグは motorcar → motor_vehicle → vehicle → access の順で確認し、最初に存在する値をDENIEDと照合する設計。
- 2026-12-04の追加: Collectorでway callback開始を記録し、その後にnode callbackが発生した場合はRuntimeErrorで停止するfail-closed順序ガード。通常のNode→Way順序では動作を変えない。
- デフォルトの物理バリア候補: bollard, block, bus_trap, cycle_barrier, jersey_barrier, kissing_gate, stile, sump_buster, chain。
- build_region.py の Collector に blocked_barrier_nodes set を初期化。
- node callback で対象バリアnode IDを追加。
- way callback で routing_coords のみを分割し、POI/住所の元coordsを残す。
- パッチ内の必須文字列検査で不完全適用を検出する。
- routing_rules_test.py に基本的なタグ判定とway分割テストを追加。
- 一部のアーカイブ差異に対応するため import line の互換処理を追加。

未解決・要検証:
1. OSM PBF callback順序。way callback時点で参照nodeの barrier ID が収集済みとは限らない。実データのnode/way順序に依存するなら、way-first/node-laterでバリアが漏れる可能性がある。実装のPBF処理方式を確認し、順序保証がない場合は2-pass処理またはway後処理を検討。
2. access階層の意味。motorcar/motor_vehicle/vehicle/accessの優先順位と値の扱いがOSM access semanticsに合っているか、motorcar=yesがaccess=noを上書きする例などをテストで確定する。
3. barrier種類ごとの通行可否。gate/lift_gate/swing_gate/bollard等で access タグ欠落時の扱いが過剰遮断/見逃しにならないかを確認。
4. node が道路way上にあるケースと、複数wayが同一nodeを共有するケース。
5. 道路境界、連続する複数バリア、way先頭/末尾、複数セグメントの分割。
6. POI/住所代表座標が従来どおり維持される回帰試験。
7. reportに blocked barrier node数が記録されるか。現行パッチではbuild reportメトリクスの追加が必須検査に含まれていないため、成果物から実際の適用数を検証できるか確認。
8. routing_rules_test.pyのテストがZIP内の実コードに適切に挿入されるか。patcher自体の単体テストを用意し、複数ZIP variantでテストする。
9. patcherの再実行安全性。1回目と2回目のファイルハッシュ一致を維持する。
10. 文字列置換anchorがarchive variantsで一意であるか。失敗時に部分変更状態を残さないか確認。

## 6. CI・実データ検証の確定状態
- GitHub connector経由で b1664afd および 2026-12-04の最新コミット 231fd252 について workflow run / combined status を照会したが、workflow_runs=[]、statuses=[] が返った。
- 最新HEAD e3c39d7の修正後にActions実行が存在しないことを再確認。CI結果は未確認のまま。
- 過去Run #6 artifactのソースへ、今回作成した同等修正を手動で適用したローカル回帰シミュレーションでは、Python AST/compile、bash -n、barrier rule cases、Collector init、POI/address座標保持、barrier routing split、unsorted PBF fail-closedがPASS。ただしGitHub Actionsでpatcherそのものを実行した結果ではない。
- PR本文に残る「Run #4」「千葉生成中」は過去の記録であり、最新実行の根拠として使わない。
- 千葉PBF生成結果、PMTiles verify、manifest、release validator、build-reportの生成数・ファイルサイズ・メモリ・時間は未確定。
- GitHub Pagesデプロイは未実施扱い。iPhone Safari実機でのGPS・完全オフライン試験も未実施。
- Geofabrikの過去ログはRun #5で `.md5` URLへのTCP接続拒否（curl exit 7）。Run #6 attempt 2では約503 MBのKanto PBFをダウンロードし、後続のPMTiles抽出・verifyまで到達しているため、常時のチェックサム障害ではなく一時的なホスト到達性の問題と判明。MD5チェックサムは引き続き必須。2026-12-04に公式Geofabrikホストを維持したまま接続timeout 30秒、max-time 1800秒、retry 8回、retry-max-time 600秒へ強化し、`.md5`内容が32桁hexか検証する処理を追加。古いミラーへ自動フォールバックしない。
- Run #6 attempt 2の実際の失敗原因はGeofabrikではなく `NameError: barrier_blocks_motor_vehicle is not defined`。node callbackで呼び出しは追加されたが、helper importが実際の `build_region.py` import行に追加されなかった。最新patcherでは実在するimport行を取得して追記するよう修正。

## 6-A. 2026-12-04の追加検証・修正履歴
- Run #5 (47089864207): patcherとJS/Python/static testsは成功。Geofabrik `.md5` 取得時に `curl: (7) Failed to connect to download.geofabrik.de:443` が4回発生し、exit 7で終了。
- Run #6 attempt 2 (47097393909): patcher・依存導入・JS/Python/static testsは成功。Kanto PBF約503 MB取得、千葉境界取得、5 km buffer作成、Chiba PMTiles約98,879,521 bytes抽出と `pmtiles verify` 成功。その後routing graph生成開始時に `NameError: barrier_blocks_motor_vehicle is not defined` で停止。build-report.jsonは未生成。したがって千葉のベースマップ生成は成功したが、道路グラフ/POI/住所生成は未完了。
- Run #6のsource-review artifactで、正式ZIPはV1.6.1、CIでパッチを適用して1.6.2にしていることを再確認。
- 2026-12-04にpatcherを更新: 実際のrouting_rules import行へhelperを追記、Collector内のbarrier set初期化を検証、Geofabrik retry強化とMD5形式検査、PBFでway後にnodeが来た場合のfail-closedガードを追加。
- ローカルのCI source-review artifactを使った回帰シミュレーション: helper import/Collector初期化/通常Node→Way順序/Way→Node順序違反停止/Geofabrik shell構文を確認。PASS。ただしこれは実PBFの再生成ではなく、GitHub Actionsで最新commitを実行した結果でもない。
- 最新patcher変更はまだGitHub Actionsで実行確認されていない。現時点で最新CIは未確認として扱う。

## 7. 既存の未実装バックログ（PATCH_NOTES.md）
正式ZIPはV1.6.1が基準。次の改善はソースZIPに統合・CI検証されるまで未実装として扱う:
- 日本語住所検索: 全角/半角、住所区切り、空白正規化、住所要素結合、別名/ブランド検索、完全一致/前方一致優先、件数制限、不正index行の無視。
- ビルダー最適化: OSM callback中の道路way逐次コンパイル、Shapely prepared geometry、tag dict保持量削減、gzipへの直接stream、build report counters。
- address-search-regression.test.js は現状workflowが展開ZIPへコピー/実行していないとPATCH_NOTESに記録。
- tests/build_region_collector_test.py は空で、Collector回帰テストがないとPATCH_NOTESに記録。
- 全関東実PBFでのベースライン比較（時間、最大メモリ、道路数、POI数、住所数、PMTilesサイズ、パッケージサイズ）。
- iPhone SafariのGPS・オフライン動作試験。

## 8. 次回の具体的な作業順序
1. GitHubのPR #1、作業ブランチHEAD、main HEAD、最新Actionsを再取得。最新コードHEADは36924cf。2026-12-04最新patcher commit b1b275e以降のrunがまだ見えない場合は未実行と記録する。
2. 557f520 のworkflow変更を再読込し、3つのPagesステップにmain-onlyガードが適用されていること、YAML構文が正しいことを確認。
3. 変更後のPR CIを確認。runが存在するならjobs/steps/logs/artifactsを取得し、失敗箇所を特定。
4. CI実行が取れない場合はActions画面での確認が必要な旨を記録し、成功扱いにしない。
5. workflowの「Capture regional build source review」artifactからbuild_chiba.sh/build_region.py/routing_rules.py/download referencesを確認。
6. GeofabrikはRun #5で一時的な接続拒否、Run #6 attempt 2ではPBF/MD5取得に成功したと確定済み。強化retryとMD5形式検査がCIで動くか確認し、公式ホストとMD5照合を維持する。
7. PBF node/way callback順序を確認。順序保証がない場合はバリア収集とway分割の順序問題を修正。
8. patcher単体テスト、タグ優先順位テスト、way分割テスト、POI/住所座標保護テストを追加。
9. 実PBF生成を実施。build-report.json、全出力ファイル、サイズ、件数、処理時間、メモリを記録。
10. PMTiles verify、manifest、release validatorを確認。
11. V1.6.1ベースラインと件数/サイズ/時間を比較し、予期しない差分を調査。
12. 最後にPR本文とPATCH_NOTESを実態に合わせて更新。Draft維持、Pages公開は許可があるまで実施しない。
13. iPhone Safari実機のオンライン初回ロード、GPS、通信遮断後の完全オフライン、再起動後のキャッシュ復元を別工程で試験。

## 9. 2026-12-05追加検証ログ
- 過去Run #6 chiba-source-review artifactを展開し、実ファイルで import漏れとblocked_barrier_nodes未初期化を確認。
- 修正同等内容をartifactソースへ適用し、合成Collectorデータで回帰テストを実行: PASS。
- Graphの分割でバリアnode 3がnodes/edgesから除去され、道路区間1-2と4-5の双方向edgeのみが残ることを確認。
- 同nodeがPOI/住所でもあるケースでPOI/address元座標が変わらないことを確認。
- Way callback後のNode callbackはRuntimeErrorで停止することを確認。
- 最新patcher本体のclean ZIPへの適用・2回目適用のidempotenceは未確認。GitHub Actionsで必ず確認する。

## 9. 受け入れ基準
- patcher 2回適用で対象ファイルのSHA256が一致。
- すべてのunit/JS/static testsが成功。
- barrier/accessのテーブルテストが成功。
- PBF callback順序の問題が解消され、実PBFでbarrier nodeがway分割へ反映される。
- POI/住所元座標に意図しない変更がない。
- Chiba build reportに出力件数と処理統計が記録される。
- PMTiles verify / manifest / release validatorが成功。
- 成果物の件数・容量・処理時間がベースラインと比較可能。
- PRはDraftのまま。Pagesデプロイはユーザーの明示許可後のみ。
- 実機試験の未実施項目を未完了として明記。

## 10. 再開時の短い指示
「PROJECT_HANDOFF.mdを読み、GitHubの最新HEADとActionsを再確認してから、未解決事項の先頭（PBF callback順序と最新CI/Geofabrik原因）から改善・検証・修正を繰り返す。PR Draft維持、Pagesデプロイ禁止は厳守。」


## 11. 2026-12-05 追加作業（再開後）
- 作業ブランチ improve/routing-barriers-v162、PR #1 は Draft のまま維持。
- 追加コミット:
  - a97c2c1 — OSM barrier access helper の判定を明確化。アクセス階層は motorcar > motor_vehicle > vehicle > access、conditional restrictionは時間評価機能がないためfail-closed、destination/customers/delivery等は一般通過ルートで許可しない。未知barrierもfail-closed。
  - 20958f6 — バリア判定回帰ケースを25件に拡張。親子アクセス指定の優先順位、限定アクセス、conditional、未知値、代表的barrier typeを検証。
  - fec831b / 70476c0 — パッチャーをクリーンなV1.6.1相当ソースと旧helperありvariantへ適用し、再適用SHA256一致・重複挿入なし・構文検査を行うfixtureテストを追加。
  - 83dde7b — CIのpatcher適用を2回に整理（1回目適用→hash→2回目適用→hash比較）、fixtureテストをCIへ追加。Pages 3ステップのmain push限定ガードを維持。
  - f5710b9 — semicolon-packed Collector constructorへの挿入で不正Pythonを作らないよう、super().__init__()直後へ別行で挿入する関数を追加。
  - 0105b13 / 9cbad1b — patcher fixtureのPython文字列リテラルを修正。
- insert_after_superの局所シミュレーションでは、元の super().__init__();self.poly=... を複数行に分離し、初期化と既存代入を保ったままAST parseできることを確認。fixtureのRULES文字列もAST parseで確認。
- 注意: これはpatcher全体の実行結果ではない。fixtureテスト全体と正式V1.6.1 ZIPへの適用はGitHub Actionsで未確認。
- 2026-12-05 12:30 JST時点でPR HEAD 9cbad1baa95ea85cf93d1e6226a72dc6f0e802fb。PR Draft/open。Actions APIではこのHEADに紐づくpull_request runがまだ返っていない。既存の最後のrunは2026-12-03の古いHEADでfailure。新しいコードをCI成功と扱わない。
- 2026-12-05時点のPR変更ファイル:
  - .github/workflows/deploy-chiba.yml
  - PROJECT_HANDOFF.md
  - tests/test_barrier_compiler.py
  - tests/test_barrier_patcher.py
  - tools/apply_routing_barrier_patch.py
- 次の作業:
  1. 最新Actionsが出ない理由（workflowの有効状態、PRイベント、GitHub App権限）を確認。workflow_dispatchは現在のGitHubツール接続に実行アクションがないため、手動起動は不可。
  2. Actionsが起動したら、fixtureテスト、正式ZIPへの2回適用とSHA256一致、routing tests、実PBF生成、manifest/validatorの順にログを確認。
  3. fixtureテストが失敗した場合はpatcher fixture自体の不備と正式ZIP variant不整合を分けて修正。
  4. PRはDraft維持、Pagesデプロイはユーザーの明示許可があるまで実施しない。


## 12. 2026-12-05 追加検証（実ソースレビュー成果物）
- Run #6 の chiba-source-review artifact（artifact ID 15714891709、2026-12-03作成）を取得。含まれる実ファイルは build_region.py / routing_rules.py / build_chiba.sh / requirements.txt。これは当時のworkflow source-review artifactであり、完全な公式ZIPではない。
- artifact内の実ビルダー／ルール／shell scriptに、現在のpatcherを適用。tests/routing_rules_test.pyはartifactに含まれないため、patcherの想定する既存import行とtest_speed anchorを持つ最小fixtureを別途作成して検証した。
- 初回の再適用試験で、routing_rules_test.pyのimport行に barrier_blocks_motor_vehicle が2回追加される非冪等性を発見。原因は既存import文字列が追加後も行頭に残り、2回目も同じ置換が発生すること。
- ab0648f — test import行を個別に検査し、helperが既に含まれていれば追加しないよう修正。
- 修正後の実ソースレビューartifact検証:
  - patcher 1回目適用成功
  - 2回目適用成功
  - 対象4ファイルの統合SHA256一致: b027d20f3122d74f78f36d61697888129cb26f88b6f7a51c376abc27d7e80ed6
  - Python AST parse成功（build_region.py / routing_rules.py / routing_rules_test.py）
  - build_chiba.sh の bash -n 成功
  - Collector初期化、seen_way初期化、barrier node追加、routing_coords分割の重複なし
- 実ソースを使ったclean fixtureとlegacy-helper fixtureの両方でも、patcher 2回適用のhash一致とPython AST parseを確認。
  - clean: 80f777629179a14812ef740e4058fd55a61a0a17fe1d6977de3d96f3278c7733
  - legacy: 15b7393891b1fed5693dd41967f8043590a46344ba7b62b05bbaca6b751ba1d3
- barrier_blocks_motor_vehicle の25件テーブルテストを、実ソースレビューartifactから展開したrouting_rules.pyに対して直接実行し全件PASS。
- 注意: このartifactは過去Run #6のsource-reviewであり、完全なV1.6.1 ZIP全体ではない。公式ZIP内のtests/routing_rules_test.pyとの互換性、最新GitHub Actionsでの実行、千葉PBFの再生成は未確認。
- 現在のPR HEAD: ab0648f946d881afbb8f812b8bafabfb676a2044。PR Draft維持。workflow stateはactiveだが、GitHub Actions APIでは新HEADに紐づくrunがまだ返っていない。Pages公開は未実施。


## 13. 2026-12-05 OSM barrier defaults and designated semantics
- lift_gateについて、Kaartの二次資料にはaccess=permissiveの暗黙値とする説明がある一方、OSMのタグ個別ページ Tag:barrier=lift_gate は、accessタグがない場合は一般に motor_vehicle=private と想定すると明記。したがって現行helperのlift_gateデフォルト遮断は維持し、コード変更は行わない。参照: https://wiki.openstreetmap.org/wiki/Tag:barrier%3Dlift_gate
- entranceはOSM Key:barrierでaccess=yesが明示的に含まれる。cattle_gridは車輪付き車両が通過できると説明されている。toll_boothは料金徴収地点であり、通行料のある道路はtoll=yes等で表現される。タグごとの意味を混同せず、lift_gateとtoll_boothを同一扱いしない。
- 追加発見: OSM Key:accessでは access=designated は意味がなく使用すべきでない一方、motor_vehicle=designated等のモード別指定は有効。現行helperがdesignatedを全キー共通で許可していたため修正。
- 235e430 — designatedをmotorcar/motor_vehicle/vehicleのようなモード別キーでのみ許可し、generic access=designatedはfail-closed。
- 20c6a71 — regression tableに access=designated (block) と motor_vehicle=designated (allow) を追加。
- 2026-12-05ローカル検証: 27件のOSM barrier/access判定テーブル全件PASS。最新patcherをclean/legacy fixtureへ実行し、二重適用・構文・重複ガードのテストもPASS。正式ZIP全体とGitHub Actionsは依然未確認。
- 参照:
  - https://wiki.openstreetmap.org/wiki/Key%3Aaccess
  - https://wiki.openstreetmap.org/wiki/Tag%3Abarrier%3Dlift_gate
  - https://wiki.openstreetmap.org/wiki/Barriers


## 14. 2026-12-05 main差分の取り込みと最終ローカル再検証
- mainとのcompareでは、mainが1 commit ahead。唯一の差分は replace_once() に「newが既に存在したらreturn」を追加する冪等性ガード（200a3cca）。現行ブランチの個別置換は既に冪等化済みだが、共通関数にも同じガードを追加。
- a1a1434 — replace_once()の共通冪等性ガードを追加。main側の安全修正を作業ブランチへ反映。
- 最新patcherでローカルの clean/legacy fixtureテストを再実行: PASS。
- Run #6 source-review artifactの実ソースファイルと、旧形式routing_rules_test.py fixtureでpatcherを2回実行: PASS。SHA256一致: 7907d08c76c4c99c0de5363d5dc696e43b06a7d06842eb093fe3b4b2c4f3a911。Python ASTとbash -nもPASS。
- 27件のbarrier/access判定ケースは前項の通り全件PASS。generic access=designatedは拒否、motor_vehicle=designated等の具体的なmode指定は許可。
- PR HEADは a1a1434e5ec52c16df318281b078c6303228d64a。PR Draft/openを維持。GitHub Actions workflowはactiveだが、このHEADに対応するrunはAPI上まだ存在しない。完全な公式ZIPと実PBF生成は未検証。Pagesデプロイ禁止を維持。


## 15. 2026-12-05 PBF順序仕様とCollector実ソース試験
- OSM PBF / OSMファイルは通常 Node→Way→Relation の順序で並ぶが、PBFの説明ではSort.Type_then_IDはoptional featureとして扱われ、すべてのファイルで必須ではない。Osmiumは入力ファイル内の順序でentityを渡し、自動的に並べ替えない。PyosmiumのSimpleHandlerもhandler callbacksを受け取った順に実行する。
- したがって、現在のCollectorのseen_wayガードは、node callbackが最初のway callbackより後に来た場合に不完全なbarrier graphを作らず停止するfail-closed策として妥当。通常のsorted Geofabrik PBFではNode→Way順序を想定できるが、実PBFのheader/実データ順序確認は引き続き行う。
- Run #6 source-review artifactの実build_region.py/routing_rules.pyへパッチ適用したソースを使い、fake osmium.SimpleHandler + Shapely boxによるCollector統合シミュレーションを実行:
  - barrier nodeをCollectorが収集: PASS
  - 同nodeのPOI/address index recordと元座標を保持: PASS
  - wayの元coordsを保持したままrouting用coordsのみbarrier nodeをNone化: PASS
  - graph nodesからbarrier node 3を除外: PASS
  - barrier前後の双方向2 segment（edge 4本）を保持し、2→4の飛び越しedgeなし: PASS
  - way callback後のnode callbackをRuntimeErrorでfail-closed: PASS
- この試験は実PBF全量の再生成ではなく、実ソースのCollector callbackに合成データを流したシミュレーション。
- 参照:
  - https://wiki.openstreetmap.org/wiki/PBF_Format
  - https://docs.osmcode.org/pyosmium/latest/reference/Handler-Processing/
  - https://docs.osmcode.org/pyosmium/latest/user_manual/05-Working-with-Handlers/
  - https://osmcode.org/file-formats-manual/


## 16. 2026-12-05 restricted-access regression expansion
- c5f58d6 — regression tableに permit / agricultural / forestry / military の限定アクセス値を追加し、いずれも一般通過ルートでは遮断することを固定。motorcar=permissive / vehicle=permissive は許可するケースも追加。
- 最新patcherで展開済みのsource-review routing_rules.pyに対して33件のbarrier/accessケースを実行し全件PASS。
- clean/legacy patcher fixtureテストも再実行しPASS。正式ZIP全体・GitHub Actions・千葉PBFの実生成は引き続き未確認。
