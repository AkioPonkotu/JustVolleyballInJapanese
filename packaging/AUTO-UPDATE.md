# 起動時自動更新

## 配布構成と契約

- `JustVolleyballJA.exe`：初回導入・設定・解除用。初期データとランタイムを内蔵し、オフライン導入も可能。
- `runtime.zip`：公式 Ultimate ASI Loader v10.1.0 x64、`JVJA.asi`、独立した `updater.exe`、UALのMITライセンス。更新ツール内にはPython等の依存ライセンスも内蔵。
- `translation.zip`：既存の `manifest.json`、翻訳差分、フォントとライセンス。ゲーム本体・鍵・復元ソースを含まない。
- `update.json`：Ed25519署名付き一覧。署名対象のJSONをBase64で保持し、元バイト列を検証する。公開鍵はツール内の `update_trust.py` に固定。

`update-versions.json` でローダー、起動処理、適用エンジン、ヘルパー、翻訳を別々に管理する。各ZIPのサイズ・SHA256、ランタイム内の各ファイルのSHA256、対応ゲームのBuild ID・EXE/PCKハッシュ、翻訳manifestのSHA256を署名対象に含める。Build IDは表示用で、適用可否はファイルの一致で決める。

エンジンの外部契約は `--apply-package --game-dir <dir> --package <dir>`、成功コード0、既存形式の復元可能なreceiptである（`apply_protocol=1`）。新しい適用方式もこの契約で配信できる。契約自体の非互換変更は現行ヘルパーでは拒否する。現在の配布一覧は1.0.5用で、旧版対応を残す場合は `patches` に過去の不変URLのエントリーも含める。

## 起動・交換・復元

ゲームの静的インポート `WINMM.dll` からUALを読み込む。UALがローダーロック外で呼ぶ `InitializeASI` で更新ツールを起動する。DllMainではスレッド待機・通信・パッチ処理を行わない。通常起動の引数をWindowsの引数規則で保持し、Steam環境と作業フォルダーを継承する。

更新が不要ならゲームを継続する。必要なら一時領域へ取得し、ツールは42を返す。ASIがゲームを終了し、更新ツールをコピーした小さなヘルパープロセスが対象PIDの終了を待つ。そこで署名とハッシュを再検証し、新エンジンで翻訳を適用する。DLL・更新ツール自身は使用中でなくなってから原子的に交換する。再起動用の環境フラグはASIが一度だけ消費し、更新ループを防ぐ。

ゲームごとの名前付きmutexでゲームの二重起動を止め、OSのバイトロックでGUI・更新ツール・ヘルパーを排他する。ヘルパーは対象PIDだけでなく、他の `volleyball.exe` がないことも確認する。

変更前に管理対象のPCK・バックアップ・receipt・DLL・更新ツール・状態を `.jvja/recovery/` へ保存し、ハッシュ付きjournalを先にフラッシュする。例外時に全体を戻す。プロセスが強制終了した場合は次の起動でゲームを終了させてjournalから復元する。復元コピーが壊れていれば復元も再起動も中止し、journalを残す。新旧のゲームバックアップを取り違えない。正常完了後に復元コピーを削除する。

通信失敗は導入済みの対応パッチで継続する。全体ハッシュが未知の版では、現在の署名付き一覧に含まれるパッチを順に検査し、ファイル単位の互換適用を試みる。各差分は元リソースのSHA256が一致する場合だけ適用し、変更・削除されたリソースはそのまま残す。追加リソースが既に存在する場合は競合として拒否する。すべてのペイロードのハッシュを、スキップするリソースも含めて検証する。

`compatibility_required` に列挙した翻訳初期化スクリプト、辞書、日本語フォントがすべて適用可能であることを必須とする。このメタデータのない旧パッケージも同じ初期化ファイル群を必須とする。EXE内の既存オフセットから得た鍵でPCKの検証付き復号ができない場合や、必須ファイルが変更されている場合は中止して通知する。異なるゲーム内スクリプト間のAPI互換性までは保証しない。

起動中の事前検査ではPCKを変更しない。ゲーム終了後にEXE/PCKの全体ハッシュ、署名、ペイロード、各リソースを再検証してから新エンジンで適用する。receiptには実際のEXE・元PCKのハッシュと `mode`（`full` / `compatible`）、`applied_files`、`skipped_files` を記録する。互換適用後は同じ版へ再適用・再起動を繰り返さず、正式対応パッケージ公開時は元PCKから再適用する。PCKが更新された場合は旧バックアップを別保存し、現行版を新たにバックアップする。EXEのみの更新時も既存の検証済み元PCKから再構築し、旧パッチ済みPCKをバックアップとして使わない。

ダウンロードのHTTPS・配布リポジトリ・サイズを制限し、ZIPのパス脱出・重複名・シンボリックリンク・過大展開を拒否する。署名不正・期限切れ・既に見たsequenceより古い一覧は採用しない。旧エンジン1.0系は未対応版でランタイム取得前に停止するため、この機能への初回移行は新しい配布EXEの再適用が必要である。

自動更新解除で起動DLL、ASI、更新ツール、キャッシュ、ヘルパーを削除する。設定と診断ログは残す。「元に戻す」ではPCKも復元する。他MODと競合するDLLは上書きしない。
「自動更新だけを解除」はゲーム版の対応可否に依存せず、EXE・PCK・ゲームバックアップを変更せずに起動用ファイルを取り外す。

## 保守・署名鍵

初回だけWindows上で `uv run --python 3.12 --with-requirements requirements-build.txt python tools/update_signing.py --initialize --configure-github` を実行する。ローカル秘密鍵は `.local/update-signing.dpapi` にWindows DPAPIで保護し、Actionsには `JVJA_SIGNING_KEY` Secretとして登録する。秘密鍵をソース・ZIP・EXEへ含めない。鍵を変更すると既存クライアントは新署名を受理しないため、既存鍵を維持する。

Actionsは翻訳とテストを検証し、MSVCでASI、PyInstallerでエンジン、配布インストーラーを生成し、署名して4ファイルを同一Releaseへ公開する。`update.json` は最新Releaseの固定URLから取得し、ZIPは署名内の不変タグURLから取得する。署名の有効期間は180日。更新しない期間も期限前に新しい署名済みReleaseを発行する。失効後も現在の対応パッチで起動できる。

ローカルビルドは `package_updates.py --runtime work/auto-runtime --output dist/auto-update --tag <tag> --zig <zig.exe>`、続いて `package_release.py --exe-only --output dist/auto-update --runtime work/auto-runtime`。Zig指定を省く場合はMSVC開発者環境で実行する。公式UAL ZIPのバージョンとSHA256は生成スクリプトに固定している。

## 検証

`python -m unittest discover -s tests -v` で署名・改ざん・失効・リプレイ、翻訳と新エンジンの適用、ツール自身とDLLの交換、失敗・中断後の復元、通信断、未対応版、競合DLL、排他、解除を確認する。

`tools/verify_auto_update.py` は実ゲームのコピーでUAL→ASI→凍結EXEの呼び出しとゲームの正常終了を検証する。Steam起動、実Release経由の更新、画面は別途実機で確認し、結果を `evidence/` に記録する。
