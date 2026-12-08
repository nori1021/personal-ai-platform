export interface GpuStatus {
  available: boolean
  error: string | null
  name: string | null
  driver_version: string | null
  cuda_version: string | null
  utilization_percent: number | null
  memory_total_mb: number | null
  memory_used_mb: number | null
  memory_free_mb: number | null
  temperature_c: number | null
  power_draw_w: number | null
  power_limit_w: number | null
}

export interface SystemSnapshot {
  timestamp: string
  cpu_percent: number | null
  cpu_count: number | null
  ram_total_mb: number | null
  ram_used_mb: number | null
  ram_available_mb: number | null
  ram_percent: number | null
  gpu: GpuStatus
}

export interface RunningModel {
  name: string
  size_bytes: number | null
  size_vram_bytes: number | null
  gpu_offload_percent: number | null
  processor: string | null
  expires_at: string | null
}

export interface RecentInference {
  id: string
  source: string
  model: string
  status: string
  error_code: string | null
  total_time_ms: number | null
  output_tokens: number | null
  tokens_per_second: number | null
  processor: string | null
  created_at: string
}

export interface SystemStatus {
  server: { status: string; version: string; uptime_seconds: number; provider: string; mock_mode: boolean }
  ollama: { connected: boolean; version: string | null; error: string | null; base_url: string | null }
  active_model: string
  active_model_loaded: boolean
  running_models: RunningModel[]
  system: SystemSnapshot
  stats_24h: {
    api_requests: number
    avg_api_latency_ms: number | null
    completed_inferences: number
    avg_inference_time_ms: number | null
    avg_tokens_per_second: number | null
  }
  active_requests: number
  queued_requests: number
  recent_inference: RecentInference[]
}

export interface HistoryPoint {
  timestamp: string
  cpu_percent: number | null
  ram_used_mb: number | null
  ram_percent: number | null
  gpu_utilization_percent: number | null
  vram_used_mb: number | null
  gpu_temperature_c: number | null
}

export interface SystemHistory {
  interval_seconds: number
  points: HistoryPoint[]
  inference: {
    timestamp: string
    model: string
    tokens_per_second: number | null
    total_time_ms: number | null
    time_to_first_token_ms: number | null
  }[]
}

export interface InferenceMetrics {
  model: string
  provider: string
  is_mock: boolean
  time_to_first_token_ms: number | null
  total_time_ms: number | null
  load_duration_ms?: number | null
  input_tokens: number | null
  output_tokens: number | null
  tokens_per_second: number | null
  gpu_offload_percent: number | null
  processor: string | null
  error?: { code: string; message: string }
}

export interface Message {
  id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  status: 'completed' | 'cancelled' | 'error' | 'streaming'
  model: string | null
  metrics: InferenceMetrics | null
  is_mock: boolean
  created_at: string
}

export interface ConversationSummary {
  id: string
  title: string
  model: string | null
  system_prompt: string | null
  created_at: string
  updated_at: string
  message_count: number
}

export interface ConversationDetail extends ConversationSummary {
  messages: Message[]
}

export interface ModelInfo {
  name: string
  size_bytes: number | null
  family: string | null
  parameter_size: string | null
  quantization: string | null
  modified_at: string | null
  loaded: boolean
  is_active: boolean
}

export interface PullState {
  model: string
  status: string
  total: number | null
  completed: number | null
  percent: number | null
  error: string | null
  done: boolean
}

export interface ModelsResponse {
  provider: string
  is_mock: boolean
  active_model: string
  active_model_installed: boolean
  installed: ModelInfo[]
  running: RunningModel[]
  catalog: { name: string; purpose: string; default: boolean; installed: boolean }[]
  pulls: PullState[]
}

export interface InferenceSettings {
  default_model: string
  temperature: number
  context_window: number
  max_output_tokens: number
  max_concurrent_requests: number
  request_timeout_seconds: number
  default_system_prompt: string
}

export interface WhoAmI {
  key_id: string
  name: string
  scopes: string[]
}

export interface ApiKeyInfo {
  id: string
  name: string
  prefix: string
  scopes: string[]
  created_at: string
  last_used_at: string | null
  revoked_at: string | null
}
