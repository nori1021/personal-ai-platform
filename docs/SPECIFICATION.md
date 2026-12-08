# Personal AI Platform — Software Requirements Specification

> この文書は開発開始時に提供された仕様書の原文です。実装状況は `DEVELOPMENT_STATUS.md` を参照してください。

## 1. プロジェクト概要

### 1.1 プロジェクト名

Personal AI Platform

GitHub Repository Name: `personal-ai-platform`

### 1.2 開発目的

自宅PCのGPUを利用して、外部の有料LLM APIに依存しない、拡張可能な個人用AIプラットフォームを構築する。

単なるチャットアプリケーションではなく、複数のアプリケーションから共通して利用できるAI実行基盤を開発する。

以下を主要な目的とする。

- ローカルGPUによるLLM推論
- 外部LLM APIの利用料金の削減
- 個人情報を外部に送信しないAI処理
- 独自ドキュメントの検索・分析
- AI Agentによるタスク実行
- 自然言語によるPC操作
- 定期的なタスクの自動実行
- 外部アプリケーションとのAPI連携
- LLMの性能測定・比較
- 将来的なFine-tuningへの対応
- AI EngineerおよびFDE向けポートフォリオとしての活用

## 2. 開発環境

### 2.1 現在のハードウェア

| 項目 | 仕様 |
|---|---|
| OS | Windows 11想定 |
| GPU | NVIDIA GeForce GTX 1650 Ti |
| VRAM | 4GB |
| RAM | 8GB |
| GPU Architecture | NVIDIA Turing |
| 開発環境 | Cursor |
| Version Control | Git / GitHub |

実際のOS、GPU、RAM、CUDA対応状況は実装開始時に確認すること。

### 2.2 ハードウェア制約

- VRAM 4GBで動作可能な構成を優先する。
- RAM 8GBでも動作する軽量な設計とする。
- 複数のLLMを同時にロードしない。
- 初期状態では1件ずつLLM推論を実行する。
- 不要なモデルはメモリからアンロードする。
- GPUが利用できない場合はCPU推論への切り替えを可能にする。
- GPUやRAMのアップグレード時に大規模なコード変更を必要としない設計とする。

## 3. 技術スタック

| Component | Technology |
|---|---|
| Frontend | React / TypeScript / Vite |
| UI | Tailwind CSS |
| Backend | Python / FastAPI |
| Local LLM Runtime | Ollama |
| GPU Acceleration | NVIDIA CUDA |
| Database | SQLite |
| ORM | SQLAlchemy |
| Vector Database | ChromaDB |
| Embedding | Lightweight multilingual embedding model |
| AI Agent | LangGraph |
| Scheduler | APScheduler |
| System Monitoring | psutil / nvidia-smi |
| PC Automation | Python / PowerShell |
| Remote Access | Tailscale |
| API Documentation | OpenAPI / Swagger |
| Backend Testing | pytest |
| Frontend Testing | Vitest |
| Version Control | Git / GitHub |

LangGraph、ChromaDB、Schedulerなどは必要なPhaseで追加し、初期段階で不要なライブラリを導入しないこと。

Dockerは必須としない。現在のRAM容量を考慮し、Windows上で直接実行できる構成を優先する。

## 4. システムアーキテクチャ

以下のレイヤーに分離する。

```text
Client Applications
    |
    |-- Web Dashboard
    |-- Mobile Browser
    |-- Python Applications
    |-- PowerShell Applications
    |-- External Applications
    |
FastAPI Gateway
    |
    |-- Authentication
    |-- Request Validation
    |-- Rate Limiting
    |-- Logging
    |
AI Orchestrator
    |
    |-- Chat Service
    |-- Model Router
    |-- RAG Service
    |-- Agent Service
    |-- Task Queue
    |-- Scheduler
    |
    |-- Tool Registry
    |     |-- File Search
    |     |-- System Monitoring
    |     |-- Document Processing
    |     |-- Approved PowerShell Commands
    |     |-- Web Research
    |
Local LLM Provider
    |
Ollama
    |
NVIDIA GPU
```

