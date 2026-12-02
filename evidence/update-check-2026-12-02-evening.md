# Just Volleyball 更新確認 — 2026-12-02 夕方（JST）

## ゲームの更新確認

- 更新あり。導入済み・公開ブランチは build **27080244**。現在の日本語パッチ対象は **27074217**。
- 公開更新時刻: **2026-12-02 15:18:49 JST**。SteamCMD metadata API の build/depot manifest はローカル Steam manifest と一致。
- 最新の公式告知は引き続き「1.0.5 Update Log」（09:09:45 JST）。追加ビルド専用の告知は最新3件の公式APIに見当たらない。
- SteamDBの取得結果は旧27074217を示しており古い。今回はローカルmanifestとSteamCMD metadata APIの一致を採用。
- EXEは不変。PCKは `ac889023…` から `e27c69c8…` に更新。導入済み日本語PCKのreceiptとも一致せず、Steamによる置換を確認。
- `.jvja/update.log` の17:54頃の起動確認は `update-skipped` / `installed_compatible: false`。「このゲーム版の日本語化は対応待ち」として旧パッチ適用を回避している。

## パッチのコード更新要否

**更新が必要。既存の挿入処理の変更は現時点では不要と見られるが、ゲームソースの取り込み・対応情報更新・パッチ差分の再生成が必要。**

14120資源を前版オリジナルのバックアップと比較。追加・削除0、変更3。旧新それぞれ3スクリプトの逆コンパイルに成功し差分確認済み。

| 変更資源 | 公式側の変更 | 日本語化への影響 |
| --- | --- | --- |
| `game/core/game_config.gdc` | 短時間マッチング優先の既定値をtrueに変更。`QUICK_PICK_REV`と保存済み設定の移行を追加 | パッチ対象。旧差分の元資源ハッシュと不一致。新版ソースに日本語化を挿入して再生成する必要あり |
| `game/net/host_pick.gdc` | ホスト選択でプレイヤー別Ping上限を確認 | パッチ対象外。新版を保持 |
| `game/net/quick_play.gdc` | Ping測定・参加判定・ホスト選択への制限の渡し方を修正 | パッチ対象外。新版を保持 |

- `game_config.gd` の `TranslationServer.set_locale("en")` は1箇所のまま。既存のbootstrap挿入ロジックが使える見込み。
- 48パッチ項目のうち、元資源が変わったのは上記1項目。対象の消失・追加資源名の衝突なし。
- 既存パッケージの全payloadハッシュとソースsnapshotは正常。今回の問題は破損ではなく、ゲーム更新による非互換。
- 変更差分に新たなプレイヤー向けUI文言は確認されず。ネットワーク判定の診断文字列の変更あり。翻訳カタログの追加は現時点では不要と見られる。

対応時は、新版game_configソースを取り込み、`evidence/installed-build.json`等の対応情報を更新して差分を再生成する。既存の設定移行を維持し、使い捨てコピーで差分検証、再適用・復元、起動・設定確認を行い、新EXE/PCK組に対応する署名付き翻訳更新を公開する。旧バックアップで現在のPCKを復元しない。

今回は調査のみ。パッチコード・ゲームファイルの変更、インストール、復元、ゲーム起動、公開は実施していない。

詳細データ: `evidence/update-check-2026-12-02-evening.json`。復元ソース・差分はgit対象外の `work/update-2026-12-02-evening/` に保持。

Sources:
- Official Steam News: https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid=5037200&count=3&maxlength=0
- Public branch metadata (third-party SteamCMD API): https://api.steamcmd.net/v1/info/5037200
- Local Steam manifest: F:/SteamLibrary/steamapps/appmanifest_5037200.acf
- SteamDB (stale response): https://steamdb.info/app/5037200/depots/
