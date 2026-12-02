# Steam build 27080244 / 日本語化 1.0.5.2 検証

## パッチ更新

- 新版 `game_config.gd` を取り込み、公式の `QUICK_PICK_REV`、短時間マッチング優先の既定値と既存設定移行を維持して日本語化を再挿入。
- Steam build、オリジナルPCKハッシュ、対応READMEと翻訳更新バージョンを更新。パッチ差分は `game/core/game_config.gdc` の1件だけ再生成。翻訳2632エントリ、2429メッセージ、ガイド203項目は維持。
- コード・payload更新コミット: `39e3285`。

## 検証

- 37 unit tests、翻訳カタログ、全payloadとsource snapshot検証が成功。
- 実行時21項目が成功、exit 0 / runtime errors 0。旧設定の短時間優先移行、レベル設定の保持、移行revision保存、新形式で選んだfalseの維持を含む。
- 日本語ロケール・文脈別翻訳・フォント・ガイド等の基本8項目も成功。
- standalone EXEをPython/uvなしのPATH、日本語パス、別cwdから検証。導入・再導入・復元、Steam更新前バックアップの退避、改変PCK/変更EXEの適用・復元拒否が成功。
- 48パッチ資源の結果ハッシュを確認し、その他14077のオリジナル資源エントリを保持。`host_pick.gdc` と `quick_play.gdc` の公式修正を旧版で上書きしていない。
- 対応元PCK SHA256: `e27c69c8e8aa23bb16c4d36e00f3d1626aef91b8bf1f01e72f27b027788e0700`。
- 検証済み日本語PCK SHA256: `a01e3eab6912db8084b12a7024acf8ae2386aa92d7004d7533c66efb67665f0d`。
- 詳細: `patch-validation.json`、`runtime-27080244-validation.json`。
- 検証用EXE操作と実行時テストの同時実行では起動ガードが一度作動。実行時テスト終了後にEXE検証を単独再実行し全項目成功。
- オンライン対戦は未検証。画面構成・文言は変更していない。

## 公開・実機導入

- GitHub Actions run `46848675958` が成功。署名付き配信とEXEを [build-20-1](https://github.com/AkioPonkotu/JustVolleyballInJapanese/releases/tag/build-20-1) として公開。
- 公開feedのEd25519署名、アーカイブハッシュ、アーカイブ内manifestハッシュを検証。ローカルとCIのmanifestは改行コードが異なるため、JSON内容の一致も確認。
- 公開EXEを使用してSteamフォルダーへ再適用。自動更新有効。48資源のハッシュとreceipt、全runtimeファイルの署名付きfeedとの一致を確認。
- 新版オリジナルPCKを現在のバックアップに保存。前版バックアップを `.previous-ac8890236e40` で保存。
- 実フォルダーからの起動成功。2429メッセージの日本語化を読み込み、更新ログが `up-to-date`。重複起動の抑止も正常、runtime errors 0。テスト起動したゲームは終了済み。
- 導入記録: `installation-27080244-validation.json`。起動記録: `auto-update-installed-startup.json`。
