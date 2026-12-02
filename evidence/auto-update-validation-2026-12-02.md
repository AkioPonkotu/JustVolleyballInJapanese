# 自動更新の実装・配布・検証（2026-12-02）

対象：Windows x64、Just Volleyball 1.0.5 / Steam Build 27074217。

配布：[build-18-1](https://github.com/AkioPonkotu/JustVolleyballInJapanese/releases/tag/build-18-1)。ソース `31e8fbe`。最終版の [GitHub Actions](https://github.com/AkioPonkotu/JustVolleyballInJapanese/actions/runs/46789160261) は、37件のテスト、翻訳・差分検証、MSVC/PyInstallerビルド、EXEスモークテスト、署名・Release公開まで成功した。

## 1. DLL経由の通常起動

実EXEの静的インポートに `WINMM.dll` があることを確認し、公式UAL v10.1.0 x64を `winmm.dll` として利用した。配布ZIPのSHA256はGitHubのasset digestと一致した。ASIは `InitializeASI` で外部更新ツールを起動し、DllMainでは起動・通信・待機しない。

ゲームのコピーで実DLLから凍結更新ツールが呼ばれ、更新先404時も日本語化を維持し、ゲーム終了コード0・ERRORなしを確認した（[native記録](auto-update-native.json)）。

Steam管理下の実インストールでは、直接起動が終了コード0、ERRORなし。二重起動の2本目は約0.047秒で終了し、1本目は継続した（[直接起動記録](auto-update-installed-startup.json)）。

Steamの起動選択で通常の「プレイ」を選び、ゲームの親プロセスがSteamであること、日本語タイトル・メニューの表示とキーボード操作を確認した。さらに導入済みエンジン1.0.0から1.0.2を検出し、元PIDの終了、ヘルパー適用、自動再起動、日本語メニューの操作まで確認した。更新ループは発生していない（[Steam記録](auto-update-steam.json)、[再起動後のタイトル](auto-update-steam-restarted.png)）。

## 2. 配布物と版の分離

Releaseに初回用EXE、`runtime.zip`、`translation.zip`、署名付き `update.json` を分けて公開した。ローダー10.1.0、起動処理1.0.0、適用エンジン1.0.2、ヘルパー1.0.0、翻訳1.0.5.1、適用契約1を管理する。対応Build IDと元EXE/PCKハッシュも署名内に保持する。

## 3. 署名付き自動更新と自己更新

最終公開Releaseから、ログイン不要の通常HTTPS経路で署名付き一覧と実ZIPを取得した。検証用コピーには訳文1件を「更新前のプレイ」に変えた基準パッチと旧ランタイムを導入した。起動すると実Releaseの新翻訳、MSVC製ASI、新更新EXEを取得し、新エンジンによる適用、DLL/EXE交換、引数を保持した再起動が成功した。

生成PCK中の翻訳JSONが配布元とバイト単位で一致し、ランタイム各ファイルのハッシュも署名内と一致した。次回起動は `up-to-date` となり、再適用・再起動しなかった（[実ダウンロード記録](auto-update-live.json)）。

## 4. 設定と解除

[最終版の画面](auto-update-ui.png) でチェック項目、有効状態の読み込み、「自動更新だけを解除」ボタンを確認した。チェックの切り替えも確認した。

配布EXE単体をPython/uvなしのPATHで実行し、自動更新の有効化、ツール配置、未知版EXEを模した状態での自動更新単独解除、キャッシュ削除、PCK・バックアップ・EXEの維持を確認した。EXEを戻して完全解除すると元PCKへ一致した（[最終EXEの設定記録](auto-update-settings.json)）。

## 5. 異常時の処理

37件の自動テストで署名改ざん、別鍵、期限切れ、古いsequence、ZIPのパス脱出・重複名、破損ダウンロード、未対応ゲーム、通信失敗、競合DLL、二重更新、エンジン失敗、DLL/EXE交換後の失敗、journalからの復旧、復旧コピー破損時の停止、親プロセス未終了時の再起動禁止を検証した。

異常系の復旧確認は一時ディレクトリーへの障害注入による。実機の電源断、ディスク故障、将来の未公開ゲーム版での試験ではない。対応版の更新・旧バックアップ保存は既存テストで、未対応版の解除は配布EXEでも確認した。

## 6. 配布と最終状態

段階別に実装をコミット・pushし、Actionsから最終Releaseを公開した。配布EXEのSHA256は `5e592163ab0842b0a772ea3c285ecfc19649113fd2885497336def940ea6ec31`。

初回版の配布EXEでも日本語パス・別作業ディレクトリー・外部データなし・Pythonなしでの適用/再適用/復元、改変PCK/EXEの拒否、Steam更新後の旧バックアップ保存を確認した（[配布EXE検証](patch-validation.json)）。最終版EXEは上記の設定・未対応版解除・復元を確認した。

実インストール先は、自動更新を有効にしたままエンジン1.0.2、翻訳1.0.5.1へ更新済み。署名とランタイム全ハッシュ、PCK/バックアップ/receiptの整合、未完了journalがないことを確認した。検証で起動したゲームは終了した。元の旧ゲーム版バックアップも保持している。

保守手順と更新契約は [AUTO-UPDATE.md](../packaging/AUTO-UPDATE.md)。署名鍵はDPAPI保護のローカルファイルとActions Secretに保管し、配布物へ含めていない。
