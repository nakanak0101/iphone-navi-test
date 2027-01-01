# E6診断stage追加・converterメモリ監査（2027-01-01）

## 目的と変更範囲

このPRは、E6実機失敗の発生段階を区別するための診断専用変更である。通常のiPhone NAVI読み込み、既定形式、既存router、IndexedDBデータ構造は変更しない。

- 正本・既定形式はschemaVersion 3のrouting JSON.gzのまま。
- E6だけを専用の保存済みBlob読み取り経路にする。
- IndexedDBは既存Blobの読取りのみ。put / delete / updateはしない。
- E1〜E5のopenSource経路は変えない。
- CSRを本番化しない。
- PRはDraft。merge / Pages / Firebase deployは禁止。

## E6で新たに記録する情報

専用キー：

`iphone-navi:decompress-e6-diagnostic:v1`

値は固定項目だけで構成し、自由記述の例外メッセージ、GPS座標、住所、検索語、経路情報を保存しない。

- schemaVersion / mode / source / BUILD_ID
- status: in-progress / failed / complete
- stage / previousStage / stageStartedAt / previousStageDurationMs
- startedAt / totalElapsedMs / failedStageAgeMs
- errorName（許可リスト。許可外はUnknownError）
- compressedBytes
- receivedExpandedBytes（DecompressionStreamからread()できたbyte数）
- expandedBytes（converterのpush()/scannerが処理したbyte数）
- lastSuccessfullyParsedExpandedBytes
- lastChunkBytes / chunkCount / nodeCount / edgeCount / heartbeatAt

### Stage一覧

1. saved-blob-open
2. blob-stream-check
3. converter-global-check
4. metadata-fetch
5. metadata-validate
6. converter-create
7. gzip-stream-create
8. reader-create
9. reader-read
10. converter-push
11. converter-finish
12. array-validate
13. count-compare
14. complete

JS例外をcatchできた場合は、直前のstageと固定enumのerrorNameが保存される。OSがWebContentプロセスを強制終了した場合はcatchが走らないため、localStorageに最後に永続化されたstageが残る。チャンクごとの同期localStorage書込みで処理を重くしないよう、reader/pushの耐久checkpointは初回チャンクと32MiB単位を基本とする。したがって強制終了の場合のstageは最後に永続化できた段階であり、命令単位の停止地点を保証しない。Jetsam/OOMの証明には別途JetsamEventが必要。

## E1とE6で見えたこと

実機E1（保存済みBlob）：
- status complete
- compressedBytes 77,439,399
- expandedBytes 938,952,415
- elapsedMs 676

実機E6（旧診断版）：
- status failed
- expandedBytes 0
- nodeCount / edgeCount / heartbeatAt / startedAt = null
- BUILD_ID 19e07be41c9a

E6用metadata JSONはSafariから直接取得でき、catalog fingerprintとbuild/mobile report件数も一致していた。ただし、直接URLでのmetadata取得と、アプリ内fetchの成功は別の確認事項である。

他AIのNode VMハーネスでは、次の複数の異なる失敗がすべて旧E6診断のfailed / expandedBytes=0 / null checkpointに見えた：
- converter missing
- metadata 404
- converter constructorのRangeError
- 最初のnodes batch parse error

このことは旧診断が原因を区別できなかったことを示す。実機の発生原因がそのいずれかだとは示さない。

## コード監査：E6が通常経路から作っている未使用gzip stream（別PR候補）

現行executeModeは、E6でも最初にopenSource("saved")を呼ぶ。openSourceは次を生成する：

`blob.stream().pipeThrough(new DecompressionStream("gzip"))`

しかしE6はreturned streamを使用せず、readStreamingConvert(blob)内でBlobから別のgzip streamを新規生成している。

このためE6は未使用のdecompression pipelineを余分に作っている可能性がある。診断の因果関係を混ぜないため、このPRではこの経路を変更しない。二重生成の除去は独立したDraft PRで扱い、診断-only候補と比較できるようにする。

## converterメモリ構造の静的見積り（実機値ではない）

対象データ：nodeCount=1,945,027、edgeCount=4,173,293。

### 初期node配列

初期nodeCap=2,097,152。
- ids: Float64Array × 2,097,152 = 16 MiB
- lon: Int32Array × 2,097,152 = 8 MiB
- lat: Int32Array × 2,097,152 = 8 MiB

合計約32 MiB。これはcreateV3StreamConverter()内、reader.read()前に確保される。同じconstructor内では `acc = new Uint8Array(1 << 22)` も初期確保するため、**constructor直後の明示的TypedArray予約量は少なくとも約36 MiB（32 + 4 MiB）**。TextDecoderやMap等のオブジェクト分は含まない。

### node ID hash

hash容量はnodeCount×2以上となる次の2冪。今回4,194,304 entries × Int32 = 16 MiB。

### edge block

各edge blockは1 edgeあたり次のtyped arrayを持つ：
from 4 + to 4 + km 4 + speed 4 + flags 1 + highway 1 + layer 1 + name 4 + way 4 = 27 bytes/edge。

BLOCK=262,144、edgeCount=4,173,293では16 blocksとなり、block配列の予約容量は合計113,246,208 bytes（108 MiB）。この値は固定capacityを含む。

### finish()の最終配列

最終edge配列はedgeあたり23 bytes：
edgeTo 4 + km 4 + speed 4 + flags 1 + highway 1 + layer 1 + name 4 + way 4。
今回95,985,739 bytes（約91.5 MiB）。

さらにedgeStartと一時posが各(N+1)×4 / N×4で合計約14.8 MiBとなる。

### 同時保持の注意

finish()ではedge blocks、hash、node配列を保持したままedgeStart / pos / 最終edge配列を確保する。概算すると、これら主要TypedArrayだけで約262 MiB前後の同時保持があり得る（edge blocks 108 MiB + hash 16 MiB + node arrays 32 MiB + final edge arrays約91.5 MiB + edgeStart/pos約14.8 MiB）。これは予約容量の静的見積りで、GC、JSオブジェクト、accumulator（初期4 MiB・必要に応じ増加）、JSON.parseのbatch、Map、ブラウザ・MapLibre・WebKit・GPU等を含まない。Safariの実メモリピークやOOM値ではない。

したがってPhase 1実機結果の後、もしconverter-create / converter-push / converter-finishが負荷原因と分かった場合、2-pass、逐次compact、edge-blockの寿命短縮などを比較すべき。ただし診断前にアルゴリズムを変更しない。

## CIテスト

`tests/decompress-stream-e6-diagnostics.test.js` は、実験ページのinline scriptと実converterを使って次を注入検証する。

- 正常系：小さなschemaVersion 3 fixtureがcomplete。gzip streamは一度だけ生成。IndexedDB write/deleteなし。
- converter missing：converter-global-check。
- metadata 404：metadata-fetch。
- constructor RangeError：converter-create。
- nodes layout parse failure：converter-push。decompressor受信byte数は正、parser処理byte数は0。
- DecompressionStream API missing：gzip-stream-create。
- invalid gzip：reader-read。

これらはNode上の失敗注入テストであり、iOS Safariの挙動を再現・証明するものではない。

## 未検証

- iOS Safariでの各stageの実際の発生箇所
- JavaScriptCore/WebKitの実メモリピークとJetsamEvent
- Safariでの型付き配列確保・DecompressionStream・ReadableStreamの挙動
- 実機での大規模converter.finish()の成功
- 型付き配列を既存routerに接続した時の経路一致

診断改善後の最初の実機試験は、E6を連続再試行せず、1回のみ行い、診断コピーと可能ならJetsamEventを採取する。
