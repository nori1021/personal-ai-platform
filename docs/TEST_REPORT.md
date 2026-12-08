# Test Report — Phase 1

実施日: 2026-12-07 / 実施環境: 開発 PC（下記）/ 記載値はすべて実測値です。測定していない項目は `NOT VERIFIED` としています。

## 1. 実行環境（実測）

| 項目 | 値 |
|---|---|
| OS | Windows 11 Home (10.0.26300) |
| GPU | NVIDIA GeForce GTX 1650 Ti, VRAM 4096 MiB, Driver 621.24, CUDA (UMD) 13.5 |
| RAM | 15.4 GB（仕様想定の 8 GB より多い） |
| CPU | 12 logical cores |
| Python | 3.12.10（winget でインストール） |
| Node.js / npm | v24.14.1 / 11.11 |
| Git | 2.47.1 |
| Ollama | 0.40.19（`127.0.0.1:11434` のみで待ち受け） |
| モデル | `qwen2.5:1.5b`（986 MB、今回ダウンロード）, `qwen3:4b`（既存） |

推奨モデルタグ（`qwen2.5:0.5b`, `qwen2.5:1.5b`, `qwen2.5:3b`, `qwen2.5-coder:3b`, `llama3.2:3b`）は Ollama レジストリのマニフェスト取得で全て HTTP 200（存在確認のみ、ダウンロードはしていない）。

## 2. 自動テスト

| 対象 | コマンド | 結果 |
|---|---|---|
| Backend (pytest) | `cd backend; .\.venv\Scripts\python.exe -m pytest` | **49 passed** |
| Frontend (Vitest) | `cd frontend; npm test` | **10 passed** |
| Frontend lint (oxlint) | `npm run lint` | 0 warnings / 0 errors |
| Frontend type check + build | `npm run build`（`tsc -b && vite build`） | 成功 |

Backend テストは MockProvider と、Ollama API を `httpx.MockTransport` で模したテストで構成され、実 Ollama には依存しません。

主な内容:

- 認証: health の公開範囲、キーなし/不正キー拒否、`X-API-Key`、スコープ、失効、平文非保存、認証失敗の監査（秘密を記録しない）、レート制限、CORS
- Chat: モック応答の明示（`is_mock`・接頭辞）、SSE イベント順序、generate、未知モデル 404、不正モデル名 422、Ollama 停止時 503、低メモリ時 503、入力検証、推論ログ
- 会話: 作成〜送信〜改名〜エクスポート〜削除、再生成、再起動後の履歴保持、エラー時の保存
- 推論エンジン: キャンセル、タイムアウト、クライアント切断時のスロット解放、同時実行数 1 の直列化
- Ollama Provider: ストリーム解析と統計、エラー分類（404 / メモリ不足）、ストリーム内エラー、GPU 割合、未接続時の health
- ユニット: nvidia-smi CSV 解析（N/A 含む）、CUDA バージョン解析（新旧ヘッダー）、ログのマスキング、履歴のトークン予算、マイグレーション、設定の永続化
- Frontend: SSE パーサ（チャンク分割・マルチバイト・CRLF）、欠損値を数値にしない表示、`Unavailable` 表示、ダミーデータを描画しないグラフ、未実装ページの Coming Soon、Markdown のコードブロック/コピー/生 HTML 非描画

## 3. 実機検証（実 Ollama + GPU）

