# Development Status

最終更新: 2026-12-07 / 現在のフェーズ: **Phase 1 実装完了（受入条件は TEST_REPORT.md 参照）**

ステータス: `PASS` 実装済み・検証済み / `NOT VERIFIED` 実装済みだが実機未検証 / `PARTIAL` 一部のみ / `NOT IMPLEMENTED` 未実装

## 実装計画

| Step | 内容 | 状態 |
|---|---|---|
| 0 | 開発環境調査（OS, GPU, RAM, Python, Node, Git, Ollama） | 完了 |
| 1 | Backend 基盤: 設定、SQLite + Alembic、エラー形式、ログ（マスキング） | 完了 |
| 2 | LLM Provider Interface + OllamaProvider + MockProvider | 完了 |
| 3 | 認証（API キー/スコープ）、レート制限、リクエスト/監査ログ | 完了 |
| 4 | 推論エンジン（streaming、キャンセル、タイムアウト、同時実行 1、メモリチェック） | 完了 |
| 5 | Chat / Conversation / Model Manager / System Monitor API | 完了 |
| 6 | React フロントエンド（Dashboard, Chat, Models, GPU Monitor, API, Settings, Coming Soon） | 完了 |
| 7 | setup / start / stop / health-check スクリプト | 完了 |
| 8 | 自動テスト（pytest 48 件, Vitest 10 件）と実機検証 | 完了 |
| 9 | ドキュメント（README, ARCHITECTURE, SECURITY, API, TEST_REPORT） | 完了 |

## Phase 1 — Core AI Platform

| 機能 | 状態 | 備考 |
|---|---|---|
| Hardware Environment Check | PASS | `setup.ps1`, `health-check.ps1` |
| Ollama Connection | PASS | 接続状態を Dashboard / health に表示 |
| LLM Provider Interface | PASS | generate / chat / stream / list_models / get_model_info / health_check (+ モデル管理) |
| FastAPI Backend | PASS | |
| React Frontend | PASS | |
| SQLite Database + Migration | PASS | Alembic `0001_initial_schema` |
| Dashboard | PASS | Pending Approvals は Phase 3 のため "Not implemented" と表示 |
| AI Chat | PASS | 新規/保存/削除/改名/モデル選択/System Prompt/Markdown/コードコピー/再生成/停止/エクスポート |
| Streaming Response | PASS | SSE |
| Conversation History | PASS | 再起動後も保持（実機確認） |
| Model Manager | PASS | 一覧/ダウンロード（進捗）/削除/切替/ロード/アンロード/サイズ/GPU 割合 |
| Model Manager: ダウンロード UI の実機確認 | NOT VERIFIED | API はモックで自動テスト済み。UI から実モデルのダウンロードは未実施（qwen2.5:1.5b は CLI で取得） |
| Model Manager: モデル別の性能測定 | PARTIAL | 応答ごとの TTFT / tok/s を記録・表示。比較用ベンチマーク機能は Phase 5 |
| 推論パラメータ設定 | PASS | Settings ページ（admin スコープ） |
| GPU Monitor | PASS | 履歴グラフはメモリ内（サーバー再起動で消える） |
| Basic API Authentication | PASS | API キー + スコープ（read/chat/models/admin） |
| API Key 作成・失効 | PASS | UI / API / CLI |
| Rate Limiting | PASS | キーごと 120 req/min（既定）、認証失敗は IP ごと 20 回/分 |
| Setup and Start Scripts | PASS | setup / start / stop / health-check |
| Unit Tests | PASS | pytest 48 件, Vitest 10 件 |
| Light / Dark Mode, Responsive | PASS | 390px 幅で確認 |

## 仕様の API 一覧に対する状態

| Endpoint | 状態 |
|---|---|
| GET /api/v1/health | PASS |
| GET /api/v1/system/status | PASS |
| GET /api/v1/models | PASS |
| POST /api/v1/models/pull | PASS（モック）/ 実ダウンロードは NOT VERIFIED |
| POST /api/v1/models/unload | PASS |
| POST /api/v1/chat | PASS |
| POST /api/v1/generate | PASS |
| GET /api/v1/logs | PASS（audit / requests / inference。Agent 実行ログは Phase 3） |
| POST /api/v1/classify, /summarize, /translate | NOT IMPLEMENTED |
| POST/GET /api/v1/documents, POST /api/v1/knowledge/query | NOT IMPLEMENTED（Phase 2） |
| POST /api/v1/agents/run, /tasks*, /approvals* | NOT IMPLEMENTED（Phase 3） |
| POST /api/v1/benchmark | NOT IMPLEMENTED（Phase 5） |

追加実装: conversations CRUD / export / regenerate、chat requests の一覧とキャンセル、models の load / active / delete / pulls、settings、api-keys、auth/me。

## Phase 2 以降

| Phase | 機能 | 状態 |
|---|---|---|
| 2 | Document Upload / Text Extraction / Embedding / Vector DB / Semantic Search / RAG / Source References | NOT IMPLEMENTED |
| 3 | Tool Registry / Agent Orchestration / Structured Output Validation / PC Assistant / Task Management / Human Approval / Execution Logs | NOT IMPLEMENTED |
| 4 | Research Agent / Scheduler / Tailscale Access / Advanced API Management / Security Testing | NOT IMPLEMENTED（Mobile Responsive UI は Phase 1 で対応済み） |
| 5 | Benchmark Dataset / Model Comparison / Agent Evaluation / Model Routing / Resource Optimization | NOT IMPLEMENTED |
| 6 | Custom Modelfile / Fine-tuning / LoRA | NOT IMPLEMENTED |
