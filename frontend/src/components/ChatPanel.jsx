/**
 * components/ChatPanel.jsx
 * -------------------------
 * WHY THIS FILE EXISTS:
 *   The main Q&A interface. Renders a conversation thread where each turn shows:
 *   - The user's question
 *   - The generated SQL (collapsible)
 *   - The data visualization (chart or table)
 *   - The AI's narrative answer
 *   - The agent trace (collapsible — shows every LangGraph step)
 *
 * KEY PATTERN: Polling for async results
 *   POST /ask returns immediately with status=pending.
 *   We poll GET /results/{id} every 2 seconds until status=done.
 *   This prevents HTTP timeout on slow queries and shows a live "thinking" state.
 *
 * FOLLOW-UP QUESTIONS:
 *   The backend passes conversation history to the agent.
 *   This means "now break it down by country" works correctly
 *   because the AI remembers what the previous question was.
 */

import { useState, useEffect, useRef } from 'react'
import { Send, Loader, Code2, ChevronDown, ChevronUp, Database, Sparkles, BarChart2 } from 'lucide-react'
import toast from 'react-hot-toast'
import { getConversationResults, askQuestion, getResult } from '../utils/api'
import ChartRenderer from './ChartRenderer'
import AgentTrace from './AgentTrace'

const SAMPLE_QUESTIONS = [
  "What is our monthly revenue trend over the last 12 months?",
  "Which plan generates the most revenue?",
  "Show churn rate by month",
  "Revenue breakdown by acquisition channel",
  "Which countries have the most enterprise customers?",
  "Average LTV by plan",
]

