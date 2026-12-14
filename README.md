# desktop-control-mcp

Windows 環境向けのデスクトップ GUI 操作 MCP サーバーです。  
MCP 対応エージェント（Antigravity、Claude Code 等）に、画面の取得・ウィンドウ操作・マウス／キーボード入力ツールを提供します。

## 主な機能

- **画面・ウィンドウの把握**
  - `take_screenshot`: プライマリディスプレイのスクリーンショットと実解像度を取得します（DPI スケーリング対応）。
  - `list_windows`: 表示中のウィンドウ一覧と座標を取得します。
  - `focus_window`: 指定したタイトルを含むウィンドウを前面に出します。
- **マウス・キーボード操作**
  - `mouse_move` / `mouse_click` / `mouse_drag` / `mouse_scroll`
  - `type_text`: ASCII 入力および日本語を含む Unicode 入力に対応します（クリップボード経由で入力し、元のクリップボード内容を復元します）。
  - `press_hotkey`: キーの組み合わせを実行します（OS レベルの危険なショートカットはブロックします）。
- **安全機能**
  - **ESC 緊急停止**: バックグラウンド監視により、操作中に `ESC` キーを押すと即座に操作を中断し、`resume_control()` が呼ばれるまで入力系ツールをロックします。
  - **視覚インジケーター**: 操作中は画面外枠と右上にクリックスルーのオーバーレイ（`● AI操作中 ... [ESC停止]`）を表示します。クリックやフォーカスを妨げません。
  - **監査ログ**: 実行した操作と座標を `~/.desktop-control-mcp/audit.jsonl` に記録します。機密情報の保存を避けるため、`type_text` のログには本文ではなく文字数のみを記録します。

## 動作要件

- Windows 10 / 11
- Python 3.10 以上

## インストール

```powershell
git clone https://github.com/IT-Engineer-K/desktop-control-mcp.git
cd desktop-control-mcp
pip install -e .
```

## MCP クライアント設定例（Antigravity 等）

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
