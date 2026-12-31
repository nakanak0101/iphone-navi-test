# Phase 1・E7 MapLibre文脈差比較（Draft候補）

## 目的

E6は地図のない実験ページで保存済みrouting Blobをストリーム変換する。通常のSafe Mode再試行では、起動直後に復旧したMapLibre地図が表示されたまま道路データ展開に入るため、E6単体とアプリ再試行の差にはWebGL地図・PMTilesプロトコル・タイル参照の影響が含まれる可能性がある。

E7は、同じアプリ・同じ保存済みデータ・同じ再試行処理で、次の2条件を比較するための手動・隠しフラグ実験である。

- A: 通常の再試行。MapLibre地図を表示したまま loadOfflineRegion("chiba") を実行する。
- B: 専用クエリ ?naviDecompressMapRelease=1 があるときだけ、再試行直前にMapLibreのMapを remove() し、PMTilesプロトコル登録を解除してProtocol/Archive参照を破棄してから loadOfflineRegion("chiba") を実行する。

デフォルトは常にA。隠しフラグを指定しない通常起動・通常再試行の挙動は変えない。

## 実装境界

- releaseForMemoryTest() はMapLibre初期化中なら待機し、readyなMapがある場合にのみ解放する。readyでない場合は not-ready を返してE7試行を中止する。
- Mapのidleイベント、GPS marker animation frameを解除し、map.remove() を呼ぶ。
- maplibregl.removeProtocol("pmtiles") でプロトコル登録を解除し、protocol参照をnullにする。これによりPMTiles Protocolが保持するarchive Mapへの参照も切る。
- 失敗時はSafe Modeを維持する。既存のcatch経路は !NaviMapLibre.isReady() の場合に通常のmap-only地図復旧を試す。したがって、失敗表示の時点ではMapLibreが再初期化される可能性があるが、道路データ展開中に地図を保持するかどうかは比較できる。
- MapLibreが使う共有worker・ブラウザ全体のキャッシュ・OSのメモリページを完全解放できることまでは保証しない。E7はMap/WebGL/Protocol参照を切る操作であり、OSメモリ量の証明ではない。
- IndexedDB、Cache Storage、PMTilesファイル、manifest、Service Worker、Site Dataは削除・更新しない。PMTiles Protocolのアーカイブ参照をメモリ上で解放するのみ。
- 地図は成功時に既存の loadOfflineRegion() のtiles段階で通常の初期化経路により再構築される。Phase 2のストリーム読み込み本実装は含まない。

## 実験記録

アプリは専用localStorageキー iphone-navi:map-release-experiment:v1 に以下の固定項目だけ記録する。

- mode: map-active / map-released
- BUILD_ID、開始時刻、各phase、phaseStartedAt
- MapLibreが開始時readyだったか、releaseを試みたか、成功したか、固定reason enum、releaseDurationMs
- decompressStartedAt / decompressCompletedAt / decompressDurationMs
- outcome: in-progress / success / failed、failedPhase

生の例外文字列、GPS座標、住所、検索文字列、経路情報は保存しない。OSにプロセスを強制終了された場合はJavaScriptのcatch/finallyは動かず、最後の in-progress phase/phaseStartedAt が残る。これは停止原因やJetsamを証明しない。JetsamEventが取得できた場合だけ独立に記録する。

## 実験手順

同じiPhone・同じ保存データで、Safariを完全終了し、ほかのタブやアプリを閉じ、低電力モードOFF・バッテリー50%以上の条件を揃える。

1. A: 通常のSafe Mode再試行。クエリを付けずに開く。結果の mode=map-active、mapWasReady、phase、decompressDurationMs、outcomeを記録。
2. Safariを完全終了。
3. B: 同じ候補を ?naviDecompressMapRelease=1 付きで開き、同じ保存済みデータを使って再試行。mode=map-released と releaseSucceeded=true を確認してから比較に使う。
4. 各条件1回ずつ比較し、強制終了時は繰り返し再試行しない。必要なら別日に条件を変えずに繰り返す。

結果を比較する際、Aで mapWasReady !== true、Bで releaseSucceeded !== true なら、その試行は有効な比較として扱わない。

## 判定

- Aが失敗し、Bがdecompressを通過するなら、MapLibre/WebGL/PMTiles参照とのメモリ競合が有力になる。ただし単一回だけで原因確定とはしない。
- A/Bとも同じphaseで失敗したら、MapLibre解放だけでは不足し、E1/E6の結果に従い2パス方式・地域分割・データ削減を検討する。
- A/Bとも通過しても、Safari完全終了後の再起動を含む複数回の実機試験が終わるまで実機PASSとはしない。

## 検証範囲と未検証

Node VMテストで map.remove()・protocol unregister・再初期化を検証する。iPhone SafariのWebKitメモリ回収、Jetsam、実機比較結果は未検証。E7はPhase 1の調査だけであり、Phase 2/3/4の製品実装や既定経路切替は含まない。
