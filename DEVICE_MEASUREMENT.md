# iPhone NAVI 実機計測手順書

Version: 1  
Status: **未計測**（実機の数値・動作結果はまだ記入していない）

## 1. 目的と前提

この文書は、千葉オフラインナビをiPhone Safariで実測するための記録用紙である。CIのNode.js/Linux上の計測値をiPhoneの性能として扱わない。

現行のRun #133パッケージで確認した道路routing JSONは、gzipファイルが77,307,401 B、展開後が**937,613,025 B**。実機ではこの大きなJSONを扱うため、ステージ別時間だけでなく、Safariの終了・復帰・ストレージ状態も記録する。

`performance.memory` が取得できる場合でも、それはJavaScriptヒープの指標であり、**WebKit全体のRAM、GPU、画像・Blob、ネイティブ側メモリ、プロセスのピークRSSを表さない**。SafariがこのAPIを提供しない場合も「取得不可」とし、推測値を記入しない。

CSR/NAVICSR1は実験用であり、本番既定のrouting JSON.gzを置き換えない。本書の基本試験はschemaVersion 3 JSON.gzを使用する。CSR試験を実施するときは「実験フラグON」と明記し、JSON試験結果と混ぜない。

## 2. 端末・ソフトウェア記録

| 項目 | 記録 |
|---|---|
| 計測日・時刻・タイムゾーン | 未計測 |
| iPhone機種 | 未計測 |
| 容量 | 未計測 |
| 空きストレージ | 未計測 |
| iOSバージョン | 未計測 |
| Safariバージョン | 未計測 |
| 起動方式（Safariタブ／ホーム画面追加） | 未計測 |
| 電源（バッテリー／給電） | 未計測 |
| 低電力モード | 未計測 |
| 機内モード試験 | 未実施 |
| パッケージRun ID・commit SHA | 未計測 |
| build-info.json sourceCommit／workflowRunId | 未計測 |
| schemaVersion | 未計測（期待値: 3） |
| routing gzip bytes | 未計測（Run #133参考: 77,307,401 B） |
| routing展開bytes | 未計測（Run #133参考: 937,613,025 B） |

## 3. ステージ別計測

診断画面「負荷診断（この端末内のみ）」を開き、道路データ読み込み・検索・GPS照合・経路探索後に記録する。各項目はmsで、最新値と最大値を記録する。未実施は必ず「未計測」と記入する。

| ステージ | 1回目 ms | 2回目 ms | 3回目 ms | 備考 |
|---|---:|---:|---:|---|
| routing.asset_lookup | 未計測 | 未計測 | 未計測 | IndexedDB取得 |
| routing.decompress_text | 未計測 | 未計測 | 未計測 | gzip展開・テキスト化 |
| routing.json_parse | 未計測 | 未計測 | 未計測 | JSON.parse |
| routing.graph_convert | 未計測 | 未計測 | 未計測 | グラフ変換・空間索引生成 |
| poi.decompress_text | 未計測 | 未計測 | 未計測 | POI展開 |
| poi.json_parse | 未計測 | 未計測 | 未計測 | POI parse |
| addresses.decompress_text | 未計測 | 未計測 | 未計測 | 住所展開 |
| addresses.json_parse | 未計測 | 未計測 | 未計測 | 住所 parse |
| search.first_call_index_plus_query | 未計測 | 未計測 | 未計測 | 初回検索（遅延index生成を含む） |
| search.cached_query | 未計測 | 未計測 | 未計測 | 2回目以降 |
| gps.nearest_segments | 未計測 | 未計測 | 未計測 | GPS近傍道路 |
| route.start_nearest_segments | 未計測 | 未計測 | 未計測 | 開始地点候補 |
| route.destination_nearest_segments | 未計測 | 未計測 | 未計測 | 目的地候補 |
| routing.find_path | 未計測 | 未計測 | 未計測 | 経路探索 |

### メモリ・ストレージ

| 項目 | 記録 |
|---|---|
| performance.memory.usedJSHeapSize | 未計測／取得不可 |
| performance.memory.jsHeapSizeLimit | 未計測／取得不可 |
| performance.memory.totalJSHeapSize | 未計測／取得不可 |
| WebKitプロセスRAM | 未計測（Safari Web Inspector等で測れない場合は取得不可） |
| アプリ／サイトのストレージ使用量（開始前） | 未計測 |
| IndexedDB使用量（開始前） | 未計測 |
| パッケージDL後ストレージ使用量 | 未計測 |
| PMTiles bytes | 未計測 |
| routing gzip bytes | 未計測 |
| Safari終了・再起動後のストレージ残量 | 未計測 |

