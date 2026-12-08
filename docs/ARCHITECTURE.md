# Architecture

Personal AI Platform は、ローカル GPU 上の Ollama を推論ランタイムとして使う個人用 AI 実行基盤です。
Phase 1 では「Gateway + Chat / Model / Monitor サービス + Provider 抽象 + SQLite」の最小構成を実装しています。

## 1. 全体構成（Phase 1 時点）

```text
Browser (React SPA)          Python / PowerShell / external clients
        |                                   |
        +------------- HTTP (127.0.0.1:8000) +
                              |
FastAPI Gateway  (backend/app/main.py, app/api/)
  - API key authentication + scopes        app/api/deps.py, app/security/api_keys.py
  - Request validation (Pydantic)          app/schemas/
  - Rate limiting (per key / per IP)       app/security/rate_limit.py
  - Request + audit logging                app/api/middleware.py, app/services/audit.py
  - Body size limit, CORS allowlist        app/main.py
  - Serves the built SPA (app.frontend)    frontend/dist
                              |
Services  (app/services/)
  - ConversationService   chat.py            conversation CRUD, history trimming, export
  - InferenceEngine       inference.py       streaming, cancellation, timeout, metrics, run log
  - InferenceManager      inference.py       concurrency limit (default 1), active requests
  - ModelManager          model_manager.py   list / pull (background) / delete / load / unload
  - SystemMonitor         system_monitor.py  psutil + nvidia-smi, in-memory history sampler
  - SettingsService       settings_service.py user-editable inference settings (DB-backed)
                              |
LLM Provider interface  (app/providers/base.py)
  - OllamaProvider  (ollama.py)  -> http://127.0.0.1:11434
  - MockProvider    (mock.py)    development/tests only, every reply is labelled MOCK
                              |
Ollama  ->  NVIDIA GPU (CUDA) / CPU fallback handled by Ollama

SQLite (data/database/pap.db, migrations via Alembic)
  api_keys, conversations, messages, inference_runs, request_logs, audit_logs, settings
```

将来の RAG / Agent / Scheduler / Benchmark は、上記サービス層と同列のモジュール
（`app/services/rag.py`, `app/agents/`, `app/tools/`, `app/scheduler/` など）として追加し、
LLM には必ず `LLMProvider` 経由でアクセスします。

## 2. 設計上の判断

| 判断 | 理由 |
|---|---|
| Provider 抽象 (`LLMProvider`) | サービスは Ollama に直接依存しない。llama.cpp 等への差し替えはクラス追加のみ。クラウド LLM へのフォールバックは実装しない。 |
| 推論はすべて streaming 経路 (`InferenceEngine.stream`) を通す | キャンセル・タイムアウト・TTFT 計測・実行ログを 1 か所で扱うため。非 streaming API は同じストリームを集約して返す。 |
| 同時推論数 1（設定可能） | VRAM 4GB で複数推論/複数モデルを同時に載せないため。待機は `request_timeout_seconds` まで、超過時は `SERVER_BUSY`。 |
| 推論前の空き RAM チェック | 空き RAM が `PAP_MIN_FREE_RAM_MB` 未満なら推論を開始せず `INSUFFICIENT_MEMORY` を返す。Ollama のメモリ系エラーも同じコードに変換。 |
| GPU 使用状況は Ollama `/api/ps` の `size_vram / size` から算出 | PyTorch 不要。「GPU / CPU / GPU+CPU (x% on GPU)」として表示。 |
| nvidia-smi はサブプロセス（タイムアウト 5 秒） | 取得できない場合は `None` → UI で `Unavailable`。アプリは停止しない。 |
| メトリクス履歴はメモリ内リングバッファ（5 秒間隔、720 点） | Phase 1 では `system_metrics` テーブルを作らず軽量化。永続化は Phase 5 で検討。 |
| SSE（`text/event-stream`）を POST で返す | ブラウザは `fetch` + ReadableStream で受信し、`AbortController` とキャンセル API で停止。 |
| モデルのダウンロードはバックグラウンドタスク | ページ遷移しても進捗が残る。自動ダウンロードはしない（ユーザー操作のみ）。 |
| API キーは SHA-256 ハッシュのみ保存 | 256bit ランダムキーのためストレッチング不要。平文は作成時に一度だけ表示。 |
| フロントエンドは FastAPI から配信 | 本番相当の起動は 1 プロセス（ポート 8000）。開発時のみ Vite (5173) + proxy。 |
| Docker 不使用 | RAM 制約のため Windows 上で直接実行。 |

## 3. ストリーミングとキャンセルの流れ

```text
UI  POST /api/v1/conversations/{id}/messages  (SSE)
      <- event: user_message   保存済みユーザーメッセージ
      <- event: start          request_id, model, is_mock
      <- event: token  ...     生成テキスト断片
      <- event: completed | cancelled | error   本文 + metrics

停止: POST /api/v1/chat/requests/{request_id}/cancel
  -> InferenceManager が cancel_event をセット
  -> InferenceEngine が Ollama へのストリームを閉じる（Ollama 側の生成も接続切断で終了）
  -> 途中までの本文を status=cancelled で保存
クライアント切断時も generator の finally で同様に保存・スロット解放
```

## 4. データモデル（Phase 1）

| Table | 用途 |
|---|---|
| `api_keys` | 名前、prefix、SHA-256 ハッシュ、scopes、最終使用、失効日時 |
| `conversations` | タイトル、モデル、system prompt |
| `messages` | role、本文、status (completed/cancelled/error)、metrics JSON、is_mock |
| `inference_runs` | すべての推論の実行記録（source、status、TTFT、総時間、tokens、tok/s、GPU 割合） |
| `request_logs` | API リクエストのメソッド・パス・ステータス・所要時間（ヘッダー/本文は保存しない） |
| `audit_logs` | 認証失敗、キー作成/失効、設定変更、モデル操作 |
| `settings` | 推論設定（default_model, temperature, context_window, ...） |

仕様の `users`, `models`, `documents`, `tasks`, `approvals` などは該当 Phase で追加します。

## 5. 依存関係

Backend: fastapi, uvicorn, httpx, sqlalchemy, alembic, pydantic-settings, psutil（テスト: pytest）

Frontend: react, react-dom, react-router, react-markdown, remark-gfm, tailwindcss（テスト: vitest, @testing-library/react, jsdom）

グラフは依存を増やさないため自前の SVG コンポーネント（`frontend/src/components/LineChart.tsx`）です。