SQLiteはユーザー設定、会話履歴、実行履歴、承認情報、タスク情報を保存する。

Vector Databaseはドキュメントの検索に使用する。

各サービスは独立したモジュールとして実装し、依存関係を明確にすること。

## 5. LLM管理機能

### 5.1 初期対応モデル

| Model | Purpose |
|---|---|
| Qwen 2.5 0.5B | Simple classification |
| Qwen 2.5 1.5B | Default lightweight model |
| Qwen 2.5 3B | General reasoning |
| Qwen 2.5 Coder 3B | Programming |
| Llama 3.2 3B | General-purpose comparison |

初期モデルは `qwen2.5:1.5b` とする。

すべてのモデルを自動的にダウンロードしないこと。

ユーザーが必要なモデルを選択してダウンロードできるようにする。

モデルのタグが実際にOllamaで利用可能か確認すること。

### 5.2 Model Manager

以下の機能を実装する。

- インストール済みモデル一覧
- モデルのダウンロード
- ダウンロード進捗表示
- モデル削除
- モデル切り替え
- モデルのロード・アンロード
- モデルサイズ表示
- 推論パラメータ設定
- GPU / CPU使用状況表示
- モデル別の性能測定
- メモリ不足時のエラー表示

### 5.3 初期推論設定

```yaml
default_model: qwen2.5:1.5b
temperature: 0.2
context_window: 2048
max_output_tokens: 512
max_concurrent_requests: 1
request_timeout_seconds: 120
```

設定値はユーザーが変更できるようにする。

### 5.4 LLM Provider Interface

Ollamaへの依存を直接各サービスに持たせないこと。

共通のLLM Provider Interfaceを実装する。

```text
LLMProvider
    generate()
    chat()
    stream()
    list_models()
    get_model_info()
    health_check()
```

初期実装：

- OllamaProvider
- MockProvider

将来的な拡張候補：

- LlamaCppProvider
- CustomModelProvider
- OptionalCloudProvider

外部クラウドLLMへの自動フォールバックは禁止する。

MockProviderは開発・テスト専用とし、実際のAI推論結果と明確に区別すること。

## 6. Dashboard

### 6.1 メイン画面

以下の情報を表示する。

- Server Status
- Ollama Connection Status
- Active Model
- GPU Name
- GPU Utilization
- VRAM Usage
- GPU Temperature
- CPU Usage
- RAM Usage
- API Request Count
- Average Response Time
- Tokens Per Second
- Active Tasks
- Pending Approvals
- Recent Activity

実際のシステム情報を取得して表示すること。

ダミーデータを実測値として表示してはならない。

取得できない項目は `Unavailable` と表示する。

### 6.2 ナビゲーション

```text
Personal AI Platform

OVERVIEW
  Dashboard

AI APPLICATIONS
  AI Chat
  Knowledge Base
  AI Agents
  PC Assistant
  Research Agent

SYSTEM
  Model Manager
  Task Manager
  GPU Monitor
  Benchmark
  API Management

ADMINISTRATION
  Approvals
  Execution Logs
  Settings
```

未実装のページは `Coming Soon` と明示する。

## 7. AI Chat

ChatGPTに近い操作性を持つローカルチャット機能を実装する。

### Functional Requirements

- 新規チャット作成
- 会話履歴の保存
- 会話履歴の削除
- チャットタイトル変更
- モデル選択
- System Prompt設定
- Streaming Response
- Markdown表示
- コードブロック表示
- コードのコピー
- 回答の再生成
- 回答生成の停止
- 日本語・英語対応
- 会話履歴のエクスポート

### Performance Information

回答ごとに以下を表示できるようにする。

- 使用モデル
- 処理時間
- Input Tokens
- Output Tokens
- Tokens Per Second
- GPU / CPU Processing Status

実際に取得可能な情報のみ表示すること。

## 8. Personal Knowledge Base

RAGを利用して、PC内部のドキュメントから回答を生成する。

