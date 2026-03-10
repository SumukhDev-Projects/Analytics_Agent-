/**
 * App.jsx
 * -------
 * Root layout. Two-panel design:
 *   LEFT:  conversation list + source selector
 *   RIGHT: active chat with full analysis results
 */

import { useState, useEffect } from 'react'
import { Toaster } from 'react-hot-toast'
import { BarChart2, Plus, MessageSquare, Database, Sparkles, Settings } from 'lucide-react'
import ChatPanel from './components/ChatPanel'
import SourceManager from './components/SourceManager'
import { listConversations, listSources, createConversation } from './utils/api'
import toast from 'react-hot-toast'

export default function App() {
  const [conversations, setConversations] = useState([])
  const [sources, setSources] = useState([])
  const [activeConvId, setActiveConvId] = useState(null)
  const [showSources, setShowSources] = useState(false)
  const [selectedSourceId, setSelectedSourceId] = useState('')

  const reload = async () => {
    const [convs, srcs] = await Promise.all([listConversations(), listSources()])
    setConversations(convs)
    setSources(srcs)
    // Auto-select first source
    if (srcs.length > 0 && !selectedSourceId) setSelectedSourceId(srcs[0].id)
  }

  useEffect(() => { reload() }, [])

  const handleNewConversation = async () => {
    if (!selectedSourceId) {
      toast.error('Add a data source first')
      setShowSources(true)
      return
    }
    const conv = await createConversation({ data_source_id: selectedSourceId })
    setConversations(prev => [conv, ...prev])
    setActiveConvId(conv.id)
  }

  const activeConv = conversations.find(c => c.id === activeConvId)
  const activeSource = sources.find(s => s.id === activeConv?.data_source_id)

  return (
    <div className="h-screen flex flex-col bg-gray-950 overflow-hidden">
      <Toaster position="top-right" toastOptions={{
        style: { background: '#1f2937', color: '#f3f4f6', border: '1px solid #374151' }
      }} />

      {/* Header */}
      <header className="border-b border-gray-800 bg-gray-900/80 backdrop-blur shrink-0 z-50">
        <div className="px-4 h-14 flex items-center gap-3">
          <div className="flex items-center gap-2">
            <div className="w-7 h-7 bg-emerald-500 rounded-lg flex items-center justify-center">
              <BarChart2 size={14} className="text-white" />
            </div>
            <span className="font-bold text-white">AnalyticsAI</span>
            <span className="text-gray-500 text-xs hidden sm:block">/ Autonomous Analytics Agent</span>
          </div>

          <div className="ml-auto flex items-center gap-2">
            {sources.length > 1 && (
              <select className="text-xs bg-gray-800 border border-gray-700 rounded-lg px-2 py-1.5 text-gray-300"
                value={selectedSourceId} onChange={e => setSelectedSourceId(e.target.value)}>
                {sources.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            )}
            <button onClick={() => setShowSources(!showSources)}
              className={`btn-ghost py-1.5 text-xs ${showSources ? 'text-emerald-400' : ''}`}>
              <Database size={13} /> Sources
            </button>
            <div className="flex items-center gap-1 text-xs text-gray-500 bg-gray-800 px-2.5 py-1.5 rounded-full">
              <span className="w-1.5 h-1.5 bg-green-400 rounded-full inline-block"></span>
              LangGraph + Claude
            </div>
          </div>
        </div>
      </header>

      <div className="flex flex-1 overflow-hidden">
        {/* Left sidebar */}
        <aside className="w-56 border-r border-gray-800 bg-gray-900/50 flex flex-col shrink-0">
          <div className="p-3">
            <button onClick={handleNewConversation}
              className="w-full flex items-center gap-2 px-3 py-2.5 rounded-lg bg-emerald-500/20 hover:bg-emerald-500/30 border border-emerald-500/30 text-emerald-300 text-sm font-medium transition-all">
              <Plus size={15} /> New Chat
            </button>
          </div>

          <div className="flex-1 overflow-y-auto px-2 space-y-0.5">
            {conversations.map(conv => (
              <button key={conv.id} onClick={() => setActiveConvId(conv.id)}
                className={`w-full text-left px-3 py-2.5 rounded-lg transition-all ${
                  activeConvId === conv.id
                    ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/20'
                    : 'text-gray-400 hover:text-gray-200 hover:bg-gray-800'
                }`}>
                <div className="flex items-start gap-2">
                  <MessageSquare size={13} className="mt-0.5 shrink-0" />
                  <p className="text-xs leading-tight line-clamp-2">{conv.title}</p>
                </div>
              </button>
            ))}
            {conversations.length === 0 && (
              <p className="text-xs text-gray-600 px-3 mt-2">No chats yet. Click New Chat to start.</p>
            )}
          </div>
        </aside>

        {/* Main content */}
        <main className="flex-1 overflow-hidden flex flex-col">
          {showSources ? (
            <div className="flex-1 overflow-y-auto p-6">
              <SourceManager onSourcesChanged={reload} sources={sources} />
            </div>
          ) : activeConvId ? (
            <ChatPanel
              conversationId={activeConvId}
              sourceName={activeSource?.name}
            />
          ) : (
            <WelcomeScreen onNewChat={handleNewConversation} hasSources={sources.length > 0} onAddSource={() => setShowSources(true)} />
          )}
        </main>
      </div>
    </div>
  )
}

function WelcomeScreen({ onNewChat, hasSources, onAddSource }) {
  const SAMPLE_QUESTIONS = [
    "What is our monthly revenue trend over the last 12 months?",
    "Which plan generates the most revenue?",
    "What is the churn rate by month?",
    "Show me revenue breakdown by acquisition channel",
    "Which countries have the most enterprise customers?",
    "What is average customer LTV by plan?",
  ]

  return (
    <div className="flex-1 flex flex-col items-center justify-center p-8 text-center">
      <div className="w-16 h-16 bg-emerald-500/20 rounded-2xl flex items-center justify-center mb-4">
        <Sparkles size={28} className="text-emerald-400" />
      </div>
      <h1 className="text-2xl font-bold text-white mb-2">Autonomous Analytics Agent</h1>
      <p className="text-gray-400 text-sm max-w-md mb-8">
        Ask any business question in plain English. The LangGraph agent writes SQL,
        executes it, picks the right chart, and explains the answer.
      </p>

      {!hasSources ? (
        <button onClick={onAddSource} className="btn-primary text-base px-6 py-3">
          <Database size={18} /> Add a Data Source to Start
        </button>
      ) : (
        <div className="space-y-4 w-full max-w-lg">
          <button onClick={onNewChat} className="btn-primary w-full justify-center text-base py-3">
            <Plus size={18} /> Start a New Chat
          </button>
          <div>
            <p className="text-xs text-gray-500 mb-3">Or try one of these sample questions:</p>
            <div className="grid grid-cols-1 gap-2">
              {SAMPLE_QUESTIONS.map((q, i) => (
                <button key={i} onClick={onNewChat}
                  className="text-left text-xs text-gray-400 hover:text-emerald-300 px-3 py-2 bg-gray-800/50 hover:bg-gray-800 rounded-lg border border-gray-700/50 hover:border-emerald-500/30 transition-all">
                  "{q}"
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