## 4. 実施手順

### A. 初回ダウンロード

1. 端末・iOS・起動方式・空き容量を記録する。
2. Safariでナビを開き、診断画面でbuild-info.jsonのcommit SHAとRun IDを記録する。
3. オフラインパッケージをダウンロードする。ダウンロード開始・完了時刻、表示されたbytes、エラー有無を記録する。
4. ダウンロード完了後、道路データの読み込みを行う。画面が応答しなくなったか、Safariが閉じたか、Safe Modeになったかを記録する。
5. 診断パネルからステージ別msを記録する。画面に表示されない項目は「未計測」。

### B. 通常起動・経路探索

1. Safariタブを閉じ、Safariを再度開く。可能ならiPhoneをロック／解除して復帰も試す。
2. オフライン地図が描画されることを確認する。
3. 千葉駅など既知の住所を検索する。
4. 目的地を設定し、経路を計算する。
5. 初回検索、キャッシュ済み検索、nearest_segments、find_pathを記録する。
6. 画面に経路が表示されたか、経路距離・所要時間・描画の異常を記録する。

### C. 機内モード・完全オフライン

1. オンライン状態で一度パッケージを正常にダウンロードする。
2. 機内モードをONにする。Wi-FiもOFFであることを確認する。
3. Safariを完全終了し、再起動する。
4. PWA／Safariでナビを再度開く。
5. 地図表示、住所検索、経路探索、GPS近傍道路処理を試す。
6. 通信が必要になって失敗した場合は、失敗したステージと画面表示を記録する。成功と推測しない。

### D. 強制終了・再起動・Safe Mode

1. 道路データ読み込みの各段階（fetch／decompress／parse／convert／POI／addresses／tiles）で、可能な範囲でアプリを中断する。
2. それぞれ再起動し、通常起動・Safe Mode・地図のみ起動のどれになったかを記録する。
3. Safariの通常終了とOSによる強制終了を別々に記録する。
4. 自動再読み込みが発生しないこと、位置・検索語・目的地などが診断ログやマーカーに含まれないことを確認する。

## 5. 結果記録

| 試験 | 結果（成功／失敗／未計測） | 失敗phase | 備考 |
|---|---|---|---|
| 初回ダウンロード | 未計測 | 未計測 | |
| 初回routing読込 | 未計測 | 未計測 | |
| Safariタブ再起動 | 未計測 | 未計測 | |
| ホーム画面追加から起動 | 未計測 | 未計測 | |
| 画面ロック後の復帰 | 未計測 | 未計測 | |
| 機内モードで再起動 | 未計測 | 未計測 | |
| 機内モードで住所検索 | 未計測 | 未計測 | |
| 機内モードで経路探索 | 未計測 | 未計測 | |
| GPS近傍道路検索 | 未計測 | 未計測 | |
| 読込中のユーザー中断 | 未計測 | 未計測 | |
| 強制終了後のSafe Mode | 未計測 | 未計測 | |
| ストレージ不足時 | 未計測 | 未計測 | |

## 6. 未検証項目（計測前の宣言）

次の項目は、本書記入時点では実機で未確認である。

- iPhone SafariのMapLibre実タイル描画と連続描画
- IndexedDBへの大容量データ保存・保持・削除
- iPhone実機での937,613,025 B routing JSON展開・parse・グラフ変換
- WebKit全体のプロセスRAMピーク
- iPhone実機での長距離経路探索と所要時間
- 機内モードでの完全オフライン再起動・経路探索
- Safariタブ／ホーム画面追加の動作差
- CSR実験方式の実機ロード・経路精度・道路名・GPS検索の互換性

CIのLinux/Nodeベンチマーク値、シミュレーション結果、PMTilesの実データ読み出し成功を、上記の実機確認済みの証拠として代用しない。

## 7. 計測者メモ

- 画面・ログのスクリーンショット名: 未計測
- 再現手順: 未計測
- 体感（固まる／遅延／発熱／Safari終了）: 未計測
- 次回試験に引き継ぐ内容: 未計測
