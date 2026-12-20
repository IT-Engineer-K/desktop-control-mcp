# desktop-control-mcp

Windows 環境向けのデスクトップ GUI 操作 MCP サーバーです。  
MCP 対応エージェント（Antigravity 等）に、画面の取得・ウィンドウ操作・マウス／キーボード入力ツールを提供します。

- [English README](./README.en.md)
- [セキュリティ方針 (SECURITY.md)](./SECURITY.md)

## 提供ツール（全11種）

- **画面・ウィンドウの把握**
  - `take_screenshot`: プライマリディスプレイのスクリーンショットと実解像度を取得します（DPI スケーリング対応）。
  - `list_windows`: 表示中のウィンドウ一覧と座標を取得します。
  - `focus_window`: 指定したタイトルを含むウィンドウを前面に出します。
- **マウス・キーボード操作**
  - `mouse_move` / `mouse_click` / `mouse_drag` / `mouse_scroll`（ベジェ曲線＋イージングによる滑らかなカーブ移動、`coord_space="screenshot"` による縮小スクショ座標の自動換算、画面四隅の FailSafe 誤爆防止マージンに対応）
  - `type_text`: 日本語を含むテキスト入力に対応します（日本語 IME の干渉を防ぐためクリップボード経由で `Ctrl+V` 入力し、元のテキストクリップボード内容を復元します）。
  - `press_hotkey`: キーの組み合わせを実行します（`Ctrl+Alt+Delete`・`Win+L` はブロックします）。
- **状態確認・安全制御**
  - `get_status`: 画面解像度・カーソル位置・緊急停止状態・オーバーレイ状態・監査ログ出力先を返します。
  - `resume_control`: `ESC` 緊急停止によるロックを解除します。

## 安全機能

- **ESC 緊急停止**: 約 20ms 間隔のバックグラウンド監視により、`ESC` キー押下を検知すると進行中のステップを中断し、`resume_control()` が呼ばれるまで操作系ツール（`focus_window`・マウス・キーボード）をロックします。
- **視覚インジケーター**: 操作系ツールの実行中、プライマリディスプレイの外枠・右上バッジ（`● AI操作中 ... [ESC停止]`）に加え、ポインタ周囲に専用の青いリング（`AI` 表示）・移動軌跡・クリック時の波紋をクリックスルーで表示し、操作終了後に自動で非表示にします。OS のシステムカーソル自体は書き換えないため、異常終了時も元のカーソルに影響しません。
- **監査ログ**: 実行した操作内容を `~/.desktop-control-mcp/audit.jsonl` に記録します。機密情報の保存を避けるため、`type_text` のログには本文ではなく文字数と Enter 押下有無のみを記録します。

## 動作要件

- Windows 10 / 11
- Python 3.10 以上

## インストール

```powershell
git clone https://github.com/IT-Engineer-K/desktop-control-mcp.git
cd desktop-control-mcp
pip install -e .
```

## MCP クライアント設定例

`mcp_config.json` に以下を追加します。

```json
{
  "mcpServers": {
    "desktop-control-mcp": {
      "command": "python",
      "args": [
        "-m",
        "desktop_control_mcp.server"
      ]
    }
  }
}
```

### 環境変数（任意）

- `DESKTOP_CONTROL_OVERLAY`: `0` を指定すると視覚オーバーレイを無効化します（既定値: `1`）。
- `DESKTOP_CONTROL_LOG_PATH`: 監査ログの出力先パスを変更します（既定値: `~/.desktop-control-mcp/audit.jsonl`）。

## 利用上の注意

- 本ツールはローカル PC のマウスとキーボードを直接操作します。
- 意図しないクリックや削除を防ぐため、重要な画面での利用時は画面を確認し、違和感があれば `ESC` キーで停止してください。
- 外部サービスの利用規約で自動操作が制限されている場面では、各サービスの規約に従って利用してください。
- 詳細なセキュリティ方針は [SECURITY.md](./SECURITY.md) を参照してください。

## ライセンス

MIT License（[LICENSE](./LICENSE)）
