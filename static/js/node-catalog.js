export const NODE_CATEGORIES = [
  { id: "input", name: "A. Input Nodes", color: "#06B6D4", icon: "📥" },
  { id: "model", name: "B. Model Nodes", color: "#8B5CF6", icon: "🧠" },
  { id: "prompt", name: "C. Prompt Nodes", color: "#EC4899", icon: "✍️" },
  { id: "processing", name: "D. Processing Nodes", color: "#3B82F6", icon: "⚙️" },
  { id: "rag", name: "E. RAG Nodes", color: "#14B8A6", icon: "📚" },
  { id: "logic", name: "F. Logic Nodes", color: "#F59E0B", icon: "🔀" },
  { id: "agent", name: "G. Agent Nodes", color: "#A855F7", icon: "🤖" },
  { id: "integration", name: "H. Integration Nodes", color: "#6366F1", icon: "🔌" },
  { id: "output", name: "I. Output Nodes", color: "#22C55E", icon: "📤" },
];

export const NODE_CATALOG = [
  // A. INPUT NODES
  { type: "text_input", label: "Text Input", category: "input", icon: "📝", config: { text: "Enter prompt or query..." } },
  { type: "file_input", label: "File Input", category: "input", icon: "📄", config: { filename: "document.pdf" } },
  { type: "image_input", label: "Image Input", category: "input", icon: "🖼️", config: { filename: "image.png" } },
  { type: "audio_input", label: "Audio Input", category: "input", icon: "🎙️", config: { filename: "audio.mp3" } },
  { type: "video_input", label: "Video Input", category: "input", icon: "🎬", config: { filename: "clip.mp4" } },
  { type: "json_input", label: "JSON Input", category: "input", icon: "{ }", config: { payload: "{}" } },
  { type: "webhook_trigger", label: "Webhook Trigger", category: "input", icon: "🪝", config: { text: "Webhook payload" } },
  { type: "api_trigger", label: "API Trigger", category: "input", icon: "⚡", config: { text: "API request body" } },
  { type: "scheduled_trigger", label: "Scheduled Trigger", category: "input", icon: "⏰", config: { cron: "0 * * * *", text: "Scheduled run" } },

  // B. MODEL NODES
  { type: "openai_llm", label: "OpenAI LLM", category: "model", icon: "✦", config: { model_id: "mdl-gpt4o", temperature: 0.3, max_tokens: 600 } },
  { type: "anthropic_llm", label: "Anthropic LLM", category: "model", icon: "◈", config: { model_id: "mdl-claude35", temperature: 0.3, max_tokens: 600 } },
  { type: "google_gemini", label: "Google Gemini", category: "model", icon: "✧", config: { model_id: "mdl-gemini25", temperature: 0.3, max_tokens: 600 } },
  { type: "local_llm", label: "Local LLM (Ollama)", category: "model", icon: "💻", config: { model_id: "mdl-ollama", temperature: 0.3, max_tokens: 600 } },
  { type: "huggingface_model", label: "Hugging Face Model", category: "model", icon: "🤗", config: { model_id: "mdl-hf-mixtral", temperature: 0.3 } },
  { type: "custom_endpoint", label: "Custom OpenAI Endpoint", category: "model", icon: "🔗", config: { model_id: "mdl-gpt4o", endpoint_url: "" } },

  // C. PROMPT NODES
  { type: "prompt_template", label: "Prompt Template", category: "prompt", icon: "📋", config: { template: "Context:\n{{context}}\n\nInput: {{input}}" } },
  { type: "system_instructions", label: "System Instructions", category: "prompt", icon: "🛡️", config: { instructions: "You are a helpful AI." } },
  { type: "dynamic_variables", label: "Dynamic Variables", category: "prompt", icon: "🔤", config: { template: "{{input}}" } },
  { type: "few_shot_examples", label: "Few-Shot Examples", category: "prompt", icon: "🎯", config: { template: "Examples:\n1) ...\n\nTask: {{input}}" } },
  { type: "prompt_formatter", label: "Prompt Formatter", category: "prompt", icon: "✨", config: { template: "{{input}}" } },

  // D. PROCESSING NODES
  { type: "text_splitter", label: "Text Splitter", category: "processing", icon: "✂️", config: { chunk_size: 400, overlap: 50 } },
  { type: "json_parser", label: "JSON Parser", category: "processing", icon: "🔍", config: {} },
  { type: "text_formatter", label: "Text Formatter", category: "processing", icon: "🧹", config: {} },
  { type: "summarizer", label: "Summarizer", category: "processing", icon: "📑", config: {} },
  { type: "classifier", label: "Classifier", category: "processing", icon: "🏷️", config: { labels: ["urgent", "billing", "general"] } },
  { type: "extractor", label: "Extractor", category: "processing", icon: "🧲", config: {} },
  { type: "translator", label: "Translator", category: "processing", icon: "🌐", config: { target_language: "Spanish" } },
  { type: "code_execution", label: "Code Execution", category: "processing", icon: "🧪", config: {} },

  // E. RAG NODES
  { type: "document_loader", label: "Document Loader", category: "rag", icon: "📂", config: { kb_id: "kb-nexora-docs" } },
  { type: "document_chunker", label: "Document Chunker", category: "rag", icon: "🧱", config: { chunk_size: 450 } },
  { type: "embedding_generator", label: "Embedding Generator", category: "rag", icon: "🧬", config: { model: "nexora-tfidf-hybrid-v1" } },
  { type: "vector_database", label: "Vector Database", category: "rag", icon: "🗄️", config: { kb_id: "kb-nexora-docs", top_k: 4 } },
  { type: "semantic_retriever", label: "Semantic Retriever", category: "rag", icon: "🧭", config: { kb_id: "kb-nexora-docs", top_k: 3 } },
  { type: "hybrid_retriever", label: "Hybrid Retriever", category: "rag", icon: "🔎", config: { kb_id: "kb-nexora-docs", top_k: 3 } },
  { type: "reranker", label: "Reranker", category: "rag", icon: "📊", config: {} },
  { type: "context_builder", label: "Context Builder", category: "rag", icon: "🧩", config: { max_chars: 1800 } },

  // F. LOGIC NODES
  { type: "if_else", label: "If / Else", category: "logic", icon: "⑂", config: { condition: "urgent" } },
  { type: "conditional_routing", label: "Conditional Routing", category: "logic", icon: "🛣️", config: { condition: "" } },
  { type: "switch", label: "Switch", category: "logic", icon: "🎛️", config: {} },
  { type: "loop", label: "Loop", category: "logic", icon: "🔁", config: { max_iterations: 3 } },
  { type: "parallel_execution", label: "Parallel Execution", category: "logic", icon: "⫸", config: {} },
  { type: "merge", label: "Merge", category: "logic", icon: "⫷", config: {} },
  { type: "retry", label: "Retry Policy", category: "logic", icon: "↻", config: { max_retries: 2 } },
  { type: "delay", label: "Delay", category: "logic", icon: "⏳", config: { ms: 250 } },

  // G. AGENT NODES
  { type: "ai_agent", label: "AI Agent", category: "agent", icon: "🤖", config: { goal: "Complete task autonomously" } },
  { type: "tool_calling", label: "Tool Calling", category: "agent", icon: "🛠️", config: { tool: "knowledge_search" } },
  { type: "agent_memory", label: "Agent Memory", category: "agent", icon: "🧠", config: { window: 10 } },
  { type: "human_approval", label: "Human Approval", category: "agent", icon: "✋", config: { approver: "Architect" } },
  { type: "multi_agent_coordinator", label: "Multi-Agent Coordinator", category: "agent", icon: "🕸️", config: { strategy: "sequential_handoff" } },

  // H. INTEGRATION NODES
  { type: "http_request", label: "HTTP Request", category: "integration", icon: "🌐", config: { method: "GET", url: "https://api.example.com" } },
  { type: "rest_api", label: "REST API", category: "integration", icon: "📡", config: { endpoint: "/v1/resource" } },
  { type: "database_query", label: "Database Query", category: "integration", icon: "🗃️", config: { query: "SELECT 1" } },
  { type: "web_search", label: "Web Search", category: "integration", icon: "🔍", config: { query: "" } },
  { type: "webhook", label: "Webhook", category: "integration", icon: "🪝", config: { url: "" } },
  { type: "custom_python", label: "Custom Python Function", category: "integration", icon: "🐍", config: { code: "return input" } },

  // I. OUTPUT NODES
  { type: "text_output", label: "Text Output", category: "output", icon: "💬", config: { format: "markdown" } },
  { type: "json_output", label: "JSON Output", category: "output", icon: "{ }", config: { format: "json" } },
  { type: "file_output", label: "File Output", category: "output", icon: "💾", config: { filename: "result.txt" } },
  { type: "api_response", label: "API Response", category: "output", icon: "🚀", config: { status: 200 } },
  { type: "database_storage", label: "Database Storage", category: "output", icon: "🗄️", config: { table: "outputs" } },
  { type: "notification", label: "Notification", category: "output", icon: "🔔", config: { channel: "#ai-ops" } },
];

export function getCategoryMeta(catId) {
  return NODE_CATEGORIES.find((c) => c.id === catId) || NODE_CATEGORIES[0];
}