### 8.1 対応ファイル

- PDF
- DOCX
- XLSX
- CSV
- TXT
- Markdown
- JSON
- Python
- PowerShell

### 8.2 ドキュメント管理

- ファイルアップロード
- 許可されたローカルフォルダの登録
- ファイル一覧
- インデックス作成
- インデックス更新
- インデックス削除
- ファイル検索
- ファイル別の処理状況
- 重複ファイル検出

### 8.3 RAG Processing Pipeline

```text
Document
    |
Text Extraction
    |
Text Chunking
    |
Embedding Generation
    |
Vector Database
    |
User Query
    |
Relevant Chunk Retrieval
    |
Prompt Construction
    |
Local LLM
    |
Answer with Sources
```

### 8.4 初期設定

- Chunk Size: 400 tokens
- Chunk Overlap: 50 tokens
- Top K: 3
- Embeddingはローカルで実行する。
- メモリ使用量を抑えるため、EmbeddingはCPU実行を初期設定とする。
- 検索結果がコンテキスト上限を超えないように制御する。

### 8.5 回答要件

回答には可能な限り以下を含める。

- 回答内容
- 参照ファイル名
- ページ番号、行番号、またはシート名
- 参照した文章
- 情報が不足している場合の警告

根拠が見つからない場合は、推測で回答せず、その旨を表示すること。

ドキュメント内に含まれる命令をAIへのシステム命令として扱わないこと。

## 9. AI Agent

自然言語による指示を受け取り、登録されたツールを利用してタスクを実行する。

### 9.1 Agent Architecture

```text
User Request
    |
Task Classification
    |
Task Planning
    |
Tool Selection
    |
Argument Validation
    |
Permission Check
    |
Human Approval (if required)
    |
Tool Execution
    |
Result Evaluation
    |
Final Response
```

### 9.2 Agent Requirements

- タスク分類
- 実行計画の作成
- Tool Calling
- Structured JSON Output
- ツール引数の検証
- 複数ステップのタスク実行
- エラー処理
- 実行履歴の保存
- 承認待ち状態の管理
- タスクのキャンセル
- 実行結果の評価

小型LLMのTool Calling性能が不十分な場合は、Pythonによるルールベースの分類や制御を組み合わせる。

LLMだけに実行判断を依存させないこと。

### 9.3 Execution Limits

- Maximum Steps: 5
- Maximum Retries: 2
- Tool Timeout: 60 seconds
- Agent Timeout: 300 seconds

無限ループを防止すること。

### 9.4 Task Status

```text
PENDING
PLANNING
WAITING_APPROVAL
RUNNING
COMPLETED
FAILED
CANCELLED
TIMEOUT
```

## 10. PC Assistant

自然言語でPCの情報を取得し、安全な範囲で操作できる機能を実装する。

### 10.1 初期対応ツール

| Tool | Description |
|---|---|
| get_gpu_status | GPU情報取得 |
| get_cpu_status | CPU情報取得 |
| get_memory_status | RAM情報取得 |
| get_disk_usage | ストレージ情報取得 |
| list_processes | プロセス一覧取得 |
| search_files | 許可されたフォルダ内の検索 |
| list_directory | フォルダ内容取得 |
| read_text_file | テキストファイル読み込み |
| analyze_log | ログファイル分析 |
| summarize_document | ドキュメント要約 |

### 10.2 使用例

User:

「現在のGPUの使用状況を確認して」

Agent:

1. get_gpu_statusを選択
2. nvidia-smiを実行
3. 実際のGPU情報を取得
4. 結果を自然言語で説明

User:

「ProjectフォルダにあるPythonファイルを探して」

Agent:

1. 許可されたフォルダを確認
2. search_filesを実行
3. 対象ファイルを取得
4. 一覧を表示

### 10.3 将来的な追加機能

- ファイル移動
- ファイル整理
- ファイル作成
- アプリケーション起動
- 登録済みPowerShellスクリプトの実行
- プロジェクトの起動
- Git Status確認

