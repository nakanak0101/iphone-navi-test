# Phase 1・E6 ストリーム変換実機実験（Draft候補）

## 範囲

この変更は **実機成立性を測るための手動実験** だけを追加する。通常のアプリ起動・経路探索・保存形式は変更しない。

- 正本は従来どおり schemaVersion 3 の routing JSON.gz。
- 通常起動は従来の `decodePackageJSON(blob)` / JSON.parse / 既存グラフ変換を使い続ける。
- CSR / 型付き配列を既定経路や本番ルーターへ接続しない。
- E6 は実験ページ上で保存済み IndexedDB Blob を読み取り専用で開く。既存Blob、manifest、Cache Storage、Site Dataを削除・更新しない。
- 実験の進捗は専用の localStorage 診断キーへ保存する。E6 自体は IndexedDB へ put / delete しない。
- Pages公開、Firebase deploy、PR merge は行わない。

## E6 の手順と記録

1. 実験ページで保存済みデータが「完全」と判定された場合だけ E6 を有効にする。データ取得元は保存済みBlobを既定にする。
2. `blob.stream()` → `DecompressionStream("gzip")` → reader → `NaviV3Stream.createV3StreamConverter().push(chunk)` の順で処理する。
3. converter が32MiB境界を超えたチャンクを処理した後、展開byte数・完了済みnode数・edge数・heartbeat時刻を localStorage に保存する。ブラウザーに制御を返すため、各チェックポイント後に yield する。
4. 完了時に typed-array 構造、edgeStart の単調性、edgeTo の範囲、km の有限性、道路名 / way index の範囲を検証する。
5. CIが同じ候補パッケージから生成した metadata と、実機で得た node / edge / expandedBytes を照合する。metadata生成時には、Chiba catalog のgzip bytes/SHA、build-report の nodes/directedEdges、mobile-payload-report の decompressedBytes を相互照合する。wayCount は現行レポートに独立した件数フィールドがないため、converterが算出した値として記録し、独立照合済みとは表示しない。
6. 結果表と「診断をコピー」には成功/失敗、所要秒、展開byte数、node/edge件数、最後のcheckpointを含める。

E6 が失敗した場合、Safariの強制終了はJavaScript例外を捕捉できない場合がある。最後のcheckpointが示す値は「その位置まで処理・保存した」という意味に限り、Jetsam/OOM の証明ではない。JetsamEvent の終了理由・メモリ値が別途得られた場合だけ併記する。

## 比較順

ユーザー提示の手順に従い、Safariを完全終了し、ほかのタブとアプリを閉じ、低電力モードOFF・バッテリー50%以上で、次を各1回ずつ独立に実施する。

**E1（展開bytesだけ数える） → E6（ストリーム変換） → E4（チャンクをBlob化） → E2（現行相当のResponse.text）**

E6の実行後もデータは消去しない。Safariが終了した場合は、再試行を繰り返さず、最後のcheckpointと可能ならJetsamEventを採取する。

## Run #66 の既知事項

添付参考バンドルのREADME/改善レポートは、旧Run #133/#138/#169に `graph=NaviOSMGraph.toGraph(raw); raw=null;` の後で `raw.metadata` 等を参照するuse-after-nullがあった、と指摘している。

今回の基準候補 Run #66（BUILD_ID `cacb312ceaa6`）の実ZIPは、`rawMeta` と `rawTurnCount` を `raw=null` の前に退避してから参照している。添付バンドルの `region-load-metadata.test.js` をRun #66の展開パッケージで実行し、地域ロードと右左折規制メタデータ表示の回帰テストはPASSした（Node VMテスト。Safari実機検証ではない）。

Run #66同梱のChibaレポート値は次のとおり。データ更新に備え、これらをコードに固定せず、CIで候補パッケージのレポートから再取得する。

- nodes: 1,945,027
- directedEdges: 4,173,293
- routing expanded bytes: 938,952,415
- routing gzip: 77,439,399 bytes

この件数は、別AIの報告にある別データ版の値（1,944,978 / 4,173,284）と異なる。どちらかを誤りと断定せず、各BUILD_IDと同梱レポートを対応させる。

## 検証範囲と未検証

CIのNodeテストと候補パッケージの整合検査は、converterの入力契約・チャンク境界・型付き配列の整合を検証する。Nodeの所要時間やRSSはSafari / JavaScriptCore / WebKitプロセス全体のメモリ量を示さない。

次はまだ未検証であり、PASSと記載してはならない。

- Safari / iOS実機で保存済みBlobをDecompressionStreamへ通したときの挙動
- Safariの所要時間・ピークメモリ・Jetsamの有無
- MapLibre稼働中と解放後の比較（E7、別PR）
- typed-arrayを使った既存routerとの互換・経路コスト一致（Phase 3、別段階）
- 実機での3回連続再起動、経路探索、10分使用

Phase 1 の実機結果が揃うまで、Phase 2 のアプリ本体へのストリーム読み込み統合、Phase 3の型付き配列ルーター、Phase 4の派生キャッシュは実装しない。
