# iPhone NAVI N4 実機総合テスト計画

この文書はユーザーがiPhone上で行う実機確認の記録用です。CI・Node VM・偽IndexedDBの結果を実機PASSへ読み替えません。未実施のセルは「未実施」のままにします。

## 対象ビルド

| 項目 | 値 |
|---|---|
| 基準 | N4累積候補 + PR-L1 |
| 期待する統合元 | Draft PR #78〜#89（11件） |
| BUILD_ID | 実機で /data/build-info.json を開いて記録 |
| build-info.githubSha | 実機で記録 |
| build-info.integrationBranch | integration/run169-n4-cumulative-device-candidate-20261231 |
| build-info.includedPrs | #78, #79, #81, #82, #83, #84, #85, #86, #87, #88, #89 |
| デプロイ | 禁止（ローカルHTTPでの実機確認のみ） |

## 実施前の安全事項

- N4はテスト候補です。通常利用中の本番データを上書きせず、ローカルHTTPのテスト環境で確認してください。
- Safariのサイトデータ削除は行わないでください。保存済みIndexedDBの道路データも消える可能性があります。
- 「一部欠落」テストのためにIndexedDBのキーを削除する場合は、復元用データを確保した使い捨てテスト環境に限ります。唯一の保存データを削除しないでください。
- GPS権限テストは、位置情報を使うアプリを閉じた状態で始め、許可・拒否・再許可を一つずつ記録してください。
- decompress実験はSafari/WebKitプロセスを終了させる可能性があります。低電力モードOFF、バッテリー50%以上、他のSafariタブ・アプリを閉じてください。実験の間はSafariを完全終了してから次へ進み、落ちた場合に連続再試行しないでください。
- 座標、住所、検索語、目的地、経路内容、道路名は診断コピーや記録へ貼り付けないでください。

## 実機確認に使う候補ビルド（Run #58）

2026年12月31日に作成した、現時点のテスト対象を固定します。PRのソースZIPではなく、必ず次のGitHub Actions Artifactを取得してください。