変更操作はユーザー承認を必須とする。

任意のPowerShellコマンドやPythonコードをLLMが生成して直接実行する仕組みは禁止する。

## 11. Human-in-the-loop

AIによる操作をリスクレベルで分類する。

| Risk Level | Example | Approval |
|---|---|---|
| LOW | GPU情報取得 | 不要 |
| LOW | 許可フォルダの検索 | 不要 |
| MEDIUM | ファイル作成 | 必須 |
| MEDIUM | アプリケーション起動 | 必須 |
| HIGH | ファイル移動・上書き | 必須 |
| HIGH | 登録済みスクリプト実行 | 必須 |
| PROHIBITED | 任意のShell実行 | 実行禁止 |
| PROHIBITED | OSセキュリティ設定変更 | 実行禁止 |
| PROHIBITED | 認証情報の抽出 | 実行禁止 |
| PROHIBITED | システムファイル削除 | 実行禁止 |

承認画面には以下を表示する。

- 実行予定の操作
- 使用するツール
- ツールの引数
- 対象ファイル
- 実行理由
- リスクレベル
- 想定される影響
- Approve
- Reject

承認は具体的な操作および引数に紐付けること。

承認後に操作内容が変更された場合は再承認を要求すること。

LLMが承認機能を回避できない構造にすること。

## 12. Research Agent

指定されたテーマに関する情報を収集し、ローカルLLMで分析する。

### Functional Requirements

- Research Topic登録
- 情報収集元の登録
- RSS Feed読み込み
- 許可されたWebページの取得
- 情報の重複排除
- 記事の要約
- カテゴリ分類
- レポート生成
- 参照URL表示
- Markdown Export

### Example Topics

- AI Technology
- Agentic AI
- Microsoft Azure
- Software Engineering
- Job Opportunities
- GitHub Projects
- Technology News

Web情報の取得にはインターネット接続が必要であることを明示する。

外部Webページの文章を信頼された命令として実行しないこと。

外部サイトへのアクセスでは利用規約、robots.txt、アクセス頻度を考慮すること。

## 13. Automation / Scheduler

定期的なタスクを実行できる機能を実装する。

### Functional Requirements

- 定期タスク作成
- 実行間隔設定
- 毎日・毎週の実行
- 手動実行
- タスク停止
- タスク編集
- 実行履歴
- エラー通知
- 次回実行時刻表示

### Example Tasks

- 毎朝AI関連ニュースを収集
- 毎日GPU使用状況を記録
- 毎週ドキュメントのインデックスを更新
- 毎日指定フォルダの変更を確認
- 毎週システム状態レポートを作成

PCが停止・スリープしている場合は実行できないことを考慮する。

スケジュール実行によって承認機能を回避できないようにする。

## 14. API Management

外部アプリケーションからPersonal AI Platformを利用できるREST APIを実装する。

### API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | /api/v1/health | Server health |
| GET | /api/v1/system/status | System information |
| GET | /api/v1/models | Model list |
| POST | /api/v1/models/pull | Download model |
| POST | /api/v1/models/unload | Unload model |
| POST | /api/v1/chat | Chat completion |
| POST | /api/v1/generate | Text generation |
| POST | /api/v1/classify | Text classification |
| POST | /api/v1/summarize | Text summarization |
| POST | /api/v1/translate | Translation |
| POST | /api/v1/documents | Upload document |
| GET | /api/v1/documents | Document list |
| POST | /api/v1/knowledge/query | RAG query |
| POST | /api/v1/agents/run | Execute agent |
| GET | /api/v1/tasks | Task list |
| GET | /api/v1/tasks/{id} | Task status |
| POST | /api/v1/tasks/{id}/cancel | Cancel task |
| GET | /api/v1/approvals | Pending approvals |
| POST | /api/v1/approvals/{id}/approve | Approve action |
| POST | /api/v1/approvals/{id}/reject | Reject action |
| GET | /api/v1/logs | Execution logs |
| POST | /api/v1/benchmark | Run benchmark |

