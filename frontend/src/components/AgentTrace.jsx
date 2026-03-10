/**
 * components/AgentTrace.jsx
 * --------------------------
 * WHY THIS FILE EXISTS:
 *   One of the most distinctive features of this project is the agent trace —
 *   a visual step-by-step log of every node the LangGraph agent visited.
 *
 *   Showing this in the UI demonstrates:
 *   1. You understand multi-step agentic AI (not just single prompts)
 *   2. The system is auditable and debuggable
 *   3. You can explain EXACTLY what the AI did and why
 *
 *   This is what separates this project from "just wrapping GPT in a UI."
 *
 * WHAT IT SHOWS:
 *   - Node name (schema_inspector, sql_writer, etc.)
 *   - How long each step took (milliseconds)
 *   - What it produced (SQL query, chart type, etc.)
 *   - Whether any retries happened (SQL error → retry)
 */

import { useState } from 'react'
import { ChevronDown, ChevronUp, Database, Code2, PlayCircle, BarChart2, FileText, AlertTriangle } from 'lucide-react'

const NODE_META = {
  schema_inspector:  { icon: Database,    color: 'text-sky-400',    bg: 'bg-sky-500/10',    label: 'Schema Inspector' },
  sql_writer:        { icon: Code2,       color: 'text-violet-400', bg: 'bg-violet-500/10', label: 'SQL Writer' },
  sql_executor:      { icon: PlayCircle,  color: 'text-emerald-400',bg: 'bg-emerald-500/10',label: 'SQL Executor' },
  chart_recommender: { icon: BarChart2,   color: 'text-amber-400',  bg: 'bg-amber-500/10',  label: 'Chart Recommender' },
  narrative_writer:  { icon: FileText,    color: 'text-rose-400',   bg: 'bg-rose-500/10',   label: 'Narrative Writer' },
}

export default function AgentTrace({ trace, totalMs }) {
  const [expanded, setExpanded] = useState(false)

  if (!trace || trace.length === 0) return null

  const hasRetry = trace.filter(s => s.node === 'sql_writer').length > 1

  return (
    <div className="mt-3">
      <button onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-2 text-xs text-gray-500 hover:text-gray-300 transition-colors">
        {expanded ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
        <span>Agent trace</span>
        <span className="text-gray-600">({trace.length} steps · {totalMs}ms total)</span>
        {hasRetry && <span className="badge bg-amber-500/20 text-amber-400 text-xs">SQL retry</span>}
      </button>

      {expanded && (
        <div className="mt-3 space-y-2">
          {trace.map((step, i) => {
            const meta = NODE_META[step.node] || { icon: FileText, color: 'text-gray-400', bg: 'bg-gray-800', label: step.node }
            const Icon = meta.icon
            const isError = step.error

            return (
              <div key={i}
                className={`flex items-start gap-3 p-3 rounded-lg border ${
                  isError ? 'border-red-500/30 bg-red-500/5' : `border-gray-800/50 ${meta.bg}`
                }`}>
                <div className={`w-6 h-6 rounded-md flex items-center justify-center shrink-0 ${meta.bg}`}>
                  {isError
                    ? <AlertTriangle size={12} className="text-red-400" />
                    : <Icon size={12} className={meta.color} />
                  }
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between">
                    <span className={`text-xs font-medium ${isError ? 'text-red-400' : meta.color}`}>
                      {meta.label}
                    </span>
                    <span className="text-xs text-gray-600">{step.duration_ms}ms</span>
                  </div>
                  <p className="text-xs text-gray-400 mt-0.5">{step.summary}</p>
                  {step.output && typeof step.output === 'string' && (
                    <pre className="mt-1.5 text-xs text-gray-500 font-mono bg-gray-900 rounded px-2 py-1.5 overflow-x-auto whitespace-pre-wrap break-words max-h-24">
                      {step.output.slice(0, 300)}{step.output.length > 300 ? '...' : ''}
                    </pre>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
