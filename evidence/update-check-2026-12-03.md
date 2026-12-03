# Just Volleyball 更新確認（2026-12-03 14:46 JST）

## 結論

更新あり。公開ブランチとインストール済みゲームは **1.0.6 / Build 27107395**。公開更新時刻は **2026-12-03 14:25:50 JST**。パッチの完全対応対象は **27080244** のため、差分と対応メタデータの更新が必要。

公式告知はマッチング調整とソロキューの「avoid parties」の一時削除を説明している。

## 今回の再確認

- SteamCMD APIの公開Build/depotはローカルSteam manifestと一致（depot `6824980220000643531`）。本日先行して調査された1.0.6より新しいBuildは見つからない。
- EXE、PCK、旧バックアップのSHA256は、本日の先行調査 `update-investigation-2026-12-03.json` とすべて同一。
- 旧新版とも14,120資源。変更4件、追加・削除0件。変更は `game_config.gdc`、`net.gdc`、`quick_play.gdc`、`menu.gdc`。
- 48パッチ対象のうち3件（`game_config`、`net`、`menu`）が元資源不一致。48ペイロードとソーススナップショットの検証は成功。
- 実SteamフォルダのPCKは元版のままで、`jvja/` 資源0件、旧receiptの日本語化済みハッシュとも不一致。

## 既存修正との関係・残作業

先行調査後、翻訳初期化を変更済みGameConfigから独立させる対策が `d83521f` で実装済み。`da72c04` と `update-bootstrap-validation.json` では、隔離コピー上で既存文言・日本語フォント、ゲーム版1.0.6と通信PROTO 84の保持、再適用・復元を確認済み。この対策は一部翻訳を使うための互換適用であり、3対象資源の正式更新はまだ必要。実Steamフォルダへ適用済みという意味ではない。

完全対応には新版の `game_config`・`net`・`menu` を元に差分を再生成し、Build/PCKハッシュ等を更新する。旧通信PROTO 83へ戻さず、新版の `quick_play` を保持する。対応版の適用・起動・通信の検証が必要。

今回は調査のみ。パッチコード・ゲームファイルの変更、ゲーム起動、適用・復元、公開は実施していない。

## 根拠

- 公開Build: https://api.steamcmd.net/v1/info/5037200
- 公式Steam News API: https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid=5037200&count=3&maxlength=0
- 公式1.0.6告知: https://steamcommunity.com/games/5037200/announcements/detail/1851095567571587
- 今回の機械可読結果: `evidence/update-check-2026-12-03.json`
- 先行詳細調査: `evidence/update-investigation-2026-12-03.md`
- 先行互換適用検証: `evidence/update-bootstrap-validation.json`
