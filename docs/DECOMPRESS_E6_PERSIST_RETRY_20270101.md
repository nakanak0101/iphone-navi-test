# E6診断チェックポイントの保存失敗リトライ（2027-01-01）

## 問題

E6のチャンク処理では、`setE6Stage()` が `saveE6Diagnostic()` の戻り値を返すが、呼び出し側は結果を確認せず `lastDurableStageBytes` を更新していた。

そのため、localStorageへの保存に失敗しても、保存済みbyte watermarkだけが進み、次の32MiB境界まで診断保存の再試行が抑制される可能性があった。

同じ問題は、チャンク処理後の `reader-read` stageでも発生していた。

## 修正

- `converter-push` と `reader-read` の両方で、`setE6Stage()` の戻り値を確認する。
- 保存成功時のみ `lastDurableStageBytes` を進める。
- 保存失敗時は `persistRetryPending` を立て、次チャンクで境界サイズに関係なく再試行する。
- 再試行が成功したらretry flagを解除し、以降は初回＋32MiB／parser checkpointという既存 cadence に戻る。
- localStorage書き込み自体の頻度を通常時に増やさない。

## テスト

`tests/decompress-stream-e6-diagnostics.test.js` に失敗注入を追加する。

1. 1チャンク目の `converter-push` 診断保存をthrowさせる。
2. 1チャンク目の `reader-read` 診断保存もthrowさせる。
3. 2チャンク目の `converter-push` で再試行が行われ、保存成功することを確認。
4. 32MiB未満の次のチャンクで不要な再保存が続かないことを確認。
5. E6変換自体がcompleteし、IndexedDB put/deleteがないことを確認。

このテストはNode VM上のlocalStorage失敗注入であり、Safari実機での書き込み失敗頻度やJetsam挙動を示さない。

## 範囲・保護

- E6診断専用の永続化ロジックのみ。
- schemaVersion 3 JSON.gz、converter形式、router、既定読み込み経路は変更しない。
- IndexedDB / Cache Storage / manifest / Site Dataは変更・削除しない。
- Pages / Firebase deployなし。
- Draft PRとして検証し、マージしない。
