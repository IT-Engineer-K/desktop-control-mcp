# Security Policy

## セキュリティ設計と安全境界

`desktop-control-mcp` はローカル環境（stdio トランスポート）で動作し、外部ネットワークへデータを送信しません。

### 組み込みの安全機構

1. **ESC 緊急停止**
   - `SafetyController` が 20ms 間隔で `ESC` キー押下を監視します。
   - `ESC` を検知すると操作を中断し、`resume_control()` が明示的に呼ばれるまで入力系ツールを拒否します。
2. **PyAutoGUI FailSafe**
   - `pyautogui.FAILSAFE = True` を有効にしています。マウスカーソルを画面四隅に移動すると操作が中断されます。
3. **視覚オーバーレイ**
   - 操作中であることを画面枠と右上バッジで常時明示します。
4. **危険ショートカットのブロック**
   - `Ctrl+Alt+Delete`、`Win+L` は `press_hotkey` で実行できません。
5. **監査ログの機密保護**
   - `type_text` の監査ログには入力文字列を記録せず、文字数と Enter 押下有無のみを記録します。

### 想定外の挙動・脆弱性の報告

セキュリティ上の問題を見つけた場合は、公開 Issue ではなくリポジトリ管理者の連絡手段または GitHub の Private Vulnerability Reporting から報告してください。