| 項目 | 値 |
|---|---|
| Run | [#58](https://github.com/nakanak0101/iphone-navi-test/actions/runs/52956589029) |
| Run結果 | SUCCESS |
| Artifact名 | `run169-n4-cumulative-device-candidate` |
| Artifact ID | `18327350195` |
| BUILD_ID | `26f69921145f` |
| build-info.githubSha | `ca9b26a69b296102031bfec749903d6f165c7ac1` |
| integrationBranch | `integration/run169-n4-cumulative-device-candidate-20261231` |
| アプリ用ZIP SHA-256 | `b7a4995a081ea75fe6bac88584e35933e0c95972d8e17971944737c666d7476f` |
| アプリ用ZIPサイズ | 188,309,400 bytes |
| 追加レイアウト変更 | PR #95 portrait map viewport CSS overlay |

この候補の `build-info.includedPrs` は #78, #79, #81〜#89（#80を除く11件）です。PR #95の地図表示CSSは候補作成時の追加overlayとして適用されています。`TEST_CANDIDATE_NOT_RELEASE.txt` を含み、`derivedCandidate=true` です。CIのDeploy Guardも公開・deploy不可を確認しています。**通常利用向けリリースではありません。ローカルHTTPでの実機試験だけに使用してください。**

### ZIPの展開順

GitHub Actions ArtifactのダウンロードZIPは、アプリ本体のZIPを1つ内包しています。次の順番で2回展開してください。

1. Run #58のArtifact `run169-n4-cumulative-device-candidate`（ID `18327350195`）をダウンロードします。
2. 「ファイル」Appで外側ZIPを展開します。
3. 展開先にある `run169-n4-cumulative-device-candidate.zip` をさらに展開します。
4. **内側ZIPを展開したフォルダー**に `index.html` と `data/build-info.json` があることを確認します。
5. そのフォルダーをa-Shellの `pickFolder` で選び、下記のローカルHTTP手順を実行します。

a-Shellで `pwd` と `ls index.html data/build-info.json` を実行し、内側ZIPを展開したアプリルートを選択できていることを必ず確認してください。外側ZIPの階層や `run169-n4-cumulative-device-candidate.zip` 自体をサーバールートにすると、Safariにはアプリの `index.html` が見えません。

このRun #58候補にも2-pass実験コードは組み込まれていません。2-passはPR #96の隔離実験のままで、今回の実機候補はN4アプリ／PR #95の画面レイアウト確認用です。

## a-ShellでのローカルHTTP準備

N4の配布物はGitHub Actionsの**テスト候補Artifact**から取得します。PRのソースZIPや古いRunのArtifactを混ぜず、実施対象RunのArtifact名・BUILD_ID・SHA-256を記録してください。

1. GitHub Actionsの対象Runを開き、`run169-n4-cumulative-device-candidate` Artifactをダウンロードします。
2. iOS「ファイル」AppでZIPを展開し、展開後に `index.html` と `data/build-info.json` が同じルートにあるフォルダーを確認します。
3. a-Shellを開き、次のコマンドでフォルダー選択を行います。選択後、そのフォルダーが作業ディレクトリになります。

```sh
pickFolder
pwd
ls index.html data/build-info.json
```

4. a-Shellで同じフォルダーからローカルHTTPサーバーを起動します。

```sh
python3 -m http.server 8000 --bind 127.0.0.1
```

5. Safariで次を開きます。

```text
http://127.0.0.1:8000/
```

ルートに `index.html` がない場合はディレクトリ一覧が表示されます。その場合はサーバーを止め、正しいアプリルートへ移動して起動し直してください。ポート8000が使用中なら、別ポート（例：8080）へ変更し、Safari側のURLも同じ番号へ合わせます。

### a-Shellのバックグラウンド制約

- a-ShellにはPython 3とフォルダー選択・ブックマーク機能があります。詳細は[a-Shell公式README](https://github.com/holzschu/a-shell#home-directory)を参照してください。
- Pythonの `http.server` は指定ポートでカレントフォルダーを配信できます。ここでは `--bind 127.0.0.1` として同じiPhone内だけに限定します（[Python公式ドキュメント](https://docs.python.org/3/library/http.server.html)）。
- `http://127.0.0.1` はループバックのため、ブラウザーがセキュアコンテキストとして扱えるローカル開発用Originです。Service Worker等の確認に使えます（[MDN Secure Contexts](https://developer.mozilla.org/en-US/docs/Web/Security/Defenses/Secure_Contexts)）。
- **重要：iOSはa-Shellがバックグラウンドへ移るとアプリを一時停止することがあります。** a-Shell開発者も、Safariからa-Shell内サーバーへアクセスする場合のバックグラウンド制約を説明しています（[a-Shell issue #707](https://github.com/holzschu/a-shell/issues/707)）。Safariへ切り替えた直後は表示できても、あとから行うデータ取得が失敗する可能性があります。
- Safariで接続エラーや後続の `fetch` 失敗が出た場合、まずa-Shellへ戻ってサーバーの動作・要求ログを確認します。サーバー停止・一時停止が原因なら、NAVI本体や展開処理の失敗とは判定せず、**テスト環境要因**として記録してください。
- この制約があるため、a-Shellサーバーが継続動作していることを確認できない状態で、LAB3〜LAB9のメモリ／Jetsam比較を確定しないでください。E1〜E5はネットワーク配信元の違いを結果に混ぜない安定したテスト環境で実施します。
- 終了時はa-Shellへ戻り、サーバーを `Ctrl-C` で停止します。

## 端末情報

| 端末 | iOS | 起動方法（Safari/ホーム画面） | 画面向き | 結果 |
|---|---|---|---|---|
| 未記録 | 未記録 | 未記録 | 未記録 | 未実施 |

## テスト結果記録

各行について、結果・機種・iOS・起動方法・証拠（診断コピー／スクリーンショット／JetsamEvent）を必ず埋めます。画像や診断コピーに位置情報・住所・経路が含まれないことを確認してから共有します。

| ID | テスト | 期待結果／確認点 | 結果 | 機種 | iOS | 起動方法 | 証拠 |
|---|---|---|---|---|---|---|---|
| B1 | /data/build-info.json | BUILD_ID、githubSha、integrationBranch、includedPrsを記録。#78〜#89が揃う | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| B2 | 診断のBuild表示 | build-info・実行中JS・Service WorkerのBUILD_IDが一致 | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| B3 | 由来マーカー | TEST_CANDIDATE_NOT_RELEASE.txt が同梱され、テスト候補と分かる | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| SW1 | 旧候補を起動 | 旧BUILD_ID（例：61e555b80a9e）を記録。千葉県保存状態を記録 | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| SW2 | 新N4候補へ差し替え | ローカルサーバーの配布物を新候補に置換。IndexedDBやSafariサイトデータは消さない | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| SW3 | SW更新通知 | 「新しい版があります」表示、手動再読み込みが可能。勝手に案内中・読込中にreloadしない | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| SW4 | 新Build適用 | 再読み込み後のBuild IDがB1/B2と一致し、旧キャッシュが残っていない | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| SW5 | 保存データ保持 | SW更新後も保存記録が消えず、千葉県保存状態が従前と同じ | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| GPS1 | GPS許可 | 実測位置コールバックが来て「GPS取得 OK」。精度と経過時間が更新 | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| GPS2 | マーカー描画 | GPS取得とは別に「マーカー描画 OK」。MapLibre layer/source、画面内、描画結果を確認 | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| GPS3 | 権限拒否 | 実際のGeolocation code 1でdenied・日本語案内。watching表示や停止ボタン状態が矛盾しない | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| GPS4 | 拒否後の◎再試行 | ◎がGPS停止トグルにならず、実際の要求を行う。APIのdeniedだけで再要求を妨げない | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| GPS5 | 再許可 | 設定でSafari位置情報を許可後、再要求または復帰で測位。実測permissionがgrantedへ戻る | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| GPS6 | 機内モード | code 2/3相当は拒否扱いにせず「GPS信号を待っています」。回復後にactive | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| GPS7 | バックグラウンド復帰 | Safariへ戻った後、GPSが停止表示のまま固まらず再測位。watchdog上限を超えて連発しない | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| GPS8 | 権限診断 | permissionApi・実測permission・permissionMismatch・直近10件イベントが整合。位置情報やUA全文なし | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| FOLLOW1 | Safe Mode初回測位 | 最初の有効なGPS位置で一度だけ地図中心へ移動し、マーカーが見える | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| FOLLOW2 | 手動パン | 地図を指で動かすと自動追従が止まり、地図が現在地へ強制的に戻されない | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| FOLLOW3 | ◎現在地へ | GPS動作中に◎を押すと最後の現在地へ中心移動し、GPS測位は停止しない | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| SCREEN1 | iPhone縦画面 | 地図領域が十分に広く、下部パネルが地図を過度に押しつぶさない | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| SCREEN2 | Safariツールバー | ツールバー表示／非表示の両方で地図・凡例・MapLibre帰属が重ならない | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| SCREEN3 | 横向き | 横向きでも地図・検索・主要ボタンが操作できる | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| SCREEN4 | キーボード | 目的地入力時に入力欄と確定操作がキーボードに隠れない | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| SCREEN5 | 画面サイズ比較 | SE相当・標準・Pro Maxで地図高さ／可視領域比を記録 | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| DIAG1 | 診断幅320〜375px | 横スクロールが発生せず、長い値が折り返される | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| STORE1 | 完全保存 | 「保存済み N/N件の保存記録を確認」相当の文言。保存状態が完全と表示 | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| STORE2 | 部分欠落 | 使い捨てテスト環境で1件を欠落させ、「一部のみ保存」とSafe Modeの「設定を開く」導線を確認 | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| STORE3 | 未保存 | 未保存領域で「未保存」の表示。保存済み地域のデータは変更されない | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| LAB0 | 実験ページ入口 | 診断パネルを開いたときだけリンクが表示され、手動で開ける。自動実行されない | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| LAB1 | 保存済み元の有効状態 | 保存完了のときだけ「保存済みIndexedDB」を選択可能 | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| LAB2 | 保存元の欠落状態 | partial/missingでは保存済み元が無効になり、日本語で理由を表示。Blobを開かない | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| LAB3 | ネットワーク E1 | gzip展開後のバイト数のみ数えて破棄。完了／終了位置を記録 | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| LAB4 | 保存済み E1 | IndexedDB Blobを読み取り、同じgzip展開経路でバイト数のみ数える | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| LAB5 | E3（ネットワーク／保存済み） | TextDecoder逐次変換。各実行の結果を別々に記録 | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| LAB6 | E4（ネットワーク／保存済み） | 展開チャンクをBlob化。結果と終了位置を記録 | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| LAB7 | E2（ネットワーク／保存済み） | Response.text()で文字列化。保存済み側はBlob.stream()経路 | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| LAB8 | E5（ネットワーク／保存済み） | JSON.parseまで実施。実験後のSafari終了／復帰状態を記録 | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |
| LAB9 | JetsamEvent | 落ちた場合のみcom.apple.WebKit.WebContentの終了理由・時刻・該当プロセスを記録 | 未実施 | 未記録 | 未記録 | 未記録 | 未取得 |

## decompress実験の推奨順

各取得元について、次の順で1つずつ実行します。最初はネットワーク元E1から始め、Safariを完全終了してから次の試行に進みます。

1. E1：バイト数だけ数えて破棄
2. E3：逐次TextDecoder
3. E4：展開チャンクをBlob化
4. E2：Response.text()
5. E5：Response.text() + JSON.parse

最初のネットワークE1でSafariが終了した場合は、それ以上進めずJetsamEventを確認してください。保存済み元の試験は、ネットワーク元の結果を保存してから実施します。ネットワーク元が成功しても、保存済みBlob元が同じように成功するとは仮定しません。

重要：L1のE2/E5はアプリと同じBlob→DecompressionStream→Response.text()の呼び出し形を再現しますが、計測用の通過カウンターを挿入しています。完全に同一のプロセス・ピークメモリ挙動を保証するものではありません。

## 結果判定メモ

- E1成功、E2/E3失敗：文字列保持の寄与が疑われる。追加計測が必要。
- E1も失敗：gzip展開またはWebKit処理の段階から調査。OOMと断定せずJetsamEventで照合。
- E4成功、E2/E5失敗：文字列化／JSON.parseによる追加保持を調査。
- ネットワーク元成功、保存済み元失敗：IndexedDB Blob読込・Blob stream経路に差がある可能性。別途比較する。
- JetsamEventが得られない場合：終了理由は「未確認」と記録する。

## 最終記録

実機確認が終わるまで、本ファイルの全項目をPASSに変更しません。未取得の証拠は「未取得」、実施していない試験は「未実施」と記録します。