export default function ChatPanel({ conversationId, sourceName }) {
  const [results, setResults] = useState([])
  const [question, setQuestion] = useState('')
  const [loading, setLoading] = useState(false)
  const [pendingId, setPendingId] = useState(null)
  const bottomRef = useRef(null)
  const pollRef = useRef(null)

  useEffect(() => {
    getConversationResults(conversationId).then(setResults).catch(() => {})
  }, [conversationId])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [results])

  // Poll for result completion
  useEffect(() => {
    if (!pendingId) return

    pollRef.current = setInterval(async () => {
      try {
        const result = await getResult(pendingId)
        if (result.status === 'done' || result.status === 'error') {
          clearInterval(pollRef.current)
          setLoading(false)
          setPendingId(null)
          setResults(prev => prev.map(r => r.id === pendingId ? result : r))
        }
      } catch {
        clearInterval(pollRef.current)
        setLoading(false)
        setPendingId(null)
      }
    }, 2000)

    return () => clearInterval(pollRef.current)
  }, [pendingId])

  const handleAsk = async (q = question) => {
    if (!q.trim() || loading) return
    setQuestion('')
    setLoading(true)

    try {
      const result = await askQuestion(conversationId, q.trim())
      setResults(prev => [...prev, result])
      setPendingId(result.id)
    } catch (e) {
      toast.error('Failed to send: ' + (e.response?.data?.detail || e.message))
      setLoading(false)
    }
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleAsk()
    }
  }

  return (
    <div className="flex flex-col h-full">
      {/* Source label */}
      {sourceName && (
        <div className="px-4 py-2 border-b border-gray-800/50 flex items-center gap-2">
          <Database size={12} className="text-gray-600" />
          <span className="text-xs text-gray-500">{sourceName}</span>
        </div>
      )}

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-4 py-4 space-y-6">
        {results.length === 0 && !loading && (
          <div className="text-center py-8">
            <Sparkles size={24} className="text-emerald-400 mx-auto mb-3" />
            <p className="text-gray-400 text-sm mb-4">Ask a question about your data</p>
            <div className="flex flex-wrap gap-2 justify-center">
              {SAMPLE_QUESTIONS.map((q, i) => (
                <button key={i} onClick={() => handleAsk(q)}
                  className="text-xs px-3 py-1.5 bg-gray-800 hover:bg-gray-700 border border-gray-700 hover:border-emerald-500/40 rounded-full text-gray-400 hover:text-emerald-300 transition-all">
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}

        {results.map((result) => (
          <ResultCard key={result.id} result={result} />
        ))}

        {loading && pendingId && (
          <ThinkingCard />
        )}

        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <div className="border-t border-gray-800 p-4">
        <div className="flex gap-3 items-end">
          <textarea
            className="input flex-1 resize-none min-h-[44px] max-h-32 py-2.5 leading-relaxed"
            placeholder="Ask a question about your data..."
            value={question}
            onChange={e => setQuestion(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={loading}
            rows={1}
          />
          <button onClick={() => handleAsk()} disabled={loading || !question.trim()}
            className="btn-primary h-11 px-4 shrink-0">
            {loading ? <Loader size={16} className="animate-spin" /> : <Send size={16} />}
          </button>
        </div>
        <p className="text-xs text-gray-600 mt-1.5">Press Enter to send · Shift+Enter for new line</p>
      </div>
    </div>
  )
}

// ── Individual result card ──────────────────────────────────────────────────
function ResultCard({ result }) {
  const [showSql, setShowSql] = useState(false)

  const data = result.result_data?.rows || []
  const isError = result.status === 'error'
  const hasSql = result.sql_query && !isError

  return (
    <div className="space-y-3">
      {/* Question bubble */}
      <div className="flex justify-end">
        <div className="bg-emerald-500/20 border border-emerald-500/30 rounded-2xl rounded-tr-sm px-4 py-2.5 max-w-xl">
          <p className="text-sm text-emerald-100">{result.question}</p>
        </div>
      </div>

      {/* Answer */}
      <div className="card max-w-full">
        {isError ? (
          <p className="text-sm text-red-400">
            {result.error_message || "Analysis failed. Please try rephrasing your question."}
          </p>
        ) : result.status === 'pending' || result.status === 'running' ? (
          <ThinkingIndicator />
        ) : (
          <>
            {/* Narrative */}
            {result.narrative && (
              <p className="text-sm text-gray-200 leading-relaxed mb-4">{result.narrative}</p>
            )}

            {/* Chart */}
            {result.chart_config && data.length > 0 && (
              <div className="mb-4">
                {result.chart_config.title && (
                  <div className="flex items-center gap-2 mb-3">
                    <BarChart2 size={14} className="text-emerald-400" />
                    <p className="text-xs font-medium text-gray-300">{result.chart_config.title}</p>
                    <span className="badge bg-gray-800 text-gray-500 text-xs">{result.chart_config.type}</span>
                    <span className="text-xs text-gray-600 ml-auto">{data.length} rows</span>
                  </div>
                )}
                <ChartRenderer config={result.chart_config} data={data} />
              </div>
            )}

            {/* SQL toggle */}
            {hasSql && (
              <div className="border-t border-gray-800 pt-3">
                <button onClick={() => setShowSql(!showSql)}
                  className="flex items-center gap-2 text-xs text-gray-500 hover:text-gray-300 transition-colors">
                  <Code2 size={12} />
                  <span>SQL query</span>
                  {showSql ? <ChevronUp size={11} /> : <ChevronDown size={11} />}
                </button>
                {showSql && (
                  <pre className="mt-2 text-xs font-mono text-emerald-300 bg-gray-950 rounded-lg px-3 py-3 overflow-x-auto border border-gray-800 whitespace-pre-wrap">
                    {result.sql_query}
                  </pre>
                )}
              </div>
            )}

            {/* Agent trace */}
            <AgentTrace trace={result.agent_trace} totalMs={result.total_time_ms} />
          </>
        )}
      </div>
    </div>
  )
}

function ThinkingCard() {
  return (
    <div className="card max-w-full">
      <ThinkingIndicator />
    </div>
  )
}

function ThinkingIndicator() {
  return (
    <div className="flex items-center gap-3">
      <Loader size={16} className="text-emerald-400 animate-spin shrink-0" />
      <div>
        <p className="text-sm text-gray-300">Agent is analyzing...</p>
        <p className="text-xs text-gray-500 mt-0.5">
          Schema inspection → SQL generation → Execution → Chart → Narrative
        </p>
      </div>
    </div>
  )
}
