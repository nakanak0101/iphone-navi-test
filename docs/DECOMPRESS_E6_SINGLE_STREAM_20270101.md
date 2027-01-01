# E6未使用gzip streamの二重生成を除去（2027-01-01）

## 問題
従来のE6実行経路は `openSource("saved")` を呼び、BlobからDecompressionStreamを接続していた。しかしE6はreturned streamを使わず、returned Blobを `readStreamingConvert()` に渡して別のBlob stream / DecompressionStreamを作り直していた。最初のstreamは未使用だった。

## 修正
E6だけ専用の `openSavedBlobForE6()` を使い、既存IndexedDB Blobを読み取り専用で取得・形式確認したあと `readStreamingConvert()` に渡す。DecompressionStreamは `readStreamingConvert()` 内で1回だけ生成する。E1〜E5は従来 `openSource()` 経路を維持する。

## データ保護・互換性
- schemaVersion 3 JSON.gzが正本・既定形式のまま。
- IndexedDB / Cache Storage / manifest / Site Dataにput / delete / updateしない。
- Blobを再ダウンロードしない。
- CSR / typed arraysを本番routerや既定形式にしない。
- Pages / Firebase deployをしない。PRはDraftのまま。

## 実験識別
診断レコードは `labVariant=stage-diagnostics-single-stream-v1` を出力する。PR #101の診断-only版は `stage-diagnostics-only-v1`。Runtime BUILD_IDは同じでも、実験ページの差を診断コピーで識別できる。

## 検証
`tests/decompress-stream-e6-diagnostics.test.js` は実験ページinline scriptと実converterを使い、正常系でDecompressionStream生成が1回であることを検証する。既存のfailure injection tests（converter missing、metadata 404、constructor RangeError、nodes parse failure、DecompressionStream missing、invalid gzip）も実行する。

Node CIでstream生成数が1回になったことは、Safari実機のメモリ削減量・Jetsam改善を示すものではない。

## 未検証
- iOS Safariで不要streamを作らないことによるピークメモリ差
- これが旧E6実機失敗原因だったか
- E6の実データ変換がSafariで成功するか