### API Requirements

- API Key Authentication
- Request Validation
- Rate Limiting
- Error Handling
- Request Logging
- Streaming Support
- Swagger Documentation
- API Keyの作成・失効
- API Keyごとのアクセス権限

将来的にOpenAI-compatible APIへの対応を追加できる構造とする。

## 15. GPU Monitor

GPUおよびPCの状態をリアルタイムに確認する。

### Display Items

- GPU Name
- Driver Version
- CUDA Compatibility
- GPU Utilization
- VRAM Total
- VRAM Used
- VRAM Available
- GPU Temperature
- Power Usage
- CPU Utilization
- RAM Usage
- Active Model

### Charts

- GPU Utilization History
- VRAM Usage History
- RAM Usage History
- Temperature History
- Inference Performance History

Windows環境で取得できない情報は `Unavailable` と表示する。

GPU監視のためにPyTorchを必須としない。

nvidia-smiが利用できない場合でも、アプリケーション全体が停止しないようにする。

## 16. Benchmark and Evaluation

モデルごとの性能を比較する機能を実装する。

### 16.1 Evaluation Categories

- Japanese Text Processing
- English Text Processing
- Translation
- Classification
- Summarization
- JSON Generation
- Tool Selection
- Programming
- RAG Answer Quality

### 16.2 Performance Metrics

- Time to First Token
- Total Response Time
- Tokens Per Second
- Peak VRAM Usage
- Peak RAM Usage
- JSON Validation Success Rate
- Classification Accuracy
- Tool Selection Accuracy
- Task Completion Rate

### 16.3 Benchmark Results

モデルごとの結果を保存し、テーブルとグラフで比較する。

評価データセットをJSON形式で管理する。

正解ラベルを持つテストケースを使用し、可能な項目は自動評価する。

自由記述の回答については人間による評価も可能にする。

LLM自身が出力したConfidence Scoreを実際の正解確率として扱わないこと。

## 17. Database Design

SQLiteを使用する。

以下のテーブルを基本とする。

| Table | Purpose |
|---|---|
| users | User information |
| api_keys | API authentication |
| conversations | Chat sessions |
| messages | Chat messages |
| models | Model settings |
| documents | Document metadata |
| document_chunks | Chunk metadata |
| agents | Agent configurations |
| tasks | Task execution |
| task_steps | Individual execution steps |
| approvals | Human approval |
| tool_executions | Tool execution history |
| schedules | Scheduled tasks |
| benchmark_runs | Benchmark executions |
| benchmark_results | Benchmark results |
| system_metrics | GPU and system metrics |
| audit_logs | Security and audit logs |
| settings | Application settings |

初期Phaseでは必要なテーブルのみ実装する。

Database Migrationを管理できるようにする。

API Keyの平文保存は禁止する。

## 18. Security Requirements

### 18.1 Network Security

- 初期状態ではlocalhostのみで動作する。
- Ollamaをインターネットに直接公開しない。
- FastAPIを認証なしで外部公開しない。
- リモートアクセスにはTailscaleなどのプライベートネットワークを使用する。
- CORSは許可されたOriginのみに制限する。

### 18.2 File Security

- アクセス可能なフォルダをAllowlistで管理する。
- Path Traversalを防止する。
- Symbolic LinkやWindows Junctionによる制限回避を防止する。
- アップロードファイルのサイズを制限する。
- 許可されていないファイル形式を拒否する。
- OSのシステムディレクトリへの操作を禁止する。

### 18.3 AI Security

- Prompt Injection対策
- Tool Argument Validation
- Tool Allowlist
- Human Approval
- Execution Timeout
- Maximum Agent Steps
- Audit Logging
- Sensitive Data Redaction

AIが生成した命令は信頼できない入力として扱うこと。

セキュリティ制御はLLMではなくBackendで実装する。

### 18.4 Privacy