| 項目 | 方法 | 結果 | 状態 |
|---|---|---|---|
| Windows セットアップ | `scripts\setup.ps1` | venv 作成、依存インストール、マイグレーション、admin キー作成、フロントエンドビルドまで成功 | PASS |
| 起動 / 停止 | `start.ps1` / `stop.ps1` | `127.0.0.1:8000` で起動、health 応答、停止で全プロセス終了 | PASS |
| health-check | `health-check.ps1` | Backend / Ollama / 既定モデル / GPU OK、8000・11434 とも localhost のみ | PASS |
| Ollama 接続状態 | Dashboard、`/system/status` | Connected / v0.40.19 を表示 | PASS |
| Qwen 2.5 1.5B で会話 | ブラウザ Chat、API | 日本語・英語とも応答 | PASS |
| GPU 利用の確認 | Ollama `/api/ps` | `size` = `size_vram` = 1,108,565,032 bytes → **100% GPU**、応答ごとに "GPU" 表示 | PASS |
| Streaming | ブラウザ、Python (urllib) | トークン単位で表示 | PASS |
| Markdown / コードコピー | ブラウザ | コードブロック、言語ラベル、Copy ボタン表示 | PASS |
| 履歴の永続化 | stop.ps1 → start.ps1 後に再表示 | 4 メッセージが保持 | PASS |
| モデル一覧 / 切替 | Models ページ、`PUT /models/active` | `qwen3:4b` へ切替 → 応答 → `qwen2.5:1.5b` に戻す | PASS |
| GPU/VRAM/CPU/RAM 実測表示 | Dashboard / GPU Monitor | nvidia-smi・psutil の値を表示。Power limit はこの PC では N/A → `Unavailable` | PASS |
| API 経由の推論 | PowerShell `Invoke-RestMethod`、Python | 非ストリーミング・ストリーミングとも成功（`docs/API.md` の例を実行） | PASS |
| API 認証 | 実サーバーへキーなし/不正キー | 401 | PASS |
| Ollama 停止時のエラー | 誤った Ollama URL の別インスタンス (port 8001) | health `llm_connected=false`、chat/models は 503 `LLM_UNAVAILABLE`、Dashboard に "Disconnected"、Chat に "LLM_UNAVAILABLE: Cannot connect to Ollama …" を表示、サーバーは稼働継続 | PASS |
| 推論キャンセル (API) | 長文生成中に `POST /chat/requests/{id}/cancel` | 約 120 トークン後に停止、`cancelled` イベントまで 12–17 ms | PASS |
| 推論キャンセル (UI) | Stop ボタン | 途中までの回答が "Stopped" として保存 | PASS |
| キャンセル後に Ollama 側の生成も止まるか | キャンセル直後に Ollama へ直接 5 トークン要求 | 100 ms / 241 ms で応答（キャンセルなしのベースライン 63–65 ms。残り約 2,880 トークンを生成し続けていれば約 28 秒かかる） | PASS |
| メモリ不足時の安全な処理 | `PAP_MIN_FREE_RAM_MB=999999` で起動 | 503 `INSUFFICIENT_MEMORY`、推論を開始せずサーバー稼働継続 | PASS（事前チェックのみ） |
| Ollama 自体の OOM | — | 実際の VRAM/RAM 枯渇は発生させていない（エラー変換はモックテストのみ） | NOT VERIFIED |
| 外部 LLM API 不使用 | コード上の通信先は `PAP_OLLAMA_BASE_URL` のみ、クラウド Provider なし | — | PASS |
| モバイル表示 / Light mode | 幅 390px、テーマ切替 | レイアウト崩れなし | PASS |
| UI からのモデルダウンロード | Model Manager で `qwen2.5:0.5b` の Download | 進捗バー表示（379 MB）、3 分 48 秒で完了し一覧に追加。そのモデルで推論: 146.35 tok/s、100% GPU（初回はロード込みで TTFT 41.7 s） | PASS |
| UI からのモデル削除 | 同モデルを Delete | 一覧から消え、`ollama list` からも削除 | PASS |
| 削除時のメモリ解放 | 削除後に `/api/ps` を確認 | 削除してもモデルが VRAM に残り、削除後は unload も 404 になることを確認 → 削除前に unload するよう修正（自動テスト追加）。修正後の実モデルでの再確認は未実施 | NOT VERIFIED（修正後） |
| `start.ps1 -Dev`（Vite 開発サーバー） | — | 未実施 | NOT VERIFIED |
| クリーンな別 PC でのセットアップ | — | 未実施 | NOT VERIFIED |

## 4. 性能測定（qwen2.5:1.5b、GPU）

測定方法: 本アプリの `/api/v1/chat`（stream）経由で 8 回（日本語・英語プロンプト）。設定は context 2048, max_output_tokens 512, temperature 0.2。TTFT はバックエンドで計測、tok/s は Ollama の `eval_count / eval_duration`。

| 指標 | コールド（1 回目、モデルロード含む） | ウォーム 7 回 中央値 | ウォーム 最小 – 最大 |
|---|---|---|---|
| Time to First Token | 3,793.8 ms | 72.4 ms | — |
| Total Response Time | 6,748.6 ms | 2,942.8 ms | — |
| Tokens / second | 101.4 | 103.47 | 102.6 – 122.26 |
| 処理場所 | GPU | 全回 GPU (100%) | |

参考（モデル切替確認時、1 回）: `qwen3:4b` は TTFT 25.2 s（思考トークンを含む）、28.58 tok/s、出力 482 トークン、GPU 72.4%（一部 CPU）。

開発中の最初の実リクエストで TTFT 64 s / 0.28 tok/s という外れ値が 1 回発生しました。モデルのコールドロード中で、ディスク I/O の競合が原因と推定していますが特定はしていません。以降は再現していません。

## 5. メモリ使用量（qwen2.5:1.5b）

| 項目 | ロード前 | ロード後 | 差分 |
|---|---|---|---|
| VRAM used (nvidia-smi) | 363 MiB | 1,452 MiB | +1,089 MiB |
| System RAM used (psutil) | 12,076 MiB | 12,265 MiB | +189 MiB |
| Ollama が報告するモデルサイズ | — | 1,108,565,032 bytes（全量 VRAM、context 2048） | |

System RAM の差分には他プロセスの変動も含まれます。ピーク値の連続計測はしていません（Phase 5 のベンチマーク機能で対応予定）。

## 6. 検証中に見つかり修正した問題

| 問題 | 対応 |
|---|---|
| 閉じたポートへの接続が Windows では `ConnectTimeout` になり 504 扱いになる | `ConnectTimeout` も `LLM_UNAVAILABLE`(503) に変換 |
| データディレクトリ作成前にマイグレーションが走り DB を開けない | マイグレーション前にディレクトリ作成 |
| PowerShell 5.1 の `Invoke-RestMethod` で日本語が文字化け | JSON 応答に `charset=utf-8` を付与（テスト追加） |
| `start.ps1` の出力をパイプすると終了しない（子プロセスがハンドルを継承） | `Win32_Process.Create` で独立起動 |
| 会話サービスの `list` メソッドが組み込み型を隠し型注釈でエラー | `list_recent` に改名 |
| フロントエンド lint 警告（render 中の ref 更新、effect 内 setState など） | 修正し 0 件 |
| 読み込み済みモデルを削除すると VRAM に残り続ける（Ollama は削除済みモデルの unload を 404 で拒否） | 削除前に unload する |
| ダウンロード中も同じモデルの Download ボタンが押せる（サーバー側は重複を無視） | ダウンロード中は "Downloading…" 表示に変更 |
