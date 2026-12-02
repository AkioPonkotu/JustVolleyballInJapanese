# just volleyball 日本語化MOD

Windows用の非公式MODです。

対応版：1.0.5（Steam Build 27074217）。

## 導入方法

1. ゲームを終了します。
2. [最新Release](https://github.com/AkioPonkotu/JustVolleyballInJapanese/releases/latest)の[JustVolleyballJA.exeをダウンロード](https://github.com/AkioPonkotu/JustVolleyballInJapanese/releases/latest/download/JustVolleyballJA.exe)します。
3. exeを起動し、自動入力されたゲームフォルダーを確認します。
4. 自動更新する場合は「ゲーム起動時に日本語化を自動更新する」にチェックし、「日本語化を適用 →」を押します。

フォルダーが見つからない場合：Steamでゲームを右クリック →「管理」→「ローカルファイルを閲覧」で開く場所を、exeの「参照…」から選んでください。

自動更新を有効にすると、Ultimate ASI Loader（`winmm.dll`）、小さな起動処理（`JVJA.asi`）、更新・適用ツールを配置します。Steamの「プレイ」でもEXEの直接起動でも更新を確認します。更新が必要な場合だけ署名を検証して取得し、ゲームを終了して適用・再起動します。初回以降、翻訳・適用ツール・DLLの更新のためにEXEを再ダウンロードする必要はありません。

通信できない場合は対応する導入済みパッチで起動します。未対応のゲーム版へ旧パッチは適用しません。更新失敗時は直前の状態へ復元します。別MODの `winmm.dll` が既にある場合は導入を停止します。

自動更新だけの解除は、ゲーム終了後にチェックを外して再適用してください。日本語化も解除する場合は「元に戻す」を押してください。

診断ログ：ゲームフォルダーの `.jvja/update.log`。Steamの整合性確認などで追加ファイルが削除された場合はEXEから再導入してください。
MOD更新時も「日本語化を適用」で更新できます。適用済みの場合は自動で元に戻してから再適用します。

Steamで本体が対応する新版に更新された場合も、同じ操作で再適用できます。旧版のバックアップは `.previous-…` 付きで別に保存し、新版のバックアップを作成します。