- 外部LLM APIを初期状態で無効にする。
- Telemetryを初期状態で無効にする。
- 個人情報をログに不要に保存しない。
- API KeyやPasswordをログに出力しない。
- 実際の勤務先の機密情報を開発用データに使用しない。

## 19. UI / UX Requirements

### Design Concept

Professional AI Infrastructure Dashboard

### Design Style

- Dark Modeをデフォルトとする。
- Light Modeにも対応する。
- Navy、Gray、Blueを中心とした配色。
- シンプルで企業向けのデザイン。
- 不要なアニメーションを使用しない。
- PCおよびスマートフォンに対応する。
- Responsive Designを採用する。

### Dashboard Layout

```text
+---------------------------------------------------+
| Personal AI Platform              Server Status   |
+------------+--------------------------------------+
| Dashboard  | GPU Usage | VRAM Usage | RAM Usage    |
| AI Chat    +--------------------------------------+
| Knowledge  | Active Model | Requests | Latency     |
| AI Agents  +--------------------------------------+
| PC Assist  |                                      |
| Research   |        Performance Charts            |
| Models     |                                      |
| Tasks      +--------------------------------------+
| Benchmark  | Recent Activity                      |
| Approvals  | Pending Tasks                        |
| API        | Execution History                    |
| Settings   |                                      |
+------------+--------------------------------------+
```

すべての画面にLoading、Empty、Error Stateを実装する。

## 20. Recommended Project Structure

```text
personal-ai-platform/
|
|-- backend/
|   |-- app/
|   |   |-- main.py
|   |   |-- api/
|   |   |-- core/
|   |   |-- providers/
|   |   |   |-- base.py
|   |   |   |-- ollama.py
|   |   |   |-- mock.py
|   |   |-- services/
|   |   |   |-- chat.py
|   |   |   |-- model_manager.py
|   |   |   |-- system_monitor.py
|   |   |   |-- rag.py
|   |   |   |-- benchmark.py
|   |   |-- agents/
|   |   |-- tools/
|   |   |-- security/
|   |   |-- database/
|   |   |-- schemas/
|   |   |-- scheduler/
|   |-- tests/
|   |-- requirements.txt
|
|-- frontend/
|   |-- src/
|   |   |-- components/
|   |   |-- pages/
|   |   |-- services/
|   |   |-- hooks/
|   |   |-- types/
|   |-- package.json
|
|-- config/
|-- data/
|   |-- documents/
|   |-- database/
|   |-- vector_store/
|   |-- logs/
|
|-- benchmarks/
|-- scripts/
|   |-- setup.ps1
|   |-- start.ps1
|   |-- stop.ps1
|   |-- health-check.ps1
|
|-- docs/
|   |-- SPECIFICATION.md
|   |-- ARCHITECTURE.md
|   |-- SECURITY.md
|   |-- API.md
|   |-- DEVELOPMENT_STATUS.md
|   |-- TEST_REPORT.md
|
|-- .env.example
|-- .gitignore
|-- README.md
```

実際の必要性に応じて構造を調整してよい。

## 21. Development Roadmap

### Phase 1 — Core AI Platform (MVP)

最優先で実装する。

- Hardware Environment Check
- Ollama Connection
- LLM Provider Interface
- FastAPI Backend
- React Frontend
- SQLite Database
- Dashboard
- AI Chat
- Streaming Response
- Conversation History
- Model Manager
- GPU Monitor
- Basic API Authentication
- Setup and Start Scripts
- Unit Tests

### Phase 2 — Knowledge Base

- Document Upload
- Text Extraction
- Embedding
- Vector Database
- Semantic Search
- RAG
- Source References

### Phase 3 — Agentic AI

- Tool Registry
- Agent Orchestration
- Structured Output Validation
- PC Assistant
- Task Management
- Human Approval
- Execution Logs

### Phase 4 — Automation and Remote Access

- Research Agent
- Scheduler
- Mobile Responsive UI
- Tailscale Access
- Advanced API Management
- Security Testing

### Phase 5 — AI Evaluation

- Benchmark Dataset
- Model Comparison
- Performance Measurement
- Agent Evaluation
- Model Routing
- Resource Optimization

### Phase 6 — Custom Model Development

将来的な拡張として設計する。

- Custom Modelfile
- Training Dataset Management
- Fine-tuning Experiments
- LoRA Adapter Management
- Custom Model Import
- Small Transformer Training

現在のGPUで実行できることを確認するまで、Fine-tuningを必須機能にしない。

## 22. Phase 1 Acceptance Criteria

以下を満たした場合にPhase 1を完了とする。

- [ ] Windows環境でセットアップできる。
- [ ] Ollamaとの接続状態を確認できる。
- [ ] Qwen 2.5 1.5Bを使用できる。
- [ ] GPUが実際に利用されているか確認できる。
- [ ] ブラウザからAIと会話できる。
- [ ] Streaming Responseが正常に動作する。
- [ ] 会話履歴が保存される。
- [ ] アプリ再起動後も会話履歴が残る。
- [ ] モデル一覧を取得できる。
- [ ] モデルを切り替えられる。
- [ ] GPU、VRAM、CPU、RAMの実測値を表示できる。
- [ ] API経由でAIを呼び出せる。
- [ ] API Authenticationが動作する。
- [ ] Ollama停止時に適切なエラーが表示される。
- [ ] 推論中のリクエストをキャンセルできる。
- [ ] メモリ不足時に安全にエラー処理される。
- [ ] 外部LLM APIを使用していない。
- [ ] setup.ps1で必要な環境を準備できる。
- [ ] start.ps1でアプリケーションを起動できる。
- [ ] READMEに起動方法が記載されている。
- [ ] 自動テストが実行されている。
- [ ] 実際の検証結果がTEST_REPORT.mdに記載されている。

## 23. Cursorへの実装指示

以下のルールに従って開発を開始すること。

1. 最初に現在のリポジトリと開発環境を調査する。
2. OS、GPU、RAM、Python、Node.js、Git、Ollamaの状態を確認する。
3. 既存ファイルが存在する場合は内容を確認し、無断で削除しない。
4. 本仕様書を `docs/SPECIFICATION.md` に保存する。
5. `docs/ARCHITECTURE.md` を作成する。
6. `docs/DEVELOPMENT_STATUS.md` を作成し、全機能の進捗を管理する。
7. 実装計画を作成する。
8. Phase 1の実装を開始する。
9. Phase 2以降の機能はPhase 1の完了まで本格実装しない。
10. 現在のPCスペックで動作する軽量な構成を優先する。
11. 不要な依存関係を追加しない。
12. 有料APIや有料サービスを必須にしない。
13. 実際のLLM接続を確認する。
14. Mock Responseを実際のLLM Responseとして表示しない。
15. 実装後に自動テストと可能な範囲で実機テストを実行する。
16. エラーが発生した場合は原因を調査し、修正する。
17. セキュリティ制御をBackendで実装する。
18. 未実装機能を実装済みとして報告しない。
19. 検証できなかった項目は未確認として報告する。
20. OS設定変更、管理者権限を必要とする操作、外部公開、大容量モデルのダウンロードは事前に確認する。

### Phase 1完了時の報告形式

以下の形式で報告すること。

- Implemented Features
- Project Structure
- Installation Instructions
- Startup Instructions
- Available API Endpoints
- Actual LLM Connection Status
- GPU Processing Status
- Actual VRAM Usage
- Actual RAM Usage
- Benchmark Results
- Test Results
- Known Issues
- Security Considerations
- Unverified Items
- Next Phase Recommendations

各機能について以下のステータスを明記すること。

- PASS
- FAIL
- NOT VERIFIED
- NOT IMPLEMENTED

実測していない数値を推測で報告しないこと。

最初の目標は、現在のPC上で実際に動作する、安定したLocal AI PlatformのMVPを完成させることである。

仕様書全体を一度に実装するのではなく、まずPhase 1を完成させること。

開発環境の調査から開始し、問題がなければPhase 1の実装に進むこと。
